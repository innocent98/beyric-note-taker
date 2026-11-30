"""Request and response bodies of the JSON API (`app/api.py`).

The frontend generates its TypeScript types from these (see `scripts/export_openapi.py`).
"""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.recipes.blocks import Block
from app.recipes.picker_spec import PickerSpec, left_out_sentence


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)  # serialised as ISO 8601 ending in "Z"


UtcDatetime = Annotated[datetime, AfterValidator(_utc)]

Status = Literal["bot_sent", "processing", "ready", "failed"]
Step = Literal["waiting", "audio", "transcribing", "speakers", "notes", "done"]
ExtractionStatus = Literal["pending", "running", "done", "failed", "skipped"]
Tone = Literal["success", "danger", "info", "warning", "neutral"]
Platform = Literal["google_meet", "zoom", "teams"]
RetryBlock = Literal["not_failed", "no_audio", "no_speech", "audio_deleted"]


class Body(BaseModel):
    """Request bodies: no unknown fields, no coercion (`"3"` is not a template id)."""

    model_config = ConfigDict(extra="forbid", strict=True)


# ---- errors ----


class FieldError(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: list[FieldError] | None = None  # only on `validation_error`


class ErrorResponse(BaseModel):
    error: ErrorBody


# ---- session ----


class UserOut(BaseModel):
    email: str
    name: str | None
    is_admin: bool
    email_verified: bool
    # The IANA zone the person chose on Settings; null until they do (times are then UTC in mail,
    # and the browser's own zone on the pages).
    time_zone: str | None = None
    # Whether the person has confirmed the recording box (at sign-up, or on the card on the
    # Meetings page). False only for accounts older than the box that have not clicked it yet;
    # nothing is blocked while it is false.
    recording_acknowledged: bool


class UsageOut(BaseModel):
    # Seconds of recorded audio counted against the account, including meetings still running.
    # Under HOURS_MODE=enforce: the hours the person holds now minus what is left of them.
    used_seconds: int
    # The most the account may record in total; null when there is no cap (an admin). Under
    # HOURS_MODE=enforce: the hours the person holds now (every grant in force, spent or not).
    cap_seconds: int | None
    # The fields below are filled only under HOURS_MODE=enforce; otherwise they are all null.
    # trial, pilot, active, past_due, lapsed or none (a person with no hours, or an admin: see
    # `unlimited`). past_due (the 3 days of grace after a failed renewal) and lapsed come from a
    # subscription.
    state: str | None = None
    # Seconds the person may still record, counting meetings still running; null for an admin.
    seconds_left: int | None = None
    # `low` once 80% of the hours held are used, `out` when none is left, else null.
    warning: str | None = None
    # Whether a new recording would start now.
    can_record: bool | None = None
    # True for the platform admin: no limit, and `state` is not about plans.
    unlimited: bool | None = None
    # When the newest plan period in force ends, and when the trial in force ends (null if none).
    period_ends_at: datetime | None = None
    trial_ends_at: datetime | None = None


class BadgesOut(BaseModel):
    # Review items the user has not checked yet: the number on the Review item in the sidebar.
    review_open: int
    # Open tasks the user can see that are still marked New: the number on the Tasks item.
    tasks_new: int


class WorkspaceRef(BaseModel):
    """A workspace (a team) as the switcher and the toast name it."""

    id: int
    name: str
    # The person's own personal space (a workspace of one).
    is_personal: bool
    # `team` or `class`: `class` only changes the wording (Class, Students, Lecturer).
    kind: str


class OtherWorkspace(WorkspaceRef):
    # Unread notifications in this workspace: the switcher shows a dot when it is above zero, so
    # nothing in another workspace is missed.
    unread_notifications: int


class SessionState(BaseModel):
    authenticated: bool
    csrf_token: str
    # All four null while logged out.
    user: UserOut | None
    usage: UsageOut | None
    # Notifications the user has not read yet: the number on the bell.
    unread_notifications: int | None
    # Counts for the sidebar, for the ACTIVE workspace: the `X-Team-Id` header, else the person's
    # personal workspace (a team the caller is not in quietly gives the personal one).
    badges: BadgesOut | None
    # The workspace the counts above are about; null while logged out.
    active_workspace: WorkspaceRef | None
    # Every other workspace the person is in, with its unread notification count; null while
    # logged out.
    other_workspaces: list[OtherWorkspace] | None
    # Always true since the multi-team switch was removed (workspaces design, section 7): every
    # server lets a person belong to several teams. Kept so an older frontend keeps drawing the
    # team switcher; a new one need not read it.
    multi_team: bool


class Login(Body):
    email: str
    password: str


# ---- public account routes ----

PilotStateName = Literal["open", "full", "closed"]


class SignUp(Body):
    name: str = Field(max_length=2000)
    email: str = Field(max_length=2000)
    password: str = Field(max_length=2000)
    accept_terms: bool  # must be true: sign-up refuses with 422 `terms_required` otherwise
    # Must be true (the recording box): sign-up refuses with 422 `recording_ack_required`
    # otherwise, also when the field is missing.
    accept_recording: bool = False
    invite_token: str | None = Field(default=None, max_length=2000)


class EmailIn(Body):
    email: str = Field(max_length=2000)


class VerifyIn(Body):
    token: str = Field(max_length=2000)
    # The password chosen at sign-up: a verification link confirms only that one.
    password: str = Field(max_length=2000)


class ResetIn(Body):
    token: str = Field(max_length=2000)
    password: str = Field(max_length=2000)


class Accepted(BaseModel):
    """The one answer sign-up, resend and forgot-password give, whatever the address."""

    status: Literal["check_your_email"]


class Verified(BaseModel):
    status: Literal["verified"]


class PasswordChanged(BaseModel):
    status: Literal["password_changed"]


class PilotOut(BaseModel):
    state: PilotStateName
    # The Google email of a visitor who was turned away by `pilot_full` (a 15-minute cookie), so
    # the waitlist form can be pre-filled; otherwise null.
    prefill_email: str | None
    # Whether "Continue with Google" exists on this server (the OAuth client is configured).
    google_signin: bool


class WaitlistIn(Body):
    email: str = Field(max_length=2000)
    name: str | None = Field(default=None, max_length=2000)


class WaitlistAccepted(BaseModel):
    status: Literal["on_the_list"]


# ---- meetings ----


class NewMeeting(Body):
    url: str
    # Optional: left out (or null), the notes use the active workspace's default template (the
    # person's own choice for it, else its oldest), so a workspace is never one that cannot record.
    # A template named that is not a live one of the active workspace is 400 `template_required`.
    template_id: int | None = None
    # An optional name for the meeting. Cleaned like a calendar event's title (one plain line, cut
    # at 200 characters); blank or only spaces means no title, so the list shows "Google Meet
    # <code>". The 1000 is only a guard against a huge body, not the stored length.
    title: str | None = Field(default=None, max_length=1000)


class Regenerate(Body):
    template_id: int


class SpeakerRename(Body):
    """Every line labelled exactly `from` becomes `to`. When `to` is already a speaker of the
    meeting the two become one: that needs `merge: true` (else 409 `speaker_exists`)."""

    model_config = ConfigDict(extra="forbid", strict=True, populate_by_name=True)

    from_: str = Field(alias="from", min_length=1, max_length=200)
    to: str = Field(min_length=1, max_length=80)
    merge: bool = False


class TranscriptEdit(Body):
    """One edit of the transcript. `version` is the `transcript_version` of the page the person
    edited from (409 `transcript_changed` when the transcript has changed since). Send exactly one
    of: `rename`; or `line` (the 1-based row of the page) with `text`, `speaker` or both."""

    version: str = Field(min_length=1, max_length=64)
    rename: SpeakerRename | None = None
    line: int | None = Field(default=None, ge=1, le=100000)
    text: str | None = Field(default=None, max_length=5000)
    speaker: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def _one_edit(self) -> "TranscriptEdit":
        one_line = self.line is not None and (self.text is not None or self.speaker is not None)
        if (self.rename is not None) == one_line or (
            self.rename is not None and self.line is not None
        ):
            raise ValueError("send either `rename`, or `line` with `text` and/or `speaker`")
        if self.rename is None and self.line is None:
            raise ValueError("send either `rename`, or `line` with `text` and/or `speaker`")
        return self


class TranscriptRestore(Body):
    version: str = Field(min_length=1, max_length=64)


class MeetingSummary(BaseModel):
    id: int
    title: str
    platform: Platform
    native_id: str
    status: Status
    step: Step
    status_text: str
    status_tone: Tone
    template_id: int
    # The name of the template the notes were written with: its name now, or the name it had when
    # it was deleted (a deleted template is no longer in GET /api/templates).
    template_name: str
    created_at: UtcDatetime
    # How many tasks this meeting has that the caller may see ("8 tasks" on the meetings list).
    tasks_count: int


TranslationLanguage = Literal["fr", "es"]
TranslationStatus = Literal["translating", "ready", "failed"]


class TranslationBrief(BaseModel):
    """What the meeting page needs to know about a translation without fetching it."""

    language: TranslationLanguage
    status: TranslationStatus
    # True for a finished translation of text that has since changed (the notes were rewritten):
    # offer "Translate again".
    stale: bool


class SeriesRef(BaseModel):
    """A recurring meeting as the meeting page's "Series" row links to it."""

    id: int
    # Plain text. Never render as HTML or a link target.
    title: str


class QuestionOut(BaseModel):
    """One open question of a meeting. `carriable` is false for a meeting that is not in a
    recurring meeting: draw no toggle then. The toggle's states: `resolved` (draw "Resolved"),
    else `carry` ("On next agenda"), else "Add to next agenda"."""

    id: int
    text: str
    carriable: bool
    carry: bool
    resolved: bool
    # Only the meeting's owner and the team's owners and admins may change it.
    can_update: bool


class TeamRef(BaseModel):
    id: int
    name: str


class ShareRequest(BaseModel):
    # The team to share with. Omitted, the caller's default team is used (what the frontend before
    # multi-team sends); 422 `team_required` when that would be a guess (two or more teams).
    team_id: int | None = None


class MoveRequest(BaseModel):
    team_id: int


class MeetingDetail(MeetingSummary):
    # The workspace this meeting lives in (workspaces design, 12.2). The page may be opened from
    # any workspace (a link, an email, a notification): the web switches to this one and says so.
    # `workspace` is null only when the reader is not a member of that team (it is not theirs to
    # name).
    workspace_team_id: int
    workspace: WorkspaceRef | None = None
    # Set (never null) when status is "failed", null otherwise.
    failure_reason: str | None
    # The note taker's Google address, when the page may tell the owner to add it to the event's
    # guest list so the bot skips the waiting room: only for a Google Meet meeting whose bot is
    # waiting to be let in or was not, and only while the server is set up for it. Null otherwise
    # (always null for Zoom and Teams, whose bot waits for the host). Public, not a secret.
    bot_invite_email: str | None = None
    # Why a failed meeting cannot be retried; null when it can, and null unless failed.
    retry_block: RetryBlock | None
    retry_block_message: str | None
    can_cancel: bool
    # True while the bot is in the call (waiting to be let in does not count; use cancel):
    # `POST /end` stops it and the notes are written from what it recorded.
    can_end: bool
    can_retry: bool
    can_regenerate: bool
    # True for the owner of a meeting that is ready or failed: `DELETE /api/meetings/{id}` is 409
    # `meeting_active` while the bot is in the call or the notes are being written.
    can_delete: bool
    # Whether the meeting is shared with the owner's team (the "Share with team" switch). Only the
    # owner may change it: `can_share` is false for a teammate reading a shared meeting.
    shared_with_team: bool
    can_share: bool
    # Who recorded it, for a teammate reading a shared meeting ("Shared by Dan"); null for the
    # owner's own view.
    shared_by: str | None
    # The team the meeting is shared with or, when `owned_by_team`, the team that owns it; null for
    # a private meeting. A moved meeting belongs to its team: it stays if the recorder leaves.
    team: TeamRef | None = None
    owned_by_team: bool = False
    # True for the recorder while the meeting is shared with `team` because of their own "Share my
    # new meetings with" setting (`GET /api/settings/auto-share`), and not by hand or by the
    # workspace's default: the page says "Shared with <team> by your auto-share rule". False for
    # everyone else (a teammate never sees it), for a private or moved meeting, and as soon as the
    # recorder shares, unshares or moves it themselves. Additive: older clients ignore it.
    shared_by_auto_share: bool = False
    # True for the recorder after they pressed "Keep private" on a meeting recorded in a team
    # workspace, until they share it again: the card says "You kept this meeting private" and offers
    # "Share with <team>". False for everyone else and for a meeting that was simply never shared
    # (a personal workspace, or a team that has switched sharing off). Additive.
    kept_private: bool = False
    # The recorder of a finished, private or shared meeting may move it to a team they belong to
    # the team's owners and admins may move a team's meeting back to its recorder.
    can_move: bool = False
    can_move_back: bool = False
    join_attempts: int
    max_join_attempts: int
    bot_left_early: bool
    speakers_incomplete: bool
    # Seconds until the page should ask again; null once the meeting is ready or failed, except
    # while a failed join counts down its wait before it can be sent again.
    refresh_after_seconds: int | None
    # True while the meeting is bot_sent or processing and the background worker has not checked
    # in for over 20 minutes, so nothing will move until it is running again. False otherwise.
    worker_stale: bool
    # While Google has refused the first bot and the worker is pausing before it sends the second:
    # about when that happens (the status is still "bot_sent"). Null otherwise.
    join_retry_at: UtcDatetime | None
    # Where reading the notes into decisions, open questions and review items stands; null unless
    # the meeting is ready. `pending` and `running` are one state for the screen (a few seconds,
    # or a few minutes if the worker is busy); `failed` means it gave up after three tries (the
    # lists read from the notes are still there, only the "heard as" hints are missing, and
    # rewriting the notes starts it again); `skipped` is an older meeting that only has decisions.
    extraction_status: ExtractionStatus | None
    # Only when status is "ready", else null. `notes_html` is `notes` rendered by the server's
    # escaping markdown renderer: show it as HTML, and copy `notes`.
    notes: str | None
    notes_html: str | None
    # The speaker-labelled transcript when there is one, else the plain one, else null.
    transcript: str | None
    # The transcript editor. `can_edit_transcript`: the one who may change the meeting (its
    # recorder, a team's owner or admin) and it is `ready`; false for a teammate who can only read
    # it. `transcript_version` is what an edit sends back (a hash of `transcript`; null with no
    # transcript). `transcript_edited` is true while a person's edit is in place (Restore original
    # is then possible); `transcript_edited_at` and `transcript_edited_by` say when and by whom the
    # last edit was made. `notes_outdated`: the notes were written from different words than
    # `transcript` now holds, so they (and the decisions, open questions and tasks read from them)
    # are not what the page shows until the owner rewrites the notes. Nothing is rewritten for them.
    can_edit_transcript: bool = False
    transcript_version: str | None = None
    transcript_edited: bool = False
    transcript_edited_at: UtcDatetime | None = None
    transcript_edited_by: str | None = None
    notes_outdated: bool = False
    # The translations this meeting has (any state), at most one per language; empty unless ready.
    translations: list[TranslationBrief]
    # Length of the recording in seconds (what the hours cap counts); null until the recording
    # has been prepared, and for a meeting that never recorded.
    duration_seconds: int | None
    # The people named in the speaker-labelled transcript, in the order they first speak. Empty
    # when the transcript has no speaker names.
    participants: list[str]
    # For the page's "Decisions and review" card: this meeting's decisions that are still shown on
    # the Decisions screen, and its review items not yet checked. Both 0 unless the meeting is
    # ready; read `extraction_status` before trusting a 0 while it is pending or running.
    decisions_count: int
    review_open_count: int
    # The meeting's action items as tasks, in the order of the notes. Empty until the extraction
    # has run (read `extraction_status`) and when the owner has tasks switched off.
    tasks: list["TaskOut"]
    # The recurring meeting this belongs to when the caller's team has it (the "Series" row of
    # Details links to `/series/{id}`); null otherwise.
    series: "SeriesRef | None" = None
    # True for the owner's meeting that is in no series when its link was used for another of their
    # meetings: draw "Make this a recurring meeting?" (`POST /api/meetings/{id}/recurring`).
    suggest_recurring: bool = False
    # True when the caller may put this meeting into a recurring meeting by hand ("Add to
    # recurring meeting", "Make this a recurring meeting?"): the recorder, and for a meeting
    # shared to or moved to a team only if they are an owner or admin of it (a private
    # meeting: always). false: do not draw either control. A meeting already in a recurring
    # meeting still shows its link.
    can_make_recurring: bool = False
    # The team to name in `X-Team-Id` when listing and making recurring meetings for THIS
    # meeting (the "Add to recurring meeting" picker): its owning or shared team, else the
    # recorder's Personal space (a private meeting's), as the server will check the attach.
    # null for anyone but the recorder, or when there is none. Use it instead of guessing from
    # `team`, which is null for a private meeting.
    recurring_team_id: int | None = None
    # The meeting's open questions with their "On next agenda" state; empty unless ready.
    open_questions: list["QuestionOut"] = []


class MeetingList(BaseModel):
    meetings: list[MeetingSummary]
    has_more: bool
    next_before_id: int | None
    # True when the background worker has not checked in for over 20 minutes.
    worker_stale: bool
    # Seconds until the list should ask again: set while any listed meeting is bot_sent or
    # processing (its status text can change), null otherwise. The same cadence as the meeting.
    refresh_after_seconds: int | None


# ---- templates ----


class TemplateIn(Body):
    name: str
    instructions: str


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    instructions: str


class TemplateList(BaseModel):
    templates: list[TemplateOut]


class TemplateCopyOut(BaseModel):
    """`copied` templates were added to the active workspace, `skipped` already had that name;
    `templates` is the workspace's list afterwards."""

    copied: int
    skipped: int
    templates: list[TemplateOut]


# ---- vocabulary ----


class NewTerm(Body):
    term: str


class TermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    term: str


class TermList(BaseModel):
    terms: list[TermOut]


class TermCopyOut(BaseModel):
    """`copied` terms were added to the active workspace, `skipped` were there already; `terms` is
    the workspace's list afterwards."""

    copied: int
    skipped: int
    terms: list[TermOut]


# ---- email preferences ----


class EmailPreferencesIn(Body):
    """`notify_email` must be a JSON boolean (the string "false" is refused) and nothing else may
    be sent: this body cannot change any other setting."""

    notify_email: bool


class EmailPreferencesOut(BaseModel):
    """`notify_email`: whether the owner of a meeting is emailed when its notes are ready. On
    unless it was turned off. Sign-in mail (verification, password reset) is not affected."""

    notify_email: bool


# ---- notifications ----

Severity = Literal["info", "warning", "error"]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    severity: Severity
    title: str
    body: str
    meeting_id: int | None
    created_at: UtcDatetime
    read_at: UtcDatetime | None


class NotificationList(BaseModel):
    notifications: list[NotificationOut]
    has_more: bool
    next_before_id: int | None


class UnreadCount(BaseModel):
    unread_notifications: int


# ---- admin ----

AdminStatus = Literal["active", "suspended"]
MAX_CAP_SECONDS = 1000 * 3600  # an admin override or default of more than 1000 hours is a typo


class AdminUser(BaseModel):
    id: int
    email: str
    name: str | None
    is_admin: bool
    status: Literal["active", "suspended"]
    email_verified: bool
    has_password: bool
    has_google: bool
    created_at: UtcDatetime
    last_login_at: UtcDatetime | None
    used_seconds: int
    # What the user may record in total (their override, else the default); null = no cap.
    cap_seconds: int | None
    # The admin's per-user override alone; null = the default applies.
    hours_cap_override: int | None


class AdminUserList(BaseModel):
    users: list[AdminUser]
    has_more: bool
    next_before_id: int | None


class AdminUserPatch(Body):
    """Only the fields present are changed. `hours_cap_seconds: null` clears the override."""

    status: AdminStatus | None = None
    hours_cap_seconds: int | None = Field(default=None, ge=0, le=MAX_CAP_SECONDS)


class AdminDeleting(BaseModel):
    status: Literal["deleting"]


class AdminResetLink(BaseModel):
    # Shown once and never stored in the clear. Valid for 30 minutes, single use.
    reset_url: str


class AdminWaitlistEntry(BaseModel):
    id: int
    email: str
    name: str | None
    status: Literal["waiting", "invited", "joined", "removed"]
    created_at: UtcDatetime
    invited_at: UtcDatetime | None


class AdminWaitlist(BaseModel):
    entries: list[AdminWaitlistEntry]
    has_more: bool
    next_before_id: int | None


class AdminInvite(BaseModel):
    # True when the invitation was queued as an email. When it is false (no mail provider) the
    # admin must hand `invite_url` over; it is null when the mail was queued.
    emailed: bool
    invite_url: str | None
    expires_at: UtcDatetime


class AdminPilot(BaseModel):
    signups_open: bool
    max_accounts: int | None
    default_hours_cap_seconds: int | None
    password_signup_enabled: bool
    # Accounts that hold a slot now (non-admin, not deleted, plus live invitations).
    slots_taken: int
    state: PilotStateName


class AdminPilotIn(Body):
    signups_open: bool
    max_accounts: int | None = Field(ge=0, le=10_000)
    default_hours_cap_seconds: int | None = Field(ge=0, le=MAX_CAP_SECONDS)
    password_signup_enabled: bool


class AdminMailFailure(BaseModel):
    id: int
    to_email: str
    template: str
    attempts: int
    last_error: str | None
    created_at: UtcDatetime


class AdminMailFailures(BaseModel):
    failures: list[AdminMailFailure]


# ---- decisions and review ----


class MeetingRef(BaseModel):
    id: int
    title: str
    platform: Platform
    created_at: UtcDatetime


DecisionStatus = Literal["approved", "proposed", "replaced", "rejected"]


class DecisionRef(BaseModel):
    """Another decision the caller may read, named by its words."""

    id: int
    text: str


class DecisionTaskRef(BaseModel):
    """A task that carries a decision out. Only tasks the caller may see, never a suggested one."""

    id: int
    title: str
    status: Literal["todo", "doing", "done"]


class DecisionOut(BaseModel):
    id: int
    text: str
    # `approved` (the default), `proposed` (the model read it as suggested, not agreed), or
    # `replaced` / `rejected` (a person set it).
    status: DecisionStatus
    # A speaker of the transcript, only when the code found the name there; else null.
    decided_by: str | None
    # The words that show the decision, only when the code found them in the transcript.
    quote: str | None
    # Who said `quote` (the speaker label of the transcript row it was found in) and which row:
    # `line` is the 1-based row of the transcript the meeting page shows (open
    # `/meetings/{id}?tab=transcript&line={line}`). Both null when there is no quote or it was not
    # found again; never a time.
    quote_speaker: str | None
    line: int | None
    # A day a person chose to look at this decision again; null for none.
    revisit_on: date | None
    # Only meaningful when `status` is `replaced`; null if none was chosen or the caller may not
    # read it.
    replaced_by: DecisionRef | None
    # The decisions that name this one as their replacement (that the caller may read).
    replaces: list[DecisionRef]
    related_tasks: list[DecisionTaskRef]
    # The caller recorded the meeting: they may change the status and the revisit date.
    can_edit: bool


class DecisionGroup(BaseModel):
    meeting: MeetingRef
    decisions: list[DecisionOut]


class DecisionCounts(BaseModel):
    """The tab counts: over the caller's whole log, whatever tab or search is showing."""

    all: int
    approved: int
    proposed: int
    replaced: int
    rejected: int


class DecisionList(BaseModel):
    # One group per meeting, newest meeting first; decisions in the notes' order.
    groups: list[DecisionGroup]
    has_more: bool
    # Pass as `before_id` for the next page of meetings.
    next_before_id: int | None
    counts: DecisionCounts
    # Approved and proposed decisions with a revisit date in this week (Monday to Sunday of the
    # caller's time zone): the banner. No mail or notification goes with it.
    due_this_week: int


class DecisionPatch(Body):
    """A partial change: send only the fields that change. `revisit_on` and `replaced_by_id` set to
    null clear them. `status` cannot be null."""

    status: DecisionStatus | None = None
    revisit_on: date | None = Field(None, strict=False)
    # A decision in the caller's log; only with status `replaced` (also in the same request).
    replaced_by_id: int | None = Field(None, ge=1, le=9223372036854775807)

    @field_validator("revisit_on")
    @classmethod
    def _sane_day(cls, value: date | None) -> date | None:
        if value is not None and not date(2000, 1, 1) <= value <= date(2100, 12, 31):
            raise ValueError("The day must be between 2000-01-01 and 2100-12-31.")
        return value


class ReviewItemOut(BaseModel):
    id: int
    # The "Please check" bullet, as the notes say it.
    text: str
    # Set only when the bullet is about a name or term the transcript has and that may have been
    # misheard: the word as it was transcribed. Show the "Correct spelling" box only then.
    heard_as: str | None
    checked_at: UtcDatetime | None
    meeting: MeetingRef


class ReviewList(BaseModel):
    items: list[ReviewItemOut]
    # How many items are open in all (the sidebar badge), whatever `state` was asked for.
    open_count: int
    # True when more than 200 matched and only the newest 200 are listed.
    truncated: bool


class ReviewTermIn(Body):
    term: str


class ReviewTermOut(BaseModel):
    item: ReviewItemOut
    term: TermOut


# ---- translation and settings ----


class TranslationIn(Body):
    # `fr` or `es`. Anything else is 422 `language_unsupported` (English is the original).
    language: str


class TranslationOut(BaseModel):
    language: TranslationLanguage
    status: TranslationStatus
    stale: bool
    # Only when status is "ready", else null. `notes` is Markdown whose headings come from a fixed
    # dictionary; `notes_html` is it rendered with links and raw HTML off (show it as HTML, copy
    # `notes`). `transcript` has the original's lines and `[Name]:` labels, as plain text to show
    # escaped; it is null when the meeting has no transcript.
    notes: str | None
    notes_html: str | None
    transcript: str | None
    # Only when status is "failed": a short code and a plain sentence to show.
    failure_code: str | None
    failure_message: str | None
    updated_at: UtcDatetime


class LanguagePreferencesOut(BaseModel):
    # `en` means the original (no translation); `fr` or `es` opens meetings in that language
    # when a translation exists.
    default_language: Literal["en", "fr", "es"]


class RecordingAckOut(BaseModel):
    # Always true in an answer: the acknowledgement is stored (the first time it is made).
    recording_acknowledged: bool


class AutoShareOut(BaseModel):
    # The team the caller's new meetings are shared to when their notes are first written, or null
    # when they chose none (the team default, if any, then applies to owners and admins as before).
    team_id: int | None


class AutoShareIn(Body):
    # A team the caller belongs to (404 for any other, 409 `personal_team` for their personal
    # space), or null to choose none.
    team_id: int | None = None


class TimeZoneOut(BaseModel):
    # The stored IANA zone name, or "UTC" when none was ever chosen.
    time_zone: str
    # True once the person chose one (or used their device); false while "UTC" is only the default.
    is_set: bool


class TimeZoneIn(Body):
    # An IANA zone name such as "Africa/Lagos"; anything the server does not know is 422
    # `time_zone_unsupported`.
    time_zone: str


class BotNameOut(BaseModel):
    # The name the person chose for the note taker, or null while they use the server default.
    bot_name: str | None
    # The server default, read from the server (never hard-coded in the page): what the bot is
    # called when `bot_name` is null. Shown as the form's placeholder and in its help text.
    bot_name_default: str
    # The soft warning for a name that sounds like a recorder ("Bot", "Notetaker", "Recording",
    # "Transcription", "AI", whole words): `null` for an ordinary name. It never stops a save.
    warning: str | None = None
    # The server's switch (`BOT_NAME_APPLIES_WHEN_SIGNED_IN`), read only.
    bot_name_applies_when_signed_in: bool = False
    # The name the signed-in Google Meet bot always shows (the Google account's own name,
    # `SKRIBBY_ACCOUNT_NAME`), or `null` when the page should say nothing about Meet's name (no
    # signed-in account, no account name set, or the switch above is on). The page says: "On Google
    # Meet the note taker always shows its own name, "<this>". Your name shows on Zoom and Teams."
    meet_account_name: str | None = None


class DisplayNameOut(BaseModel):
    # The caller's name as stored (`null` for an account that never had one: the first Google
    # sign-in without a name and the owner account made by the migration).
    name: str | None


class DisplayNameIn(Body):
    # 1 to 100 characters after whitespace is collapsed; control, direction and invisible
    # characters are removed. Empty (or nothing visible) is 422 `name_invalid`, so is a longer name.
    # `max_length` only keeps an absurd body from being cleaned at all (422 `validation_error`):
    # far above the rule, so every ordinary too-long name still gets `name_invalid` and its words.
    name: str = Field(max_length=2000)


class BotNameIn(Body):
    # Trimmed and checked by the server: at most 50 characters after whitespace is collapsed, no
    # hidden or control characters, no email address, no web address; anything else is 422
    # `bot_name_invalid` with a plain message. Null or an empty string clears it (the default).
    # `max_length` is far above the rule (see `DisplayNameIn`): only an absurd body is refused by
    # the model, with 422 `validation_error`.
    bot_name: str | None = Field(default=None, max_length=2000)


class LanguagePreferencesIn(Body):
    # `en`, `fr` or `es`; anything else is 422 `language_unsupported`.
    default_language: str


# ---- tasks ----

TaskStatus = Literal["todo", "doing", "done"]
TaskSource = Literal["ai", "manual"]
TaskConfidence = Literal["high", "medium", "low"]


class PersonOut(BaseModel):
    """A member of the caller's team who can be given a task."""

    user_id: int
    name: str
    is_you: bool


class TaskOut(BaseModel):
    id: int
    # Plain text, at most 200 characters. Never render it as a link or as HTML.
    title: str
    status: TaskStatus
    # The teammate it is assigned to; null is "Needs owner".
    assignee: PersonOut | None
    # The name as said in the meeting, kept when nobody on the team matched it. The drawer's
    # "was named as the owner in the meeting, but is not on your team" line reads this.
    spoken_owner: str | None
    due_date: date | None
    # The words about timing as said ("before Friday"), also when no date could be worked out.
    due_phrase: str | None
    # The words from the transcript that show the task, at most 300 characters, plain text.
    # Null when none was found in the transcript (see `unverified`) and for a manual task.
    quote: str | None
    is_new: bool
    # The quote the AI gave was not found in the transcript, so none is shown: worth a look.
    unverified: bool
    source: TaskSource
    # The meeting's date in its owner's time zone; the day it was made for a manual task.
    assigned_on: date | None
    done_at: UtcDatetime | None
    created_at: UtcDatetime
    # True when the task came from a meeting. `meeting` is set only when the caller may read that
    # meeting: someone given a task from a private meeting sees the task and its quote, nothing
    # else (spec 8.2), so for them `from_meeting` is true and `meeting` is null.
    from_meeting: bool
    meeting: MeetingRef | None
    # The project and milestone it is filed under (ids of `GET /api/projects` and
    # `GET /api/milestones`), null for none.
    project_id: int | None
    milestone_id: int | None
    # The sprint it is planned into (ids of `GET /api/sprints`), null is the Backlog.
    sprint_id: int | None
    # Moved on from a sprint that closed with it unfinished ("Carried over").
    carried: bool
    # Filing was a guess (one keyword hit, or a tie): show "Check project" until someone confirms
    # (`PATCH` with `check_project: false`) or picks a project.
    check_project: bool
    # Suggested tasks: the model was unsure of this action item, so it waits for a person to accept
    # it (`POST /api/tasks/{id}/accept`) or dismiss it (`DELETE`). While it waits it is on no board
    # and in no count or mail; `GET /api/tasks?suggested=true` lists these, and a meeting's task
    # list marks them. Editing one leaves it suggested.
    suggested: bool
    # What the model said about the item: `high`, `medium` or `low`. Null for a task made by hand
    # or before suggestions existed. Every new AI task carries one.
    confidence: TaskConfidence | None
    # Plain words on why a `medium` or `low` item is unclear ("Offered on a condition: ..."), at
    # most 120 characters. Null for a `high` item, for older tasks and for someone who may not read
    # the meeting (the reason can quote the speaker). Never a link or HTML.
    reason: str | None
    # Who said the `quote`, and the 1-based row of the meeting's transcript page that holds it
    # (open `/meetings/{id}?tab=transcript&line={quote_line}`). Both null unless the caller may
    # read the meeting and the quote was found in its transcript, and they are worked out only for
    # a suggested task and for `GET /api/tasks/{id}` and accept (a long board list leaves them
    # null). No time is stored or shown.
    quote_speaker: str | None
    quote_line: int | None
    # What the caller may do with it, so the screen shows only what will work.
    can_update: bool  # status, due date, project, milestone
    can_edit: bool  # the title
    can_assign: bool  # give it to someone else, or to nobody
    can_claim: bool  # take a task that has no owner yet
    can_delete: bool
    # Whether the caller may accept or dismiss it: only ever true for a suggested task, and for
    # whoever may edit the task or owns the meeting it came from (a member who owns their own
    # meeting may decide its suggestions; a teammate who merely reads it may not).
    can_decide: bool


class AttentionOut(BaseModel):
    # Open tasks with no owner.
    needs_owner: int
    # Open tasks whose quote could not be found in the transcript.
    unverified: int
    # Open tasks filed into a project by a guess ("1 needs its project checked").
    check_project: int


class TaskList(BaseModel):
    tasks: list[TaskOut]
    # Who the caller can give a task to (the active members of their team).
    people: list[PersonOut]
    # Counted over every open task the caller can see, not only this page or filter.
    attention: AttentionOut
    has_more: bool
    next_before_id: int | None


class MeetingTasks(BaseModel):
    # Every task of the meeting, the suggested ones too (each marks itself with `suggested`).
    tasks: list[TaskOut]
    # How many different people the tasks that were created (not the suggested ones) are assigned
    # to ("8 tasks created, assigned to 3 people, 2 to confirm").
    assigned_people: int
    # How many of the tasks are suggested and wait for a person: the ", K to confirm" tail, shown
    # only when above 0.
    to_confirm: int
    extraction_status: ExtractionStatus | None


class TaskCreate(Body):
    # Empty is allowed: the drawer opens a blank task and fills the title in. At most 200.
    title: str = Field("", max_length=200)
    assignee_user_id: int | None = None
    # YYYY-MM-DD.
    due_date: date | None = Field(None, strict=False)
    status: TaskStatus = "todo"
    # A project of the caller's team (the Tasks screen files a new task under the open tab).
    project_id: int | None = None
    # An open sprint of the team's series for that project; null is the Backlog. Left out, the
    # sprint follows the due date: none is the Backlog, one inside or before the current sprint
    # is the current sprint, a later one is the next.
    sprint_id: int | None = Field(None, ge=1, le=9223372036854775807)


class TaskPatch(Body):
    """A partial change: send only the fields that change. A field you leave out is untouched;
    `assignee_user_id` and `due_date` set to null clear them."""

    title: str | None = Field(None, max_length=200)
    status: TaskStatus | None = None
    assignee_user_id: int | None = None
    due_date: date | None = Field(None, strict=False)
    # A project of the task's team, or null for none; choosing one clears `check_project`.
    project_id: int | None = None
    # A confirmed milestone of the task's team, or null for none.
    milestone_id: int | None = None
    # `false` is "this project is right"; the server sets it, `true` is refused.
    check_project: bool | None = None
    # An open sprint of the task's team (its series for the task's project), or null for the
    # Backlog. Owners and admins, and the maker of a manual task, only.
    sprint_id: int | None = Field(None, ge=1, le=9223372036854775807)


class TasksSettingsOut(BaseModel):
    # "Create tasks from action items": off means a meeting's action items stay only in its notes.
    auto_create_tasks: bool
    # "Email assignees": off means nobody is emailed about the tasks of this person's meetings.
    email_assignees: bool
    # "Ask before adding unclear tasks": on means an action item the model is unsure about waits
    # under Suggested tasks; off means every action item becomes a task. On by default. Turning
    # it off does not move the tasks already waiting.
    ask_before_unclear: bool


class TasksSettingsIn(Body):
    auto_create_tasks: bool
    email_assignees: bool
    # Left out: unchanged.
    ask_before_unclear: bool | None = None


class ExtractQueued(BaseModel):
    extraction_status: ExtractionStatus


TeamRole = Literal["owner", "admin", "member"]
SprintLength = Literal["week5", "week7", "week14", "month1", "month3", "month6", "custom"]
ProjectSprintLength = Literal["week5", "week7", "week14", "month1", "month3", "month6"]
InviteRole = Literal["admin", "member"]
InviteStatus = Literal["pending", "expired"]
InviteOutcome = Literal["sent", "resent", "already_member", "already_invited", "invalid_email"]


class TeamSummary(BaseModel):
    """One of the caller's teams, as the switcher lists it."""

    id: int
    name: str
    # The caller's role in it.
    role: TeamRole
    # Active members, the caller included.
    member_count: int
    # The caller's own permanent space: never left, nobody is invited into it, nothing is shared
    # to it. Show it as "Personal", not as a team to share with.
    is_personal: bool
    # The team a request with no `X-Team-Id` acts on (what the frontend before multi-team uses).
    is_default: bool
    can_manage: bool
    # `class` is a team the lecturer owns and students join as members: the same workspace, said in
    # a school's words (Class, Students, Lecturer) and sharing every meeting with its members by
    # default. `team` for everything else, the personal space included.
    kind: Literal["team", "class"]


class TeamList(BaseModel):
    teams: list[TeamSummary]
    # How many more teams the caller may create now on their plan. Null: as many as they like
    # (the Scale plan, an admin).
    can_create_more: int | None
    # The team workspaces the caller owns besides their personal one (what the limit counts: a team
    # they only belong to never does).
    owned_teams: int
    # How many they may own on their live plan: 0 on Free (a trial counts as Free), 3 Starter,
    # 10 Pro; null is unlimited. A plan that lapses or drops never removes a workspace:
    # `owned_teams` can then be above this, and only creating another is refused.
    max_owned_teams: int | None
    # The name of the caller's live plan (null on Free), for "your plan owns up to 3 teams".
    plan_name: str | None
    # What to tell the caller when they cannot make another team (the same sentence a refused
    # `POST /api/teams` carries in 409 `team_limit`, naming the plan to upgrade to); null while they
    # still can.
    limit_message: str | None


class TeamCreate(Body):
    name: str
    # `class` changes the wording only (Class, Students, Lecturer) and switches "share new
    # meetings with the members" on; it counts toward the plan's owned-team limit like any team.
    kind: Literal["team", "class"] = "team"


class TeamOut(BaseModel):
    id: int
    name: str
    # True for the caller's personal space (see `TeamSummary.is_personal`).
    is_personal: bool = False
    # `class` or `team` (see `TeamSummary.kind`): which words the screens use.
    kind: Literal["team", "class"] = "team"
    # The team default for "Share with team": new meetings of the team's owner and admins are
    # shared when their notes are first written. Off by default; members' meetings are never
    # shared by it.
    share_new_meetings: bool
    # "Remind attendees before recurring meetings" (Settings, owners and admins): off by default.
    # `reminder_timing` is `1h`, `30m` or `both`.
    reminders_on: bool
    reminder_timing: Literal["1h", "30m", "both"]
    my_role: TeamRole
    # Sprint settings (W9, Settings > Sprints; owners and admins change them): the length key,
    # the number of days when it is `custom`, and "Monday to Friday" for `week5`.
    sprint_length: SprintLength
    sprint_custom_days: int
    sprint_align_weekdays: bool
    member_count: int
    # Live (not expired) invitations; they count toward the pilot's accounts.
    pending_invites: int
    # Owner or admin: invite, remove members, edit the team and everyone's aliases.
    can_manage: bool
    # Owner only: change roles.
    can_change_roles: bool


class TeamPatch(Body):
    name: str | None = Field(None, min_length=1, max_length=100)
    share_new_meetings: bool | None = None
    reminders_on: bool | None = None
    reminder_timing: Literal["1h", "30m", "both"] | None = None
    sprint_length: SprintLength | None = None
    sprint_custom_days: int | None = Field(None, ge=1, le=365)
    # `true` is refused unless the length is `week5`.
    sprint_align_weekdays: bool | None = None


class TeamMemberOut(BaseModel):
    user_id: int
    # Plain text: the account name, or the part of the email before the @.
    name: str
    email: str
    role: TeamRole
    is_you: bool
    # How the person is named aloud in meetings, for matching task owners ("Matched in meetings
    # as"). Plain text.
    aliases: list[str]
    open_tasks: int
    joined_at: UtcDatetime
    can_change_role: bool
    can_edit_aliases: bool
    # True for removing someone else, and for "Leave team" on your own row.
    can_remove: bool


class TeamInviteOut(BaseModel):
    id: int
    email: str
    name: str | None
    role: InviteRole
    # `expired`: the link no longer works; Resend sends a new one.
    status: InviteStatus
    invited_by: str | None
    last_sent_at: UtcDatetime | None
    expires_at: UtcDatetime


class TeamMembers(BaseModel):
    members: list[TeamMemberOut]
    invites: list[TeamInviteOut]


class TeamMemberPatch(Body):
    """Change a role (owner only) and/or the aliases (an owner or admin, or the person themselves).
    Aliases replace the whole list."""

    role: InviteRole | None = None
    aliases: list[str] | None = Field(None, max_length=20)


class Invitee(Body):
    email: str = Field(max_length=254)
    # What you call them; becomes one of their aliases when they join. Optional.
    name: str | None = Field(None, max_length=100)


class InvitesIn(Body):
    invitees: list[Invitee] = Field(min_length=1, max_length=10)
    role: InviteRole = "member"


class InviteResult(BaseModel):
    email: str
    status: InviteOutcome
    invite: TeamInviteOut | None


class InvitesCreated(BaseModel):
    results: list[InviteResult]


class InvitePreview(BaseModel):
    """What an invitation link says, for the page that opens it (public: the token is the key)."""

    # The address the invitation was sent to: the account must use it.
    email: str
    # What the inviter calls them, if they said.
    name: str | None
    role: InviteRole
    team_name: str
    # Plain text; null when the inviter's name is not plainly a name.
    inviter_name: str | None
    # True when an account already has this address: sign in and accept. False: sign up with the
    # link (`invite_token` on `POST /api/signup`), or continue with Google.
    has_account: bool
    expires_at: UtcDatetime


class AcceptInviteIn(Body):
    token: str = Field(max_length=2000)


MeetingDetail.model_rebuild()


class SlackIn(Body):
    # The pasted incoming-webhook address; checked and stored encrypted, never returned.
    webhook_url: str = Field(max_length=300)


class SlackOut(BaseModel):
    connected: bool
    # `connected`, or `failing` after the last post was refused; null when not connected.
    status: str | None
    # A fixed sentence about the last failure; null while posts work.
    last_error: str | None
    last_posted_at: datetime | None
    # Whether the caller may connect or disconnect (owner or admin).
    can_manage: bool


# ---- Share notes by email (W6, spec section 10) ----


class ShareRecipientIn(Body):
    email: str = Field(max_length=254)
    # What the sender calls them; optional. A teammate's own name is used when the address is one.
    name: str | None = Field(None, max_length=100)


class ShareIn(Body):
    # 1 to 10 people. Each one is mailed separately: nobody sees another's address.
    recipients: list[ShareRecipientIn] = Field(min_length=1, max_length=50)
    # `en` (the original), `fr` or `es`. Anything else is 422 `language_unsupported`.
    language: str
    attach: Literal["none", "pdf", "docx"] = "none"
    # With a file attached the transcript goes inside it; with `attach: "none"` it is its own
    # plain-text file. A meeting with no transcript attaches nothing.
    include_transcript: bool = False
    # Plain text, at most 500 characters; shown in quotes, escaped, never as a link.
    message: str | None = Field(None, max_length=500)


ShareStatus = Literal["waiting_translation", "queued", "failed", "revoked"]
ShareRecipientStatus = Literal["pending", "sent", "not_sent", "failed"]


class ShareCreated(BaseModel):
    share_id: int
    # `queued`: the mails are in the outbox. `waiting_translation`: the notes are being translated
    # first and the mails follow by themselves (one job); poll GET until the status changes.
    status: Literal["queued", "waiting_translation"]


class ShareRecipientOut(BaseModel):
    email: str
    name: str | None
    # `not_sent` is every reason a mail did not go (an address that opted out included).
    status: ShareRecipientStatus
    # True when the address is an active member of the sender's team (they get a sign-in link).
    is_team_member: bool


class ShareOut(BaseModel):
    share_id: int
    status: ShareStatus
    language: Literal["en", "fr", "es"]
    attach: Literal["none", "pdf", "docx"]
    include_transcript: bool
    message: str
    created_at: UtcDatetime
    recipients: list[ShareRecipientOut]


class ShareList(BaseModel):
    shares: list[ShareOut]


class OptOutIn(Body):
    token: str


class OptOutOut(BaseModel):
    status: Literal["unsubscribed"]


# ---- projects and milestones (W4) ----


class ProjectIn(Body):
    # Empty is allowed: "New project" opens a blank one and the name is typed in (autosave).
    name: str = Field("", max_length=100)
    # One of the six swatches, `#RRGGBB`; left out, the next in turn.
    color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    keywords: list[str] = Field(default_factory=list, max_length=20)


class ProjectPatch(Body):
    """A partial change: send only what changes (the screen saves one field at a time)."""

    name: str | None = Field(None, max_length=100)
    color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    # Replaces the list; at most 20, each at most 40 characters, duplicates ignored.
    keywords: list[str] | None = Field(None, max_length=20)
    # The project's own sprint length; null follows the team's. Owners and admins only.
    sprint_length: ProjectSprintLength | None = None


class MilestoneLine(BaseModel):
    """The one milestone line a project shows."""

    id: int
    name: str
    due_date: date


class ProjectOut(BaseModel):
    id: int
    # Plain text; empty until typed ("Untitled project").
    name: str
    color: str
    keywords: list[str]
    # Open tasks in it that the caller may see.
    open_tasks: int
    # The project's own sprint length, null when it follows the team's.
    sprint_length: ProjectSprintLength | None
    # Open tasks it has in the current sprint and in the Backlog (the caller's view).
    in_current_sprint: int
    in_backlog: int
    # Recurring meetings linked to it that the caller may see ("N open tasks . M recurring
    # meetings" in the list); the Recurring meetings checklist is `GET /api/series` (`project`).
    recurring_meetings: int
    # The next milestone still ahead, else the latest that passed; null is "None yet".
    milestone: MilestoneLine | None
    created_at: UtcDatetime


class ProjectList(BaseModel):
    projects: list[ProjectOut]
    # True for an owner or admin of the team: the only people who may create, change or delete.
    can_manage: bool


class MilestoneIn(Body):
    name: str = Field(min_length=1, max_length=200)
    due_date: date = Field(strict=False)
    project_id: int | None = None


class MilestonePatch(Body):
    name: str | None = Field(None, min_length=1, max_length=200)
    due_date: date | None = Field(None, strict=False)
    project_id: int | None = None


class MilestoneConfirm(Body):
    # Left out, the project the milestone was filed under when it was proposed stays.
    project_id: int | None = None


class MilestoneOut(BaseModel):
    id: int
    name: str
    due_date: date
    project_id: int | None
    # The meeting it was proposed from, when the caller may read that meeting.
    source_meeting: MeetingRef | None
    # Plain text, at most 300 characters: the words said in the meeting (proposals only).
    quote: str | None
    # Null is a proposal: not a milestone yet, nothing can be filed under it.
    confirmed_at: UtcDatetime | None
    # Tasks filed under it that the caller may see, and how many are done (confirmed ones).
    task_count: int
    done_count: int
    can_confirm: bool
    can_edit: bool


class MilestoneList(BaseModel):
    milestones: list[MilestoneOut]


class MeetingMilestones(BaseModel):
    """What a meeting's page shows: dates proposed from it ("Set milestone: <name>, <date>?") and
    the ones already confirmed."""

    milestones: list[MilestoneOut]


# ---- sprints (W9) ----

SprintState = Literal["closed", "current", "next"]


class SprintOut(BaseModel):
    id: int
    number: int
    # "Sprint 12".
    name: str
    start_date: date
    end_date: date
    state: SprintState
    closed_at: UtcDatetime | None
    # Closed by hand before its end date.
    closed_early: bool
    # Tasks in it the caller may see, and how many of those are done ("3 of 8 done"). For the
    # current and next sprint of "all projects" they cover every series' current and next sprint.
    tasks_total: int
    tasks_done: int


class SprintList(BaseModel):
    # The series the list is for: a project that has its own sprint length, else the team's.
    project_id: int | None
    own_series: bool
    # Today in the viewer's time zone, for "4 days left" and "Starts Mon 9 Nov".
    today: date
    # The length this series runs on, as the Settings list names it.
    sprint_length: SprintLength
    sprint_custom_days: int
    sprint_align_weekdays: bool
    # Up to 20 closed sprints (newest last), then the current and the next.
    sprints: list[SprintOut]
    current_id: int
    next_id: int
    can_manage: bool


class SprintClosed(BaseModel):
    closed: SprintOut
    current: SprintOut
    # Unfinished tasks the caller may see that moved on ("3 unfinished tasks moved to Sprint 13").
    moved: int


class LinearKeyIn(Body):
    # The pasted personal API key; checked, used once, never returned.
    api_key: str = Field(max_length=200)


class LinearIn(Body):
    api_key: str = Field(max_length=200)
    team_id: str = Field(max_length=64)


class LinearTeamOut(BaseModel):
    id: str
    key: str
    name: str


class LinearTeamsOut(BaseModel):
    teams: list[LinearTeamOut]


class LinearOut(BaseModel):
    connected: bool
    status: str | None
    last_error: str | None
    last_synced_at: datetime | None
    # The Linear team the tasks go to; null when not connected.
    team_name: str | None
    can_manage: bool


# ---- per-person-per-workspace preferences ----


class WorkspacePrefsOut(BaseModel):
    """The caller's own settings in the active workspace (workspaces design, section 3).
    `bot_name` is the name set for THIS workspace, null when none is set; `bot_name_default` is the
    name that applies then (the caller's own default from Settings > Personal, else the server's).
    `warning` is the soft warning about a name that bot-detection dislikes, null for none."""

    team_id: int
    bot_name: str | None
    bot_name_default: str
    warning: str | None
    auto_join_rule: Literal["all", "organizer", "none"]
    join_unanswered: bool
    skip_one_on_ones: bool
    calendar_template_id: int | None


class WorkspacePrefsIn(Body):
    """What to change; a field that is left out stays as it is. `bot_name` null or empty clears the
    workspace's own name (the default applies again); `calendar_template_id` null means the
    workspace's default template, otherwise one of the workspace's own templates (404 `not_found`
    for any other)."""

    bot_name: str | None = Field(default=None, max_length=2000)
    auto_join_rule: Literal["all", "organizer", "none"] | None = None
    join_unanswered: bool | None = None
    skip_one_on_ones: bool | None = None
    calendar_template_id: int | None = None


# ---- meeting recipes: drafts made from meetings (app/api_recipes.py) ----

_DOC_MAX_ID = 2**31 - 1  # ids are Postgres integers (`services.MAX_ID`)
DocumentStatus = Literal["writing", "ready", "failed"]
RecipeOutputType = Literal["document", "email", "table", "board"]


class DocumentIn(BaseModel):
    """Ask for a draft. Name the recipe by `recipe_key` (a starter, such as `follow_up_email`) or
    `recipe_id` (a recipe of the caller's or of their active team): exactly one. `options` are the
    choices of the Make dialog (tone, recipient...): text, numbers or true/false, at most 10."""

    recipe_key: str | None = Field(default=None, max_length=32)
    recipe_id: int | None = Field(default=None, ge=1, le=_DOC_MAX_ID)
    meeting_ids: list[Annotated[int, Field(ge=1, le=_DOC_MAX_ID)]] = Field(
        min_length=1, max_length=12
    )
    options: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=10)
    use_brief: bool = True
    # For a recipe that reads several meetings: the choice the person made in the meeting picker
    # (`POST /api/recipes/picker/resolve`). The server resolves it again only to count the chosen
    # meetings the caller cannot read, so the draft can say so (`left_out_count`); it never widens
    # what is read: only `meeting_ids` the caller can read are used. Refused (422
    # `meetings_invalid`) for a recipe that uses one meeting.
    picker: PickerSpec | None = None


