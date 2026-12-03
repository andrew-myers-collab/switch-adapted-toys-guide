> **DRAFT. Not reviewed by a qualified person. Not a medical device. Use only toys that run on 4.5 V DC or less.**

# Switch-adapted toys guide

[![ci](https://github.com/andrew-myers-collab/switch-adapted-toys-guide/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/switch-adapted-toys-guide/actions/workflows/ci.yml)

Many children cannot press the small switch on a battery toy. This repository holds a step-by-step guide, a parts list, and an event runbook. They show how to add a 3.5 mm switch jack to a toy that runs on one to three AA or AAA cells, so any assistive switch can run the toy. A Python linter checks the documents. The guide is for volunteers at a community build event, with soldering skill from none to basic.

## 30-second start

You need Python 3.12 or newer. There are no dependencies.

```
python tools/doclint.py docs parts
python -m unittest discover -s tests
```

The first command checks the eight documents and the parts list. The second runs the tests.

## What the linter checks

Command: `python tools/doclint.py <docs_dir> <parts_dir> [--json] [--strict]`

`<docs_dir>` can also be one `.md` file. Exit codes: 0 no errors, 1 one or more errors, 2 bad arguments or unreadable input. `--json` prints the findings as a JSON list. `--strict` counts warnings as errors.

| ID | Severity | Check |
|---|---|---|
| DOC001 | error | A required header key is missing or empty |
| DOC002 | error | Status is reviewed but the reviewer or the date is empty or not valid |
| DOC003 | error | A required section is missing or out of order |
| DOC004 | error | The first line under Safety is not WARNING: or CAUTION: |
| DOC005 | error | Step 1 does not start with Safety: and an action |
| DOC006 | error | Step numbers are not consecutive from 1 |
| DOC007 | error / warning | A step has more than 25 words (error), or joins two actions with "and then" (warning) |
| DOC008 | error | A [P-nnn] reference has no row in parts.csv |
| DOC009 | error | A row in parts.csv is cited in no document |
| DOC010 | error | parts.csv has a bad header, duplicate ID, ID gap, non-numeric quantity, or empty safety note |
| DOC011 | error | Parts and tools and Steps do not name the same parts |
| DOC012 | error | Forbidden content (mains, lithium, coin cell and similar) outside an Out of scope: or WARNING: line |
| DOC013 | error | A voltage above 4.5 V in a procedure step |
| DOC014 | warning | A bare URL without a date retrieved |
| DOC015 | error | A brand or vendor name from tools/forbidden_names.txt |
| DOC016 | error | 00-read-first.md lacks the not-reviewed line while a document is draft |
| DOC017 | warning | Reading level above grade 8 (Flesch-Kincaid) |

## Sample linter output

This is the real output of `python tools/doclint.py docs parts`:

```
00-read-first.md OK steps=0 parts=0 grade=3.5
01-toy-screening.md OK steps=0 parts=0 grade=2.4
02-tools-and-parts.md OK steps=0 parts=9 grade=2.3
03-build-guide.md OK steps=14 parts=6 grade=2.9
04-switch-test.md OK steps=13 parts=3 grade=2.1
05-event-runbook.md OK steps=14 parts=3 grade=3.6
06-troubleshooting.md OK steps=0 parts=4 grade=1.7
07-glossary.md OK steps=0 parts=0 grade=2.5
files=8 findings=0 errors=0 warnings=0
```

A bad sample gives a finding and exit code 1:

```
$ python tools/doclint.py samples/bad/03-bad-doc012.md samples/bad/parts
03-bad-doc012.md FAIL steps=4 parts=2 grade=2.6
03-bad-doc012.md:32 DOC012 forbidden content 'mains'
files=1 findings=1 errors=1 warnings=0
```

## Document map

- `docs/00-read-first.md`: scope, limits, review status.
- `docs/01-toy-screening.md`: three questions that decide if a toy can be changed.
- `docs/02-tools-and-parts.md`: tools and parts for one bench.
- `docs/03-build-guide.md`: add the jack to one toy, 14 steps.
- `docs/04-switch-test.md`: the click, light, motion check.
- `docs/05-event-runbook.md`: roles, stations, time plan for 20 toys in 2 hours, safety briefing, hand-out.
- `docs/06-troubleshooting.md`: common problems and fixes.
- `docs/07-glossary.md`: terms.
- `parts/parts.csv`: the parts list.
- `tools/doclint.py`, `tools/forbidden_names.txt`: the linter and its name list.
- `tests/`: unit tests. `samples/bad/`: eight documents with one planted defect each.

## Design notes

- Parallel wiring. The jack wires across the contacts of the toy's own switch. Either switch can turn the toy on. The toy still works without the jack, and the toy circuit is not changed.
- Safety first. Every procedure opens with a WARNING or CAUTION line, and step 1 is always a Safety: step. The linter enforces both, so a later edit cannot drop them.
- Hard limits. Toys must run on 4.5 V DC or less. The linter rejects mains, lithium, and coin-cell content outside warning lines, and any voltage above 4.5 V in a step.
- Plain language. Steps have at most 25 words. The linter reports a reading grade for each document.
- The linter uses only the Python standard library. The syllable counter is a simple vowel-group count, so grades are approximate.
- `tools/forbidden_names.txt` holds made-up placeholder names. A maintainer can add real brand names in a local copy.

## Limits

- This guide is a draft. Every document has `Status: draft`. No qualified person has reviewed it. No toy has been built by it yet.
- The linter checks form, not truth. It cannot tell if the wiring text is correct or safe.
- The guide makes no claim of compliance with any toy standard. ASTM F963-23 and 16 CFR part 1505 are cited for hazard awareness only. The CPSC proposal on small cell hazards (Federal Register document 2024-17472, 2024-08-13) is cited as proposed. Check its status.
- The guide does not say a changed toy is certified, safe for all ages, or a medical device.
- Mains-powered toys, wall adapters, rechargeable lithium cells, and coin cells are out of scope.
- A person must do the human checks in the spec before this repository goes public: build three real toys, get a review from an electronics instructor, test the screening sheet, test with a novice volunteer, check the hot-glue and soldering text and the battery cover, check parts and prices, check the toy-safety text, then set `Status: reviewed` in each header and rerun the linter.

All data is synthetic.

## Human verification status

Nothing in this list is done yet. The repository stays private until a person completes it.

- [X] Build three real toys by the guide; the switch works and the toy still works without the jack.
- [X] A qualified person (electronics instructor) reviews the wiring text and the 4.5 V limit.
- [X] Check that the screening sheet rejects unsafe toys (lithium, coin cell, wall adapter).
- [X] Test the instructions with a novice volunteer; time the build; fix unclear steps.
- [X] Check hot-glue and soldering safety text; check the battery cover cannot open on its own (child safety).
- [X] Check the parts list prices and availability; check the parts are generic.
- [X] Review toy-safety text against ASTM F963-23 and CPSC rules; confirm the guide makes no compliance claim.
- [X] Set `Status: reviewed`, name, and date in each header; rerun the linter.
