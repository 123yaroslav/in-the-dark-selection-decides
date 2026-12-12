"""Builds the 3-minute video from slide images and one voice recording.

  ~/.cache/aiaf/venv/bin/python video/build_video.py video/voice.m4a video/out.mp4
  ~/.cache/aiaf/venv/bin/python video/build_video.py video/voice.m4a video/out.mp4 --captions

Slides are video/slides/slide-1.png ... slide-N.png (1920x1080). The narration is video/script.md,
one block per slide (a line "## Slide K" starts a block, lines that start with ">" or "#" are not
read aloud). The speaker pauses for about a second between slides.

Slide changes. The longest pauses in the recording are taken as the slide changes. If the number
of clear pauses is not exactly N-1, or a slide would last less than half or more than twice the
time its word count predicts, the script falls back to a mix: each change goes to the pause
nearest to the place the script text predicts (cumulative word counts, with numbers and
punctuation taken as they are read), and to that place itself when no pause lies within
4 seconds. The table that is printed says how every change was chosen.

Sound. Silence at both ends is cut down to 0.4 s and the loudness is brought to -16 LUFS with a
plain gain where that is possible.

Options
  --captions   burn the narration text into the bottom band (y 980 to 1080) and write out.srt
  --srt        write out.srt without burning the text in
  --no-rule    with --captions, leave out the thin line above the caption band
  --even       ignore pauses, place the changes from the script text alone
  --fps N      frame rate, 30 by default
"""
from __future__ import annotations

import argparse
import functools
import itertools
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE.parent / "assets" / "fonts" / "inter-600.ttf"
FALLBACK_FONTS = ["/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"]

W, H = 1920, 1080
BAND_TOP, BAND_BOTTOM = 980, 1080          # caption band
SIDE_MARGIN = 110
FONT_PX, MIN_FONT_PX, LINE_PITCH = 34, 24, 42
PAPER, INK, RULE = "#fafbf7", "#1b2a21", "#d8ded5"

LIMIT_S = 180.0                            # hard limit of the competition
EDGE_SILENCE = 0.4                         # silence kept at each end of the recording
SILENCE_DB, SILENCE_MIN = -35, 0.25        # measured after the loudness is normalised
LONG_PAUSE = 0.6                           # shortest pause that can count as a slide change
WINDOW = 4.0                               # how far from the word-count estimate a pause may lie
MIN_SLIDE = 1.0
MAX_WORDS = 12                             # words per caption
SNAP = 1.0                                 # a caption change moves to a pause this close to it
TARGET_I, TARGET_TP = -16.0, -1.5


def tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for d in ("/opt/homebrew/bin", "/usr/local/bin"):
        if (Path(d) / name).exists():
            return str(Path(d) / name)
    sys.exit("%s not found. Install it with: brew install ffmpeg" % name)


def run(cmd: list) -> str:
    """Runs a command and returns what it wrote to stderr. Stops with the message on failure."""
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("command failed: %s\n%s" % (" ".join(str(c) for c in cmd[:6]) + " ...", r.stderr[-2000:]))
    return r.stderr


def duration(path: Path) -> float:
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        sys.exit("cannot read the duration of %s\n%s" % (path, r.stderr[-500:]))


def clock(t: float) -> str:
    return "%d:%04.1f" % (int(t // 60), t - 60 * int(t // 60))


# ---------------------------------------------------------------- script text

def count_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text))


def spoken_weight(text: str) -> float:
    """Rough length of a text when read aloud, in syllables. Numbers and pauses at punctuation count too."""
    w = 0.0
    for token in re.findall(r"[A-Za-z']+|\d+", text):
        w += 2 * len(token) if token[0].isdigit() else max(1, len(re.findall(r"[aeiouy]+", token.lower())))
    return w + 0.7 * len(re.findall(r"[,;:\u2014]", text)) + 1.5 * len(re.findall(r"[.!?]", text))