class DocumentPatch(BaseModel):
    """The edited draft: every block as it now stands, and optionally a new title. A block may
    keep the sources it has and may not gain new ones."""

    blocks: list[dict]
    title: str | None = Field(default=None, max_length=200)


class BlankOut(BaseModel):
    block_index: int
    what: str


class FlagOut(BaseModel):
    block_index: int
    # The figure as written in the draft.
    text: str
    # `figure`: not in the meeting, notes, tasks or brief. `derived`: looks worked out from figures
    # that are there (a sum, a length of time in another unit): check it.
    kind: Literal["figure", "derived"]


class DocumentChecks(BaseModel):
    blanks: list[BlankOut]
    flags: list[FlagOut]


class SharedTeam(BaseModel):
    id: int
    name: str


class DocumentBrief(BaseModel):
    id: int
    title: str
    output_type: RecipeOutputType
    recipe_key: str | None
    recipe_id: int | None
    status: DocumentStatus
    edited: bool
    # For a reader of a shared draft: only the meetings THEY may read (never the others' ids).
    meeting_ids: list[int]
    created_at: UtcDatetime
    updated_at: UtcDatetime
    # "owner" for the creator, "shared" for a teammate reading a draft shared with their team.
    access: Literal["owner", "shared"] = "owner"
    # The creator's name for a shared draft ("Former member" once their account is gone); null for
    # the creator's own drafts.
    owner_name: str | None = None
    # The teams the creator shared it with (read only by the creator; empty for a reader).
    shared_with: list[SharedTeam] = Field(default_factory=list)
    # The team the draft was made in (the creator's view; null for a reader or a draft made in the
    # person's own space with no team record). A draft is shared with this team only.
    team: SharedTeam | None = None


