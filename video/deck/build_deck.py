"""Builds the seven slides: python video/deck/build_deck.py [slide numbers]. Each sN.py has slide(d) returning the arguments of kit.page."""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit  # noqa: E402


def main(argv):
    d = kit.Data()
    which = [int(a) for a in argv] or list(range(1, 8))
    for n in which:
        if not (kit.DECK / ("s%d.py" % n)).exists():
            print("slide", n, "missing")
            continue
        spec = importlib.import_module("s%d" % n).slide(d)
        png = kit.render(n, kit.page(n, **spec))
        print("slide", n, "->", png)
    # the video builder reads video/slides/slide-N.png; slides.pdf is the same deck for reading
    from PIL import Image
    slides = kit.DECK.parent / "slides"
    slides.mkdir(exist_ok=True)
    ims = []
    for n in range(1, 8):
        src = kit.OUT / ("slide-%d.png" % n)
        if src.exists():
            im = Image.open(src).convert("RGB")
            im.save(slides / ("slide-%d.png" % n))
            ims.append(im)
    if len(ims) == 7:
        ims[0].save(kit.DECK.parent / "slides.pdf", save_all=True, append_images=ims[1:], resolution=150)
        print("wrote", slides, "and slides.pdf")


if __name__ == "__main__":
    main(sys.argv[1:])
