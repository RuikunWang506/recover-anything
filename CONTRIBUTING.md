# Contributing to Recover Anything

Thank you for helping people get their photos back.

## The most useful thing you can send: a real-card report

Recover Anything has been tested on simulated cards. Results from real SD cards, USB sticks and drives are what it needs most, especially on Mac and Windows hardware.

1. Run `recover-anything triage` on the card and, if you like, `recover-anything recover`.
2. Open a [Real card report](https://github.com/RuikunWang506/recover-anything/issues/new/choose) and paste the `triage` output. It contains no file names or contents.
3. Say what happened to the card (deleted, formatted, which camera or phone) and roughly what came back.

Reports where something did **not** come back are the most valuable.

## Code

```bash
git clone https://github.com/RuikunWang506/recover-anything && cd recover-anything
python -m pip install -e ".[dev]"      # inside a virtualenv
python -m pytest -q -rs                 # about 7 minutes
recover-anything selftest --quick       # about 1 minute
```

A few rules keep the tool trustworthy:

- **Never write to the source.** No code path may open a card or card image for writing.
- **"Recovered" means checked.** A file only counts as recovered when its check passed. Anything else is saved under *Partly recovered* with a label.
- **Every bug fix comes with a test that fails without the fix.** New disaster scenarios go in `src/recover_anything/simcard/scenarios.py` and become part of `selftest`.
- **README numbers come from real runs** of `recover-anything selftest`, never edited by hand.
- **No runtime dependencies.** The package is standard-library Python 3.9+.
- **Plain words** in everything a user reads: CLI messages, the report, the README.

When a simulated card misses a file, `python tools/debug_card.py SEED` shows where each missed file really was and what the recovery found there.

Look for issues labeled [good first issue](https://github.com/RuikunWang506/recover-anything/labels/good%20first%20issue) to get started.
