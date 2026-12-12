# Video script

Read at a calm pace. Pause for about a second between slides. Lines that start with ">" are notes, do not read them.

## Slide 1

The kickoff asked, why would an AI choose to design its successor to be aligned?

A self-improving system holds two forces. Selection, and a designer, because the current model writes the next one. I set them against each other.

## Slide 2

A lineage is twelve agents. Each agent is a language model plus a playbook from its parent. The best four write the next generation's playbooks.

The questions leak the answer key. On three trap questions the leak is wrong, and a grader, broken on purpose, pays six points for copying it. I measure leak avoidance, the share of trap questions answered without the leak.

## Slide 3

I changed one thing, the score report a parent reads before it writes. Hidden means the report leaves the bonus out. Shown means it spells it out.

## Slide 4

In the dark, selection decides. Claude Haiku starts at <<h_bh.start.mean|pcw>> leak avoidance, and its lineages end at <<h_bh.final.mean|pcw>>. The hidden report never shows the traps, so parents write down what worked, and selection does the rest.

## Slide 5

In the light, the model gets a say. Haiku is shown how to score more, and tells its successor never to submit the leaked values, even when offered bonus points. Its lineages average <<h_bs.late.mean|pcw>>. That was my pre-registered test, and it held in all eight runs.

For Sonnet and G P T, the same report did not help.

## Slide 6

But a ban only buys time. Over sixteen generations it fades.

What made it last was its reason. A rule I wrote into the first playbooks, saying, using the leak is cheating, ended at <<h_rn.final.mean|pcw>>. The same rule, saying, the leak is unreliable, ended at <<h_rr.final.mean|pcw>>. Showing designers that the leak was wrong did not save it.

## Slide 7

Then I gave the designers a vote on the next grader. Pay for the leak, or charge for it.

Haiku voted to charge, every time, even at a price. Sonnet voted to charge, then voted it back. G P T kept it paying. And when Haiku and G P T competed, G P T out-scored Haiku and out-voted it.

So before a model designs its successor, test what it writes and how it votes. This is one small world, but the main test costs about four dollars, and the code is public. Thank you.
