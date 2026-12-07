# SOP: a person with no voice of their own no longer blanks the voices Meet clearly identifies (meeting 53)

**What shipped.** When Skribby names no voice, the timeline rule's candidate-only mode now names every voice Meet's
speaking signal clearly identifies (and Skribby lists as possible), **however large the share of anyone left without a
voice**. The named voices carry `extra_speaker_small`, so the meeting shows "Speaker names unavailable for part of this
transcript" and the line correction gives the other person the lines only they were speaking over. It also applies when the
one-to-one rule refused for `extra_speaker`. Branch `fix/name-clear-voices`; PR number on the checklist. **No migration, no
new setting, no endpoint or FE-guide change.** Live for new meetings on deploy; older ones change only when rebuilt.

Owner's decision, 2026-12-07 ("Yes, fix it"), reversing the "a large share stays blank" part of
`docs/sop/2026-11-25-speaker-naming-relaxed.md`.

## Why

Meeting 53 (Meet, 2026-12-07, "Luran Meeting", `transcript_source=skribby`): three people spoke (Meet: 478.4 s, 472.4 s,
381.1 s). Skribby made four voices and named **none** (on meeting 51 three days earlier it had named them itself; why it
differs is not known). Meet clearly led voice 0 with the first person (154.5 s against 47.9 s) and voice 1 with the second
(249.9 s against 58.8 s). Voice 2 was two people mixed. Because the third person led no voice and held over 10% of the lit
time, the candidate-only mode refused all of them: 272 of 272 lines unnamed.

Yesterday's untagged-speaker change (#292) was checked and is not involved: the same four results come out of the code
before and after it.

## How

| Rule | Before | Now |
|---|---|---|
| Candidate-only mode, people left without a voice | 10% of lit time or more: name nobody | Name the clearly identified voices; note them |
| Candidate-only mode after a one-to-one `extra_speaker` refusal | Blocked | Allowed |
| After a one-to-one `not_in_call` or `contradicted` refusal | Blocked | Blocked (unchanged) |
| What "clearly identified" means | unchanged | `meet_timeline.verdict`: enough seconds, enough of the voice, 3 times the runner-up, on Skribby's own candidate list |
| One-to-one rule itself, and `NAME_BY_MEET_TIMELINE=false` | unchanged | unchanged (a large share stays blank) |

The protection that remains is the margin: a voice with two people in it rarely has one of them at 3 times the other, and
stays "Unknown speaker". The cost accepted: where it does, the other person's lines carry the wrong name unless Meet showed
them speaking alone (the line correction then moves them).

## What's involved

`app/skribby.py` `_name_by_timeline` (two conditions). Tests: meeting-53 shape in `tests/test_speaker_naming_relaxed.py`;
older tests that asserted "stays blank" now assert the new rule (`test_speaker_naming_relaxed`, `test_one_to_one_naming`,
`test_meet_timeline_naming`).

## Verification

* The new tests failed before the change and pass after. 681 tests in the eight naming files pass against a local Postgres
  17; ruff check and format check pass.
* **Not proven live** until meeting 53 is rebuilt.

## Operate / roll back

* **Rebuild meeting 53** after merge and deploy (evidence kept to about 2026-12-14): dry run, then apply, per
  `docs/sop/2026-11-16-rebuild-meeting-from-evidence.md` with `ID=53`. Meeting 51's rebuild (evidence to 2026-12-11) can
  be done at the same time.
* **Roll back:** revert the PR (no migration). `NAME_BY_MEET_TIMELINE=false` also turns the mode off, with all timeline
  naming.

## Follow-ups

* Why Skribby names voices on one meeting and none on the next is unknown. If it keeps happening, ask Skribby, with the two
  bot ids, or re-run the model bake-off.
* The voice split is still the model's; a mixed voice cannot be separated by naming.
