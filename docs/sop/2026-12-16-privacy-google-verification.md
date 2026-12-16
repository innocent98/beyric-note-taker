# Privacy text corrected for Google's review (2026-12-16)

**What shipped.** Branch `fix/privacy-google-verification`. No migration, no `.env` change, no new permission.

**Why.** Google sent its verification compliance checklist. A reviewer compares the policy with the app. The policy described a Google Meet permission no screen asks for, and did not say that a calendar event's title stays with the meeting and is sent to OpenAI when someone asks for a document from that meeting (`app/recipes/generate.py`, `_label`).

**How.**

| Change | Where |
|---|---|
| Removed the "Google Meet" bullet | `web/components/legal/privacy-content.tsx`, `app/templates/privacy.html` |
| Calendar bullet lists the fields kept, what is dropped, retention, and the title's later uses | same |
| OpenAI bullet names the meeting title; Resend bullet says emails carry the meeting's name | same |
| "Last updated" 16 December 2026 on both pages, and `TERMS_VERSION` (a test keeps them equal; new accounts record it, nobody is asked again) | terms pages, `app/signup.py` |
| Removed "Google Meet calls you start on the spot" | `app/templates/landing.html` |
| Video script, reply draft, open question 2 | `docs/launch/` |

**Verification.** `tests/test_legal.py` (two new tests), `tests/test_web.py`, `tests/test_signup.py`, `tests/test_google_signin.py` on a scratch Postgres; `web/tests/legal.test.tsx`, `landing-v2`, `landing-security-copy`; ruff. The one failure on the way (the pinned Resend sentence) was fixed by adding a sentence instead of changing it. **Not verified:** the live pages (check after deploy), the Console, the video.

**Operate / roll back.** Deploys with main; revert the PR to roll back.

**Follow-ups.** The connect API still accepts `features: ["meet"]` (`app/calendar_api.py`) though no screen sends it; test `calendar.events.owned.readonly`; the lawyer reads the wording later (not a blocker).