class DocumentOut(DocumentBrief):
    # Empty until `status` is "ready". Each block has a `type`; see `app/recipes/blocks.py`.
    blocks: list[Block]
    # Recomputed from the CURRENT blocks every time: blanks (`[need: ...]`) and figures to check.
    checks: DocumentChecks
    # True when a meeting's notes or transcript (or the brief) changed after the draft was made.
    stale: bool
    # False when none of the draft's meetings can be opened by the caller (deleted, or not theirs).
    sources_available: bool
    # How many chosen meetings the caller could not read or that were not ready: left out.
    left_out_count: int
    # Only when status is "failed": a short code and a plain sentence to show.
    failure_code: str | None
    failure_message: str | None
    # Why the checks refused the reply (a `structure` failure): a sentence about positions and
    # counts, never meeting text. For diagnosis, not for showing to the person.
    failure_detail: str | None = None
    # What the person chose at the Make dialog, so "Regenerate" can ask again for the same thing.
    options: dict[str, str | int | float | bool]
    use_brief: bool
    # False for a reader of a shared draft: edit, share, discard and regenerate are the creator's.
    can_edit: bool = True
    # For the creator of a ready draft: a plain sentence saying why Share cannot be used now (made
    # in the personal space, the creator left its team), else null. Show it and disable Share.
    share_blocked: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def left_out_message(self) -> str | None:
        """A plain sentence for `left_out_count` ("2 meetings were left out because ..."); null for
        none. It never names a meeting."""
        return left_out_sentence(self.left_out_count)


class DocumentList(BaseModel):
    documents: list[DocumentBrief]