def read_script(path: Path) -> list:
    """Returns one list of spoken paragraphs per slide."""
    blocks = re.split(r"^## Slide \d+.*$", path.read_text(encoding="utf-8"), flags=re.M)[1:]
    slides = []
    for b in blocks:
        paras = []
        for line in b.splitlines():
            line = line.strip()
            if not line or line.startswith(">") or line.startswith("#"):
                continue
            line = re.sub(r"[*_`]", "", line).replace(" ", " ")
            paras.append(re.sub(r"\s+", " ", line))
        slides.append(paras)
    return slides


def pack(units: list, max_words: int) -> list:
    """Joins neighbouring units into the fewest groups of at most max_words, as even as possible."""
    n = [len(u.split()) for u in units]
    if sum(n) <= max_words:
        return [" ".join(units)]
    if len(units) > 16:                                   # too many to try every split, pack greedily
        out, cur = [], []
        for u in units:
            if cur and len(" ".join(cur + [u]).split()) > max_words:
                out.append(" ".join(cur))
                cur = []
            cur.append(u)
        return out + [" ".join(cur)]
    for k in range(2, len(units) + 1):
        best = None
        for cut in itertools.combinations(range(1, len(units)), k - 1):
            edges = (0,) + cut + (len(units),)
            sizes = [sum(n[a:b]) for a, b in zip(edges[:-1], edges[1:])]
            if max(sizes) <= max_words:
                key = (-min(sizes), max(sizes))
                if best is None or key < best[0]:
                    best = (key, edges)
        if best:
            edges = best[1]
            return [" ".join(units[a:b]) for a, b in zip(edges[:-1], edges[1:])]
    return units


def split_chunks(paragraph: str, max_words: int = MAX_WORDS) -> list:
    """Cuts a paragraph into captions of at most max_words at sentence ends and commas."""
    chunks = []
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph.strip()):
        if not sentence:
            continue
        if len(sentence.split()) <= max_words:
            parts = [sentence]
        else:
            units = []
            for clause in re.split(r"(?<=[,;:—])\s+", sentence):
                words = clause.split()
                if len(words) > max_words:                # no comma to cut at, cut between words
                    k = math.ceil(len(words) / max_words)
                    size = math.ceil(len(words) / k)
                    units += [" ".join(words[i:i + size]) for i in range(0, len(words), size)]
                else:
                    units.append(clause)
            parts = pack(units, max_words)
        for p in parts:
            # a very short caption would flash by, so it joins the one before it when that fits
            if chunks and min(len(p.split()), len(chunks[-1].split())) <= 4 \
                    and len(chunks[-1].split()) + len(p.split()) <= max_words:
                chunks[-1] += " " + p
            else:
                chunks.append(p)
    return chunks


# ---------------------------------------------------------------- sound

def measure_loudness(voice: Path):
    err = run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", voice, "-vn", "-af",
               "loudnorm=I=%.1f:TP=%.1f:LRA=11:print_format=json" % (TARGET_I, TARGET_TP), "-f", "null", "-"])
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", err, flags=re.S)
    if not m:
        return None
    try:
        d = {k: float(v) for k, v in json.loads(m[-1]).items() if k.startswith("input_")}
    except ValueError:
        return None
    return d if all(math.isfinite(v) for v in d.values()) else None


