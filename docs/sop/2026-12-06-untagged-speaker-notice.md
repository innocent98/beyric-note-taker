# SOP: a person with no tag is no longer invisible when Skribby named every tag

**What shipped.** When every diarization tag of a Google Meet meeting has a name and Meet's own speaking signal lit a
participant for 10 s or more whom no named tag stands for, the tags now carry `note: extra_speaker_small`, whatever that
person's share. Two things follow, both already built for the one-to-one rule: the meeting is marked
`speakers_incomplete` (the page shows "Speaker names unavailable for part of this transcript"), and the line correction
may move a line to that person when only they were lit over it. Branch `fix/untagged-speaker-notice`; the PR number is on
the checklist. **No migration, no new setting, no endpoint or FE-guide change** (`speakers_incomplete` stays a boolean; the
note lives in the saved evidence JSON). Live on deploy for new meetings; an existing meeting changes only when rebuilt.

**Nothing here is proven live.** It is proven on made-up fixtures of meeting 51's shape. The rebuild of meeting 51
(Operate) is the live proof.

## Why

Meeting 51 (Meet, 2026-12-04, "Luran Meeting", 2541 s, `elevenlabs/scribe-v2`, `transcript_source=skribby`), read from the
saved evidence. Meet lit three people: Adebayo Tosin 1040.9 s, Paul Iyanu 399.6 s, Oluwaseyi Daniel 259.2 s (**15.2%** of
1699.7 s). Skribby made four tags (two named Adebayo, two named Paul, the second only 9.7 s) and none for Oluwaseyi; about
200 s of his speech sits inside tags named after the other two (overlap with Meet's signal, which covers only part of the
speech). The meeting read `speakers_incomplete = false`.

Root cause on our side: both the notice and the destination list for moved lines hang on `EXTRA_SPEAKER_SMALL`, and that
note was set only by the routes that name a tag from nothing (one-to-one, timeline). Here Skribby had named every tag
itself (`given`), so no route ran, nobody checked for a person without a tag, and the correction had no one to move lines
to (`speaker_correction.extra_names` returns nothing without the note). The split itself is Skribby's (same family of
failure as meetings 34 and 46); this change makes it visible and lets Meet's signal repair the lines it can.

## How

`_note_untagged_people` (`app/skribby.py`), called at the end of `_resolve_tags` with the always-kept Meet reading:

| Question | Answer |
|---|---|
| When does it run | The events were kept, hold participant names and speaking intervals, and **every tag has a name** |
| What counts as untagged | A participant (not the note taker) lit 10 s or more in all (`_extra_share`, the same arithmetic as the one-to-one rule) whom no named tag stands for (`_in_the_call`, same loose name match as the naming) |
| Share limit | **None.** The one-to-one rule refuses to name above 10% because naming is a guess; here names are already given and nothing is refused, so a 15% speaker gets the notice too |
| What it changes | Only `note` on the named tags (never a name, never `how`) |
| When it stays silent | Zoom, Teams, failed fetch (no events); a tag left unnamed; no speaking intervals; a named tag that matches nobody in Meet's participant list (its person would look untagged by mistake) |
| Timeline switch | Independent of `NAME_BY_MEET_TIMELINE` (it reads the kept reading, like the one-to-one vetoes) |

Rejected: running it on partly named meetings too (meeting 39's shape). Their unnamed tags already read as "Unknown
speaker" and are judged by that share; widening there would also change line moves on a meeting we have measured.
Rejected: letting the correction move lines to any lit participant without the note (the destination guard of
`resolve_label` stays: a line never goes to a name nobody in the meeting is called by, unless the naming said that person
spoke).

## What's involved

| Path | Change |
|---|---|
| `app/skribby.py` | `_note_untagged_people`, called from `_resolve_tags` |
| `tests/test_speaker_naming_relaxed.py` | Part 3: meeting-51 shape (notice, moved lines, silent cases) |
| `tests/test_meet_timeline_naming.py` | Four older assertions now expect the note: their fixtures have Eve speaking on no tag |

## Verification

* Local: `ruff check`, `ruff format --check`, and the pure naming tests (`test_speaker_naming_relaxed`,
  `test_one_to_one_naming`, `test_meet_timeline_naming`, `test_speaker_correction`, `test_speaker_reattribution_report`:
  all pass). The database-backed tests (`test_skribby_evidence`, `test_rebuild_meeting_from_evidence`,
  `test_skribby_provider`) could not run here (no local Postgres); CI is their authority.
* Not proven live: see Operate.

## Operate / roll back

* **Roll back:** revert the PR; no migration. Meetings already stored keep their flag until rebuilt.
* **Rebuild meeting 51 (after merge and deploy; Adebayo runs it; its evidence is kept until about 2026-12-11).** The saved
  copy of Skribby's answer is read again with the new rule; transcript and notes of that one meeting are rewritten and the
  old ones saved first, restorable. Guarded blocks: `docs/sop/2026-11-16-rebuild-meeting-from-evidence.md`, use `ID=51`.
  Expect: `speakers_incomplete` true, and some of the ~200 s moved from Adebayo's and Paul's lines to Oluwaseyi's; lines
  Meet did not light stay where Skribby put them.

## Follow-ups

* The split is still Skribby's. If it keeps happening (34, 46, 51), re-run the model bake-off on meeting 51's audio (about
  0.21 USD) before deciding on a different model.
* Zoom and Teams give no speaking signal, so they cannot get this notice or line moves at all.
* A stray unnamed tiny tag disables the notice for its meeting (kept simple on purpose).