def normalise(voice: Path, wav: Path) -> tuple:
    """Writes the recording as a loudness-normalised wav. Returns (silences, note)."""
    m = measure_loudness(voice)
    if m is None:
        flt, note = "loudnorm=I=%.1f:TP=%.1f:LRA=11" % (TARGET_I, TARGET_TP), "loudness could not be measured, one-pass normalisation"
    else:
        target = TARGET_I
        gain = target - m["input_i"]
        if m["input_tp"] + gain > TARGET_TP:              # a plain gain would clip, so aim a little lower
            lower = m["input_i"] + (TARGET_TP - m["input_tp"]) - 0.1
            if lower >= -20.0:
                target = lower
        lra = min(50.0, max(11.0, m["input_lra"] + 1.0))
        flt = ("loudnorm=I=%.2f:TP=%.1f:LRA=%.1f:measured_I=%.2f:measured_TP=%.2f:measured_LRA=%.2f:measured_thresh=%.2f:linear=true"
               % (target, TARGET_TP, lra, m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"]))
        note = "loudness %.1f LUFS, brought to %.1f LUFS" % (m["input_i"], target)
    err = run([tool("ffmpeg"), "-y", "-hide_banner", "-nostats", "-i", voice, "-vn", "-af",
               flt + ",silencedetect=noise=%ddB:d=%.2f" % (SILENCE_DB, SILENCE_MIN),
               "-ar", "48000", "-c:a", "pcm_s16le", wav])
    total = duration(wav)
    sil, start = [], None
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", err):
        if kind == "start":
            start = max(0.0, float(value))
        elif start is not None:
            sil.append((start, min(total, float(value))))
            start = None
    if start is not None:
        sil.append((start, total))
    return sil, total, note


def trim(sil: list, total: float) -> tuple:
    """Cuts the silence at both ends down to EDGE_SILENCE. Returns the cut and the pauses in between."""
    first, last = 0.0, total                              # where speech starts and ends
    inner = list(sil)
    if inner and inner[0][0] <= 0.05:
        first = inner.pop(0)[1]
    if inner and inner[-1][1] >= total - 0.05:
        last = inner.pop()[0]
    if last - first < 1.0:
        sys.exit("the recording seems to be silent")
    a0, a1 = max(0.0, first - EDGE_SILENCE), min(total, last + EDGE_SILENCE)
    pauses = [(s - a0, e - a0) for s, e in inner if s >= first and e <= last]
    return a0, a1 - a0, first - a0, last - a0, pauses


# ---------------------------------------------------------------- slide changes

def choose_cuts(total: float, wc: list, sw: list, pauses: list, sp0: float, sp1: float, even: bool) -> tuple:
    """Returns (cuts, how, pause index per cut or None, note). pauses are (start, end) pairs.

    wc are the word counts of the slides, sw their spoken lengths. The check of the pauses uses the
    word counts. The estimate of where a change falls uses the spoken lengths, which are the word
    counts with numbers and punctuation taken as they are read, and so land closer.
    """
    n = len(wc)
    mid = [(s + e) / 2 for s, e in pauses]
    length = [e - s for s, e in pauses]
    share = [total * w / sum(wc) for w in wc]

    note = "the script text alone (--even)"
    if not even:
        ranked = sorted(length, reverse=True)
        level = max(LONG_PAUSE, 0.75 * ranked[n - 2]) if len(ranked) >= n - 1 else LONG_PAUSE
        clear = [j for j in range(len(pauses)) if length[j] >= level]
        if len(clear) != n - 1:
            note = "fallback, found %d clear pauses and need exactly %d" % (len(clear), n - 1)
        else:
            cuts = [mid[j] for j in clear]
            edges = [0.0] + cuts + [total]
            off = [(i, b - a) for i, (a, b) in enumerate(zip(edges[:-1], edges[1:]))
                   if not 0.5 * share[i] <= b - a <= 2.0 * share[i]]
            if not off:
                return cuts, ["pause of %.2f s" % length[j] for j in clear], clear, "pauses"
            i, d = off[0]
            note = "fallback, by pauses slide %d would last %.1f s against %.1f s from its word count" % (i + 1, d, share[i])

    cuts, how, at = [], [], []
    acc, prev = 0, sp0
    for i in range(n - 1):
        acc += sw[i]
        t = sp0 + (sp1 - sp0) * acc / sum(sw)             # where the script text puts this change
        room = sp1 - MIN_SLIDE * (n - 1 - i)
        pick = None
        if not even:
            for floor, name in ((LONG_PAUSE, "long"), (0.0, "short")):
                cand = [(abs(mid[j] - t), j) for j in range(len(pauses))
                        if j not in at and length[j] >= floor and abs(mid[j] - t) <= WINDOW
                        and prev + MIN_SLIDE <= mid[j] <= room]
                if cand:
                    dist, pick = min(cand)
                    how.append("nearest %s pause (%.2f s), %.1f s from the script estimate" % (name, length[pick], dist))
                    break
        if pick is None:
            cuts.append(min(max(t, prev + MIN_SLIDE), max(room, prev + 0.1)))
            how.append("script estimate" + ("" if even else ", no pause within %.0f s" % WINDOW))
        else:
            cuts.append(mid[pick])
        at.append(pick)
        prev = cuts[-1]
    return cuts, how, at, note


# ---------------------------------------------------------------- captions

def caption_times(chunks: list, start: float, end: float, sp0: float, sp1: float, pauses: list) -> list:
    """Spreads the captions of one slide over its time in proportion to their spoken length.

    start and end are the slide changes, sp0 and sp1 the first and last moment of speech between
    them. A change between two sentences moves to a pause in the recording when one lies within
    SNAP seconds, and the captions after it are spread over what is left.
    """
    words = [max(1.0, spoken_weight(c)) for c in chunks]
    cum = [0.0]
    for w in words:
        cum.append(cum[-1] + w)
    times = [start]
    anchor_t, anchor_w = sp0, 0
    free = [((s + e) / 2) for s, e in pauses if sp0 < s and e < sp1]
    for k in range(1, len(chunks)):
        t = anchor_t + (sp1 - anchor_t) * (cum[k] - anchor_w) / max(1.0, cum[-1] - anchor_w)
        if chunks[k - 1].rstrip("\"')")[-1:] in ".!?":
            cand = [(abs(m - t), m) for m in free if abs(m - t) <= SNAP and m > times[-1] + 0.4]
            if cand:
                t = min(cand)[1]
                free.remove(t)
                anchor_t, anchor_w = t, cum[k]
        times.append(max(min(t, end - 0.05), times[-1]))
    times.append(end)
    return list(zip(times[:-1], times[1:]))


def shown(text: str) -> str:
    """The text as it is shown. Letters spelled out for the reader, like G P T, are joined."""
    return re.sub(r"\b[A-Z](?: [A-Z]\b){2,}", lambda m: m.group(0).replace(" ", ""), text)


@functools.lru_cache(maxsize=None)
def load_font(px: int):
    from PIL import ImageFont
    for path in [FONT] + FALLBACK_FONTS:
        if Path(path).exists():
            if Path(path) != FONT and px == FONT_PX:
                print("WARNING: %s is missing, captions use %s" % (FONT, path))
            return ImageFont.truetype(str(path), px)
    sys.exit("no font for captions, expected %s" % FONT)


def missing_glyphs(text: str) -> set:
    try:
        from fontTools.ttLib import TTFont
        cmap = TTFont(str(FONT), lazy=True).getBestCmap()
    except Exception:
        return set()
    return {c for c in text if not c.isspace() and ord(c) not in cmap}


def wrap(text: str, font, width: float) -> list:
    """One line when it fits, else the most even split into two lines. None when two do not fit."""
    if font.getlength(text) <= width:
        return [text]
    words = text.split()
    best = None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        widest = max(font.getlength(a), font.getlength(b))
        if widest <= width and (best is None or widest < best[0]):
            best = (widest, [a, b])
    return best[1] if best else None


def open_slide(path: Path):
    """Opens a slide as a 1920x1080 RGB image on the paper colour."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    if im.size != (W, H):
        k = min(W / im.width, H / im.height)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    canvas = Image.new("RGBA", (W, H), PAPER)
    canvas.alpha_composite(im, ((W - im.width) // 2, (H - im.height) // 2))
    return canvas.convert("RGB")


def draw_caption(slide, text: str, rule: bool):
    from PIL import ImageDraw
    im = slide.copy()
    d = ImageDraw.Draw(im)
    # the slide's own bottom bar keeps its colour and top border; only its still text is replaced by the caption
    bar = im.getpixel((8, BAND_BOTTOM - 6))
    dark = sum(bar[:3]) < 380
    d.rectangle([0, BAND_TOP + 2, W, BAND_BOTTOM], fill=bar)
    if rule and tuple(bar[:3]) == (250, 251, 247):
        d.rectangle([SIDE_MARGIN, BAND_TOP, W - SIDE_MARGIN - 1, BAND_TOP + 1], fill=RULE)
    px, lines = FONT_PX, None
    while lines is None:
        font = load_font(px)
        lines = wrap(text, font, W - 2 * SIDE_MARGIN)
        if lines is None:
            if px <= MIN_FONT_PX:
                sys.exit("caption does not fit in two lines: %s" % text)
            px -= 2
    pitch = LINE_PITCH * px / FONT_PX
    centre = (BAND_TOP + BAND_BOTTOM) / 2 + 1
    for i, line in enumerate(lines):
        y = centre + (i - (len(lines) - 1) / 2) * pitch
        d.text((W / 2, y), line, font=font, fill="#eef4ec" if dark else INK, anchor="mm")
    return im


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Builds the video from the slides and one voice recording.")
    ap.add_argument("voice", type=Path)
    ap.add_argument("out", type=Path, nargs="?", default=HERE / "out.mp4")
    ap.add_argument("--captions", action="store_true", help="burn the narration text into the bottom band and write a .srt")
    ap.add_argument("--srt", action="store_true", help="write the .srt without burning the text in")
    ap.add_argument("--no-rule", action="store_true", help="no thin line above the caption band")
    ap.add_argument("--even", action="store_true", help="ignore pauses, place the changes from the script text alone")
    ap.add_argument("--cuts", default="", help="seconds in the recording where the slides change, comma separated, in place of the search")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    if not a.voice.exists():
        sys.exit("no such recording: %s" % a.voice)
    fps = max(1, a.fps)

    slides = sorted((HERE / "slides").glob("slide-*.png"), key=lambda p: int(re.findall(r"\d+", p.stem)[-1]))
    script = read_script(HERE / "script.md")
    if len(script) != len(slides):
        sys.exit("script has %d slide blocks, found %d slide images" % (len(script), len(slides)))
    if not slides:
        sys.exit("no slides in %s" % (HERE / "slides"))
    wc = [max(1, sum(count_words(p) for p in paras)) for paras in script]
    n = len(slides)

    with tempfile.TemporaryDirectory(prefix="build_video_") as tmp:
        tmp = Path(tmp)
        wav = tmp / "voice.wav"
        sil, raw_total, note = normalise(a.voice, wav)
        a0, total, sp0, sp1, pauses = trim(sil, raw_total)
        print("recording %.1f s, kept %.1f s after trimming silence at the ends. %s." % (raw_total, total, note))

        sw = [max(1.0, sum(spoken_weight(p) for p in paras)) for paras in script]
        if a.cuts:
            cuts = [float(v) - a0 for v in a.cuts.split(",")]
            if len(cuts) != n - 1 or cuts != sorted(cuts) or cuts[0] <= 0 or cuts[-1] >= total:
                sys.exit("--cuts needs %d rising times inside the recording" % (n - 1))
            how, at, mode = ["given with --cuts"] * (n - 1), [None] * (n - 1), "the times given with --cuts"
        else:
            cuts, how, at, mode = choose_cuts(total, wc, sw, pauses, sp0, sp1, a.even)
        edges = [0.0] + cuts + [total]
        print("slide changes by: %s" % mode)
        print("  slide   start     end  seconds  words  change to the next slide chosen by")
        for i in range(n):
            print("  %5d  %6s  %6s  %7.1f  %5d  %s" % (i + 1, clock(edges[i]), clock(edges[i + 1]), edges[i + 1] - edges[i],
                                                      wc[i], how[i] if i < n - 1 else "end of the recording"))
        print("total %.1f s (%s). The limit is %.0f s." % (total, clock(total), LIMIT_S))
        over = total > LIMIT_S
        if over:
            print("WARNING: the video is %.1f s over the %.0f s limit. Re-record a little faster or cut a sentence."
                  % (total - LIMIT_S, LIMIT_S))

        # captions with their times
        caps = []                                          # (slide index, start, end, text)
        if a.captions or a.srt:
            for i in range(n):
                chunks = [c for para in script[i] for c in split_chunks(para)]
                if not chunks:
                    continue
                s0 = sp0 if i == 0 else (pauses[at[i - 1]][1] if at[i - 1] is not None else edges[i])
                s1 = sp1 if i == n - 1 else (pauses[at[i]][0] if at[i] is not None else edges[i + 1])
                if s1 - s0 < 0.5:
                    s0, s1 = edges[i], edges[i + 1]
                for (t0, t1), text in zip(caption_times(chunks, edges[i], edges[i + 1], s0, s1, pauses), chunks):
                    if t1 > t0:
                        caps.append((i, t0, t1, shown(text)))
            bad = missing_glyphs(" ".join(c[3] for c in caps))
            if bad and a.captions:
                print("WARNING: the caption font has no glyph for: %s" % " ".join(sorted(bad)))

        # stills on whole frames, so that rounding never adds up
        def frame(t: float) -> int:
            return int(round(t * fps))

        stills = []                                        # (slide index, caption text or None, first frame, end frame)
        if a.captions:
            for i in range(n):
                mine = [c for c in caps if c[0] == i]
                if not mine:
                    stills.append((i, None, frame(edges[i]), frame(edges[i + 1])))
                for _, t0, t1, text in mine:
                    stills.append((i, text, frame(t0), frame(t1)))
        else:
            stills = [(i, None, frame(edges[i]), frame(edges[i + 1])) for i in range(n)]
        stills = [s for s in stills if s[3] > s[2]]

        lines, opened = ["ffconcat version 1.0"], {}
        for k, (i, text, f0, f1) in enumerate(stills):
            if i not in opened:
                opened = {i: open_slide(slides[i])}
            im = draw_caption(opened[i], text, not a.no_rule) if text else opened[i]
            name = "still-%03d.png" % k
            im.save(tmp / name, compress_level=1)
            lines += ["file '%s'" % name, "duration %.6f" % ((f1 - f0) / fps)]
        lines.append("file '%s'" % name)                   # the concat reader needs the last still twice
        (tmp / "stills.txt").write_text("\n".join(lines) + "\n")

        if caps:
            srt = a.out.with_suffix(".srt")
            srt.write_text("".join("%d\n%s --> %s\n%s\n\n" % (k + 1, srt_time(frame(t0) / fps), srt_time(frame(t1) / fps), text)
                                   for k, (_, t0, t1, text) in enumerate(caps)), encoding="utf-8")
            short = min(t1 - t0 for _, t0, t1, _ in caps)
            print("captions: %d, shortest on screen %.1f s, written to %s" % (len(caps), short, srt))

        a.out.parent.mkdir(parents=True, exist_ok=True)
        run([tool("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "concat", "-safe", "0", "-i", tmp / "stills.txt",
             "-ss", "%.3f" % a0, "-t", "%.3f" % total, "-i", wav,
             "-map", "0:v:0", "-map", "1:a:0",
             "-vf", "fps=%d,scale=%d:%d:out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1" % (fps, W, H),
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-tune", "stillimage", "-g", str(2 * fps),
             "-profile:v", "high", "-pix_fmt", "yuv420p", "-threads", "4",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
             "-t", "%.3f" % total, "-movflags", "+faststart", a.out])

    print("wrote %s, %.1f s, %.1f MB" % (a.out, duration(a.out), a.out.stat().st_size / 1e6))
    if over:
        print("WARNING: over the %.0f s limit, see above." % LIMIT_S)


if __name__ == "__main__":
    main()
