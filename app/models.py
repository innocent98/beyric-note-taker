from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app import birth_workspace
from app.billing.types import EVENT_KINDS as BILLING_EVENT_KINDS
from app.bot_provider import DEFAULT_PROVIDER

STATUSES = ("bot_sent", "processing", "ready", "failed")
STEPS = ("waiting", "audio", "transcribing", "speakers", "notes", "done")
MEETING_SOURCES = ("manual", "calendar", "instant_meet")
USER_STATUSES = ("active", "suspended", "deleted")
TEAM_ROLES = ("owner", "admin", "member")
TEAM_KINDS = ("team", "class")
INVITE_ROLES = ("admin", "member")
TOKEN_PURPOSES = ("verify_email", "reset_password", "waitlist_invite", "mail_optout")
SHARE_LANGUAGES = ("en", "fr", "es")
SHARE_ATTACH = ("none", "pdf", "docx")
# A share waits for its translation, then its mails are queued; `failed` means they never were.
SHARE_STATUSES = ("waiting_translation", "queued", "failed", "revoked")
SHARE_RECIPIENT_STATUSES = ("pending", "sent", "not_sent", "failed")
OAUTH_PURPOSES = ("signin", "calendar", "meet_scope")
WAITLIST_STATUSES = ("waiting", "invited", "joined", "removed")
SEVERITIES = ("info", "warning", "error")
MAIL_STATUSES = ("pending", "sent", "failed", "skipped")
SUPPRESSION_REASONS = ("bounce", "complaint", "unsubscribed")
# Where a person's hours come from (billing spec section 7). S1 writes only `pilot`.
HOUR_GRANT_KINDS = ("trial", "pilot", "plan_period", "pack", "admin_gift")
# Payments (billing spec section 7, stage S4): what a payment is for, where it stands, the two
# currencies we bill in.
PAYMENT_KINDS = ("plan", "renewal", "upgrade", "pack")
PAYMENT_STATUSES = ("pending", "succeeded", "failed", "refunded", "partly_refunded")
BILLING_CURRENCIES = ("NGN", "USD")
# Refunds (stage S9, spec 3.5): the three cases the rules allow, and where a refund stands. A
# refund is `pending` from the moment its row is written until the provider answers; `submitted`
# once the provider accepted it (the money is then on its way: card refunds take days);
# `unknown` when the provider gave no answer (it may or may not have refunded: a person looks at
# the provider's dashboard and resolves it, nothing retries); `failed` when the provider refused it
# or a person confirmed none was made (nothing moved, the hours are restored).
REFUND_REASONS = ("double_charge", "first_plan_7d", "pack_14d")
REFUND_STATUSES = ("pending", "submitted", "unknown", "failed")
REFUND_LIVE_STATUSES = ("pending", "submitted", "unknown")
# Subscriptions (billing spec 3 and 7, stage S8): `active` and `past_due` are the live ones;
# `lapsed` (grace ended unpaid), `canceled` (the person stopped it) and `ended` (anything else,
# such as a deleted account) are history.
SUBSCRIPTION_STATUSES = ("active", "past_due", "lapsed", "canceled", "ended")
LIVE_SUBSCRIPTION_STATUSES = ("active", "past_due")
AUTO_JOIN_RULES = ("all", "organizer", "none")
INSTANT_MEET_MODES = ("events", "poll", "off")
CONNECTION_PROVIDERS = ("google", "ics", "microsoft")
OAUTH_FLOW_PROVIDERS = ("google", "microsoft")
ACCOUNT_KINDS = ("personal", "work")
CONNECTION_STATUSES = ("connected", "degraded", "needs_reconnect", "disconnected")
RECONNECT_REASONS = ("expired", "revoked", "error")
MEET_SUBSCRIPTION_STATES = ("none", "active", "needs_reconnect", "error")
EVENT_PLATFORMS = ("google_meet", "zoom", "teams")
EVENT_STATUSES = ("confirmed", "tentative", "cancelled")
EVENT_RESPONSES = ("accepted", "declined", "tentative", "needsAction")
JOIN_SOURCES = ("calendar", "instant_meet")
JOIN_STATES = (
    "scheduled",
    "dispatching",
    "joined",
    "completed",
    "skipped",
    "cancelled",
    "no_capacity",
    "failed",
)
# A join in one of these states holds its meeting code: only one bot per code at a time.
LIVE_JOIN_STATES = ("dispatching", "no_capacity", "joined")
# `shadow` is a transcription made only to compare with the provider's transcript
# (`TRANSCRIPT_SHADOW_PERCENT`): a real OpenAI cost, so it counts in cost totals, but it has no
# user_id (the owner did not cause it) and is never a meeting's transcript.
AI_RUN_KINDS = (
    "extract",
    "translate",
    "notes",
    "label",
    "transcribe",
    "ask",
    "topics",
    "shadow",
    "vocabulary",
    "recipe",
)
AI_RUN_STATUSES = ("ok", "failed", "pending")
# `pending` waits for the worker (or for a retry), `running` is being worked on, `done` is finished,
# `failed` gave up after the retries, `skipped` means only the decisions were read from the notes
# and the model was not asked (an old meeting, per the backfill rules). Null = notes not written.
EXTRACTION_STATUSES = ("pending", "running", "done", "failed", "skipped")
# English is the original, so only these two are translated into (spec section 11, D8).
NOTE_LANGUAGES = ("en", "fr", "es")
TRANSLATION_STATUSES = ("translating", "ready", "failed")
# Meeting recipes (docs/superpowers/specs/2026-11-24-meeting-recipes-design.md): a draft is
# `writing` while it waits for or is with the worker, then `ready` or `failed`.
DOCUMENT_STATUSES = ("writing", "ready", "failed")
RECIPE_OUTPUT_TYPES = ("document", "email", "table", "board")
RECIPE_SCOPES = ("one", "many")
TASK_STATUSES = ("todo", "doing", "done")
TASK_SOURCES = ("ai", "manual")
TASK_CONFIDENCES = ("high", "medium", "low")
# `replaced` and `rejected` are only ever set by a person (the Decisions record).
DECISION_STATUSES = ("approved", "proposed", "replaced", "rejected")
# When the reminder mails go before a recurring meeting (the Settings choice): one hour before,
# 30 minutes before, or both (the designer draws two mails).
REMINDER_TIMINGS = ("1h", "30m", "both")
REMINDER_KINDS = ("1h", "30m")

# The sprint lengths of the Settings list (W9). A project may override the team's with any of
# them except `custom`: the designer's per-project select has no Custom entry.
SPRINT_LENGTHS = ("week5", "week7", "week14", "month1", "month3", "month6", "custom")
PROJECT_SPRINT_LENGTHS = SPRINT_LENGTHS[:-1]


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} in ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    pass


# The accents and other combining marks folded away before words are matched, as
# `app.extraction.normalise` folds the words a person types (it does NFKD and drops the combining
# marks): the Latin, Greek and Cyrillic diacritics and their supplements, which is what French,
# Spanish, Portuguese and Yoruba names ("équipe", "Ọlá") carry. A mark outside these blocks (Hebrew
# points, Arabic vowel signs, Indic signs) is not folded in the stored text, though `normalise` does
# drop it from a typed word: such a word will not match.
SEARCH_FOLD_MARKS = r"[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]"

# The text of a meeting that search reads, as one `tsvector`: its notes plus its transcript (the
# speaker-labelled one when there is one), accents folded the way `normalise` folds a typed word.
# ONE function for every reader (Ask Beyric's `candidates`, the Meetings list's search box:
# `app/meeting_search.py`), and the GIN index on `meetings` is built on a call to it, so Postgres
# can use that index only when a query calls exactly
# `meeting_search_text(notes, speaker_transcript, transcript)`. It must be IMMUTABLE for an index
# to use it (`concat_ws` is not; `normalize(text, NFKD)`, `regexp_replace` and `to_tsvector` with a
# named configuration are; the `unaccent` extension is not). Keep it a single SQL statement so
# Postgres inlines it. Migration 0057 holds its own frozen copy of this text.
MEETING_SEARCH_TEXT_SQL = r"""
CREATE OR REPLACE FUNCTION meeting_search_text(
    notes text, speaker_transcript text, transcript text
) RETURNS tsvector LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT to_tsvector(
        'simple',
        regexp_replace(
            normalize(
                coalesce(notes, '') || ' ' ||
                    coalesce(nullif(speaker_transcript, ''), transcript, ''),
                NFKD
            ),
            '[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]',
            '',
            'g'
        )
    )
$$
"""
# The tests build the schema with `create_all`, not the migrations: the function has to exist
# before the index that calls it is made.
sa.event.listen(Base.metadata, "before_create", sa.DDL(MEETING_SEARCH_TEXT_SQL))


class User(Base):
    """An account. Emails are stored lower-cased (the check keeps it so), which makes the plain
    unique constraint a unique-on-lower(email) one."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("status", USER_STATUSES), name="ck_users_status"),
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        # The sign-up flood defence counts unconfirmed rows by where they were made from.
        Index(
            "ix_users_signup_origin_unconfirmed",
            "signup_origin",
            postgresql_where=sa.text("email_verified_at is null"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str | None] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(Text)  # null for a Google-only account
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    # Null = use `app_state.default_hours_cap_seconds`; an admin's override otherwise.
    hours_cap_seconds: Mapped[int | None] = mapped_column(Integer)
    # Bumped by logout and password change: revokes this user's sessions only.
    session_epoch: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terms_version: Mapped[str | None] = mapped_column(String(32))
    # When the person confirmed they will tell the people in their meetings that Beyric records
    # them, and which wording (`signup.RECORDING_ACK_VERSION`). Set at sign-up, or later by the
    # one-time card on the Meetings page for accounts older than the box; null until then. It
    # never gates a meeting, the bot or auto-join.
    recording_ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recording_ack_version: Mapped[str | None] = mapped_column(String(32))
    # The name this person chose for the note taker (Settings); null = the server default. Cleaned
    # and checked by `app/bot_names.py` before it is stored.
    bot_name: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the admin deleted the account (status `deleted`); the purge gives up a day after it.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the account was erased but its row had to stay because a team owns a meeting this
    # person recorded (`app/deletion.py`): name, email and credentials are gone, the row is hollow.
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A keyed hash of the client address an unconfirmed account was made from
    # (`ratelimit.origin_key`), so the sign-up flood defence can tell one address's rows from
    # another's. Set at creation and never changed by a later submission; null for older rows.
    signup_origin: Mapped[str | None] = mapped_column(String(32))


class AuthToken(Base):
    """A single-use token for email verification, password reset or a waitlist invite. Only the
    hash is stored."""

    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint(_in("purpose", TOKEN_PURPOSES), name="ck_auth_tokens_purpose"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )  # null for a waitlist invite
    email: Mapped[str] = mapped_column(String(254))
    purpose: Mapped[str] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A verification link confirms the password of the sign-up that made it (never a later
    # one's): the hash is kept here until the link is used and the person types it again.
    pending_password_hash: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OAuthFlow(Base):
    """State of one OAuth round trip (Google or Microsoft); short-lived and swept."""

    __tablename__ = "oauth_flows"
    __table_args__ = (
        CheckConstraint(_in("purpose", OAUTH_PURPOSES), name="ck_oauth_flows_purpose"),
        CheckConstraint(_in("provider", OAUTH_FLOW_PROVIDERS), name="ck_oauth_flows_provider"),
    )

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(16))
    # Which provider's consent screen this round trip went to: a state can only finish at that
    # provider's callback.
    provider: Mapped[str] = mapped_column(String(16), default="google", server_default="google")
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    code_verifier: Mapped[str] = mapped_column(String(128))
    nonce: Mapped[str] = mapped_column(String(64))
    return_to: Mapped[str | None] = mapped_column(String(500))
    # The workspace a calendar connect was started from, so the callback files the connection there
    # and returns to it (workspaces design, section 4). Null for a sign-in flow and for a calendar
    # flow begun before the column existed: the callback then uses the person's default workspace.
    team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entries"
    __table_args__ = (
        CheckConstraint(_in("status", WAITLIST_STATUSES), name="ck_waitlist_entries_status"),
        CheckConstraint("email = lower(email)", name="ck_waitlist_entries_email_lower"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="waiting", server_default="waiting")
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invite_token_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_tokens.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(_in("severity", SEVERITIES), name="ck_notifications_severity"),
        UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_user_dedupe"),
        Index("ix_notifications_team_user", "team_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(64))
    severity: Mapped[str] = mapped_column(String(16), default="info", server_default="info")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="", server_default="")
    meeting_id: Mapped[int | None] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    # The workspace this notification belongs to (workspaces design, section 3): the bell shows the
    # active workspace's. Its meeting's workspace when it has one, else the person's personal one.
    team_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("teams.id", ondelete="CASCADE"),
        default=birth_workspace.notification_default,
    )
    dedupe_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MailOutbox(Base):
    __tablename__ = "mail_outbox"
    __table_args__ = (
        CheckConstraint(_in("status", MAIL_STATUSES), name="ck_mail_outbox_status"),
        # One notes-ready mail per meeting, however many workers or retries (the payload of a
        # notes row keeps its ids when the row is done).
        Index(
            "uq_mail_outbox_notes_ready_meeting",
            sa.text("(payload->>'meeting_id')"),
            unique=True,
            postgresql_where=sa.text("template = 'notes_ready'"),
        ),
        # One "New tasks assigned" mail per assignee per meeting (spec 6.1), however many passes.
        Index(
            "uq_mail_outbox_notes_shared",
            sa.text("(payload->>'share_id')"),
            sa.text("(payload->>'recipient_id')"),
            unique=True,
            postgresql_where=sa.text("template = 'notes_shared'"),
        ),
        Index(
            "uq_mail_outbox_tasks_assigned",
            sa.text("(payload->>'meeting_id')"),
            sa.text("(payload->>'user_id')"),
            unique=True,
            postgresql_where=sa.text("template = 'tasks_assigned'"),
        ),
        # W8: one agenda mail per person per send, one reminder mail per reminder row.
        Index(
            "uq_mail_outbox_series_agenda",
            sa.text("(payload->>'send_id')"),
            sa.text("(payload->>'user_id')"),
            unique=True,
            postgresql_where=sa.text("template = 'series_agenda'"),
        ),
        Index(
            "uq_mail_outbox_series_reminder",
            sa.text("(payload->>'reminder_id')"),
            unique=True,
            postgresql_where=sa.text("template = 'series_reminder'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    to_email: Mapped[str] = mapped_column(String(254))
    template: Mapped[str] = mapped_column(String(64))
    # A link template holds its link here while pending; a notes template holds ids only (the
    # notes are read at send time). Replaced by {} once the row is done.
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MailSuppression(Base):
    """An address no mail goes to (a bounce, a complaint, an unsubscribe), kept as the sha256 of
    the lower-cased address only (`usage.email_hash`). Not removed when an account is deleted:
    forgetting a complaint would let the next sign-up mail the address again."""

    __tablename__ = "mail_suppressions"
    __table_args__ = (
        CheckConstraint(_in("reason", SUPPRESSION_REASONS), name="ck_mail_suppressions_reason"),
    )

    email_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    reason: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Template(Base):
    """A workspace's notes template. `owner_user_id` is who made it, `team_id` the workspace it
    belongs to: the workspace's owners and admins edit it, every member reads and uses it. Deleting
    one only marks it (`deleted_at`): meetings keep the id of the template their notes were written
    with, so the row must stay. A marked row is never listed, chosen or counted; its name may be
    used again (the unique index is over a workspace's live rows)."""

    __tablename__ = "templates"
    __table_args__ = (
        Index(
            "uq_templates_team_name",
            "team_id",
            "name",
            unique=True,
            postgresql_where=sa.text("deleted_at is null"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    # The workspace the template belongs to (workspaces design, section 3). `owner_user_id` is who
    # made it. A row made with no workspace named is in its author's personal workspace.
    team_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("teams.id", ondelete="CASCADE"),
        index=True,
        default=birth_workspace.owner_personal_default,
    )
    name: Mapped[str] = mapped_column(String(100))
    instructions: Mapped[str] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VocabularyTerm(Base):
    __tablename__ = "vocabulary_terms"
    __table_args__ = (UniqueConstraint("team_id", "term", name="uq_vocabulary_team_term"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    # The workspace the term belongs to: its owners and admins edit the list, members read it, and
    # every meeting filed in the workspace uses it. See `Template.team_id`.
    team_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("teams.id", ondelete="CASCADE"),
        index=True,
        default=birth_workspace.owner_personal_default,
    )
    term: Mapped[str] = mapped_column(String(200))


class Team(Base):
    """A small group of accounts that may share meetings (spec 8.1). Every account has one from
    sign-up (a team of one), so every query is team-aware from day one. Sprint and reminder
    settings arrive with the phases that use them (W3, W8, W9), as additive columns.

    `is_personal` marks a person's own permanent space (multi-team design, 2026-11-13): at most one
    per owner (the partial unique index), never left, never joined, nobody invited into it."""

    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint(_in("reminder_timing", REMINDER_TIMINGS), name="ck_teams_reminder_timing"),
        CheckConstraint(_in("sprint_length", SPRINT_LENGTHS), name="ck_teams_sprint_length"),
        CheckConstraint("sprint_custom_days between 1 and 365", name="ck_teams_sprint_custom_days"),
        CheckConstraint(_in("kind", TEAM_KINDS), name="ck_teams_kind"),
        Index(
            "uq_teams_one_personal_per_owner",
            "owner_user_id",
            unique=True,
            postgresql_where=sa.text("is_personal"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="My team", server_default="My team")
    owner_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), index=True)
    is_personal: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    # `class` changes wording only (Class, Students, Lecturer; workspaces design, section 6).
    kind: Mapped[str] = mapped_column(String(8), default="team", server_default="team")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    # The workspace switch "Share new meetings with the team" (decision D4): on, a meeting recorded
    # in this workspace is born shared with it (`teams.birth_share_team_id`, whoever recorded it),
    # and an owner's or admin's meeting still without notes is shared when its notes first land
    # (`teams.apply_share_default`). New teams start on; migration 0067 switched every team
    # workspace on. A personal workspace never shares, whatever this says. Never copied anywhere.
    share_new_meetings: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    # W8: "Remind attendees before recurring meetings" (Settings, owners and admins). Off until a
    # manager switches it on: the mail uses calendar data for a purpose the privacy policy names
    # only once Google verification is done (spec 7, "Google data constraint").
    reminders_on: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    reminder_timing: Mapped[str] = mapped_column(String(8), default="both", server_default="both")

    # W9 (spec 6.4): how long a sprint is for the whole team, the number of days when it is
    # `custom` (1 to 365), and whether 1-week-5-day sprints run Monday to Friday.
    sprint_length: Mapped[str] = mapped_column(String(8), default="week5", server_default="week5")
    sprint_custom_days: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    sprint_align_weekdays: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=sa.true()
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeamInvite(Base):
    """An invitation to join a team (spec 4, 8.1). Only the hash of the link's token is stored.
    Live = neither accepted nor revoked, and not past `expires_at`. A live row for an address with
    no account holds one of the pilot's places (`signup.slots_taken`). `claimed_user_id` is the
    account made from the link whose email is not confirmed yet: it joins when it is."""

    __tablename__ = "team_invites"
    __table_args__ = (
        CheckConstraint(_in("role", INVITE_ROLES), name="ck_team_invites_role"),
        CheckConstraint("email = lower(email)", name="ck_team_invites_email_lower"),
        Index("ix_team_invites_email", "email"),
        Index(
            "uq_team_invites_live",
            "team_id",
            "email",
            unique=True,
            postgresql_where=sa.text("accepted_at is null and revoked_at is null"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(254))
    # What the inviter calls them: seeds their aliases when they join (spec 2, row 4).
    name: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(8), default="member", server_default="member")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    claimed_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeamMember(Base):
    """A user's membership of one team. A person may have several (multi-team design): one row per
    team, a role in each, unique on (team, user)."""

    __tablename__ = "team_members"
    __table_args__ = (
        CheckConstraint(_in("role", TEAM_ROLES), name="ck_team_members_role"),
        UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
        Index("ix_team_members_team_id", "team_id"),
        Index("ix_team_members_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(8), default="member", server_default="member")
    # How the person is named aloud in meetings, for matching task owners (W2/W3).
    aliases: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=sa.text("'{}'::text[]")
    )
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSettings(Base):
    """One row per user, created at sign-up with these defaults."""

    __tablename__ = "user_settings"
    __table_args__ = (
        Index(
            "ix_user_settings_auto_share_team_id",
            "auto_share_team_id",
            postgresql_where=sa.text("auto_share_team_id is not null"),
        ),
        CheckConstraint(_in("auto_join_rule", AUTO_JOIN_RULES), name="ck_user_settings_rule"),
        CheckConstraint(
            "instant_meet_mode_override is null or "
            + _in("instant_meet_mode_override", INSTANT_MEET_MODES),
            name="ck_user_settings_instant_mode",
        ),
        CheckConstraint(
            _in("default_language", NOTE_LANGUAGES), name="ck_user_settings_default_language"
        ),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    auto_join_rule: Mapped[str] = mapped_column(String(16), default="all", server_default="all")
    # Under the rule `all`: also join an invite this person has not answered, from outside their
    # organisation. Off by default: every user's bot shares one Google account, so a stranger's
    # invite must not send it anywhere until the person says so.
    join_unanswered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    # Under any rule: do not join an event with exactly two people invited (the person and one
    # other). Off by default, so nothing changes for anyone until they tick it.
    skip_one_on_ones: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    calendar_template_id: Mapped[int | None] = mapped_column(
        ForeignKey("templates.id", ondelete="SET NULL")
    )
    join_instant_meets: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    instant_meet_mode_override: Mapped[str | None] = mapped_column(String(16))
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    # The language notes and transcripts open in when a translation exists; `en` is the original.
    default_language: Mapped[str] = mapped_column(String(2), default="en", server_default="en")
    # The person's own IANA time zone ("Africa/Lagos"); null = UTC, as every time was before.
    time_zone: Mapped[str | None] = mapped_column(String(64))
    # Settings > Tasks (spec 12): whether action items of this person's meetings become tasks, and
    # whether the people they are assigned to are emailed about them.
    auto_create_tasks: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    email_assignees: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    # "Ask before adding unclear tasks": an action item the model rates medium or low waits under
    # Suggested tasks instead of becoming a task. Off: every action item becomes a task.
    ask_before_unclear: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=sa.true()
    )
    # W8: whether this person is emailed the agenda a teammate sends and the reminders before a
    # recurring meeting they attend (Settings > Email).
    notify_reminders: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    # The one team this person's new meetings are shared to when their notes are first written
    # (multi-team design 6.3); null = none chosen, and the team default (`teams.
    # share_new_meetings`, owners and admins) applies as before.
    auto_share_team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="SET NULL")
    )


class WorkspacePrefs(Base):
    """What a person sets once per workspace instead of once overall (workspaces design, section
    3): the note taker's name, the auto-join rule and its two modifiers, and the template their
    calendar's meetings use. One row per (workspace, person); a person with no row there falls back
    to their own defaults (`user_settings`, `users.bot_name`). The cutover made a row in each
    person's personal workspace and in the workspace their calendar moved to."""

    __tablename__ = "workspace_prefs"
    __table_args__ = (
        CheckConstraint(_in("auto_join_rule", AUTO_JOIN_RULES), name="ck_workspace_prefs_rule"),
        Index("ix_workspace_prefs_user_id", "user_id"),
    )

    team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    bot_name: Mapped[str | None] = mapped_column(String(50))
    auto_join_rule: Mapped[str] = mapped_column(String(16), default="all", server_default="all")
    join_unanswered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    skip_one_on_ones: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    calendar_template_id: Mapped[int | None] = mapped_column(
        ForeignKey("templates.id", ondelete="SET NULL")
    )


class CalendarConnection(Base):
    """A user's connected calendar source: their Google connection (the calendar and Meet features
    are each derived from `granted_scopes`, so Meet detection works without the Calendar scope) or,
    from provider `ics`, a pasted calendar link. Access tokens are never stored; the refresh token
    is AES-GCM ciphertext (`app/vault.py`). One row per user, workspace and provider."""

    __tablename__ = "calendar_connections"
    __table_args__ = (
        CheckConstraint(
            _in("provider", CONNECTION_PROVIDERS), name="ck_calendar_connections_provider"
        ),
        CheckConstraint(_in("status", CONNECTION_STATUSES), name="ck_calendar_connections_status"),
        CheckConstraint(
            "account_kind is null or " + _in("account_kind", ACCOUNT_KINDS),
            name="ck_calendar_connections_account_kind",
        ),
        CheckConstraint(
            "needs_reconnect_reason is null or " + _in("needs_reconnect_reason", RECONNECT_REASONS),
            name="ck_calendar_connections_reason",
        ),
        CheckConstraint(
            _in("meet_subscription_state", MEET_SUBSCRIPTION_STATES),
            name="ck_calendar_connections_meet_state",
        ),
        UniqueConstraint(
            "user_id", "team_id", "provider", name="uq_calendar_connections_user_team_provider"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    # The workspace this connection belongs to (workspaces design, section 4): meetings it joins
    # are born there, and the join rules live on it. A person holds at most one connection per
    # provider in a workspace, and may hold the same provider (even the same account) in several.
    # The connect routes name the workspace; a path that does not gets the person's default one.
    team_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("teams.id", ondelete="CASCADE"),
        index=True,
        default=birth_workspace.connection_default,
    )
    provider: Mapped[str] = mapped_column(String(16), default="google", server_default="google")
    # The connected account, whichever provider: a label (the address shown on Settings), the
    # provider's stable subject id (Google `sub`; Microsoft `oid`), and the organisation domain
    # (Google's `hd` claim: present for Workspace accounts, absent for personal Gmail).
    account_email: Mapped[str | None] = mapped_column(String(254))
    account_subject: Mapped[str | None] = mapped_column(String(64))
    account_domain: Mapped[str | None] = mapped_column(String(253))
    # Microsoft only (null for Google and ICS): the directory (tenant) id, personal or work, and the
    # organisation's verified domains (space separated), used for the same-organisation test.
    tenant_id: Mapped[str | None] = mapped_column(String(36))
    account_kind: Mapped[str | None] = mapped_column(String(8))
    tenant_domains: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="connected", server_default="connected")
    needs_reconnect_reason: Mapped[str | None] = mapped_column(String(16))
    granted_scopes: Mapped[str | None] = mapped_column(Text)
    refresh_token_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # nonce || ciphertext
    key_version: Mapped[int | None] = mapped_column(Integer)
    connected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Null asks the sync loop for a first sync.
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the whole window was last listed (not just the changes since the sync token); a full
    # listing is due every 6 hours. Null = never: the next sync is a full one.
    last_full_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the current run of failed syncs began (null while the last sync worked). The calendar
    # is `degraded` once this is 30 minutes old (app/calendar_states.py).
    error_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_token: Mapped[str | None] = mapped_column(Text)
    # connected_at + 7 days, set only while the OAuth app is in Testing.
    expected_expiry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    meet_subscription_name: Mapped[str | None] = mapped_column(Text)
    meet_subscription_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Apart from `status`: Meet detection can fail while the calendar is fine.
    meet_subscription_state: Mapped[str] = mapped_column(
        String(16), default="none", server_default="none"
    )


class CalendarEvent(Base):
    """One calendar event as the sync last saw it. Holds the attendee count, never the addresses,
    and no description or location. `meeting_url` can carry a Zoom passcode: never log it. Rows are
    deleted two days after the event ends and on disconnect."""

    __tablename__ = "calendar_events"
    __table_args__ = (
        CheckConstraint(
            "platform is null or " + _in("platform", EVENT_PLATFORMS),
            name="ck_calendar_events_platform",
        ),
        CheckConstraint(_in("status", EVENT_STATUSES), name="ck_calendar_events_status"),
        CheckConstraint(
            "self_response is null or " + _in("self_response", EVENT_RESPONSES),
            name="ck_calendar_events_response",
        ),
        UniqueConstraint("connection_id", "source_event_id", name="uq_calendar_events_source"),
        Index("ix_calendar_events_user_starts", "user_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    connection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("calendar_connections.id", ondelete="CASCADE")
    )
    # The source's own id (Google's event id, an ICS UID plus RECURRENCE-ID).
    source_event_id: Mapped[str] = mapped_column(String(1024))
    recurring_event_id: Mapped[str | None] = mapped_column(String(1024))
    title: Mapped[str] = mapped_column(Text, default="", server_default="")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    platform: Mapped[str | None] = mapped_column(String(16))
    meeting_url: Mapped[str | None] = mapped_column(Text)
    native_id: Mapped[str | None] = mapped_column(String(200))
    organizer_self: Mapped[bool | None] = mapped_column(Boolean)
    # The organiser is in the user's own Workspace domain (the address itself is never kept).
    organizer_same_org: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    attendee_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    self_response: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="confirmed", server_default="confirmed")
    # Kept so a rule change can re-run `will_join` from the stored row alone.
    all_day: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    event_type: Mapped[str] = mapped_column(String(32), default="default", server_default="default")
    # The user's switch for this meeting: null follows the rule, true joins, false does not.
    override: Mapped[bool | None] = mapped_column(Boolean)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ScheduledJoin(Base):
    """A bot that will be, is being, or was sent to a meeting by the scheduler. One row per
    calendar event per user, revived and reused rather than duplicated. A row exists only for
    events that will be joined. `meeting_id` is the only link to the meeting; from `joined` on the
    meeting is the truth."""

    __tablename__ = "scheduled_joins"
    __table_args__ = (
        CheckConstraint(_in("source", JOIN_SOURCES), name="ck_scheduled_joins_source"),
        CheckConstraint(_in("platform", EVENT_PLATFORMS), name="ck_scheduled_joins_platform"),
        CheckConstraint(_in("state", JOIN_STATES), name="ck_scheduled_joins_state"),
        UniqueConstraint("user_id", "calendar_event_id", name="uq_scheduled_joins_user_event"),
        Index("ix_scheduled_joins_state_run_at", "state", "run_at"),
        # One live join per user per meeting code. Per user on purpose: a global index would let one
        # account block another's join by registering the same link first. Two users in one
        # meeting each get a join until C12's dispatcher decides how sharing works.
        Index(
            "uq_scheduled_joins_live_code",
            "user_id",
            "platform",
            "native_id",
            unique=True,
            postgresql_where=sa.text(_in("state", LIVE_JOIN_STATES)),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    # The workspace the join records into (workspaces design, 12.4): its connection's.
    team_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("teams.id", ondelete="CASCADE"),
        index=True,
        default=birth_workspace.join_default,
    )
    source: Mapped[str] = mapped_column(String(16), default="calendar", server_default="calendar")
    # Null for an instant-Meet join. The event row goes two days after the meeting; the join stays.
    calendar_event_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("calendar_events.id", ondelete="SET NULL")
    )
    platform: Mapped[str] = mapped_column(String(16))
    native_id: Mapped[str] = mapped_column(String(200))
    meeting_url: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16), default="scheduled", server_default="scheduled")
    # Why a join was skipped or cancelled; free text on purpose, the runner owns the vocabulary.
    skip_reason: Mapped[str | None] = mapped_column(String(32))
    template_id: Mapped[int | None] = mapped_column(ForeignKey("templates.id", ondelete="SET NULL"))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    meeting_id: Mapped[int | None] = mapped_column(ForeignKey("meetings.id", ondelete="SET NULL"))
    last_error: Mapped[str | None] = mapped_column(Text)
    # When the single-event re-check ran, so it runs once per join.
    rechecked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (
        CheckConstraint(_in("status", STATUSES), name="ck_meetings_status"),
        CheckConstraint(_in("step", STEPS), name="ck_meetings_step"),
        CheckConstraint(_in("source", MEETING_SOURCES), name="ck_meetings_source"),
        CheckConstraint(
            "extraction_status is null or " + _in("extraction_status", EXTRACTION_STATUSES),
            name="ck_meetings_extraction_status",
        ),
        # A meeting is private, shared with a team, or owned by a team: never owned by one team
        # and shared with another (the read rule would then widen to both).
        CheckConstraint(
            "owner_team_id is null or shared_team_id is null", name="ck_meetings_team_xor"
        ),
        Index("ix_meetings_owner_user_id", "owner_user_id", "id"),
        Index("ix_meetings_workspace_team_id", "workspace_team_id", "id"),
        Index(
            "ix_meetings_search_text",
            sa.text("meeting_search_text(notes, speaker_transcript, transcript)"),
            postgresql_using="gin",
        ),
        Index(
            "ix_meetings_series_id",
            "series_id",
            postgresql_where=sa.text("series_id is not null"),
        ),
        Index(
            "ix_meetings_shared_team_id",
            "shared_team_id",
            postgresql_where=sa.text("shared_team_id is not null"),
        ),
        Index(
            "ix_meetings_owner_team_id",
            "owner_team_id",
            postgresql_where=sa.text("owner_team_id is not null"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    # The workspace this meeting belongs to, from birth (workspaces design, section 3): the
    # container every list, search and Ask answer narrows by. It is NOT who may read it: that stays
    # `shared_team_id` / `owner_team_id` and `app/visibility.py`. Only `visibility.in_workspace` and
    # the writers named in `app/meeting_teams.py` and `app/teams.py` use it. No ON DELETE action: a
    # team is never deleted while it holds a meeting; its meetings are re-homed first.
    workspace_team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id"), default=birth_workspace.meeting_default
    )
    url: Mapped[str] = mapped_column(Text)
    platform: Mapped[str] = mapped_column(String(32))
    native_id: Mapped[str] = mapped_column(String(200))
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"))
    # The provider's id for the bot (a Skribby bot's UUID, as text) and which provider ran it. The
    # database column keeps the name it was made with (`vexa_meeting_id`, migration 0001): renaming
    # it would need a migration and a deploy ordering for no gain. Old rows say `bot_provider =
    # 'vexa'` (a retired provider, `app.bot_provider.RETIRED_PROVIDERS`); the migration's server
    # default stays `'vexa'` so the schema is unchanged, and the ORM always sets the value.
    provider_bot_id: Mapped[str | None] = mapped_column("vexa_meeting_id", String(100))
    bot_provider: Mapped[str] = mapped_column(
        String(32), default=DEFAULT_PROVIDER, server_default="vexa"
    )
    # When the provider's copy (recording, transcript, bot record) was deleted at the provider;
    # null until then, and always null for a retired provider's meetings.
    provider_copy_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Failed tries to delete it and when the next may be made (backoff); after
    # `pipeline.COPY_MAX_ATTEMPTS` the retry job leaves the row to the retention pass.
    provider_copy_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    provider_copy_next_try_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The hosted provider's region the bot was sent to (`eu`, `jp`); null for a retired provider's.
    # Skribby's two regions are separate accounts: a bot sent to one is not found in the other.
    bot_region: Mapped[str | None] = mapped_column(String(8))
    # The note taker name sent with this meeting's bot when it was created (`app/bot_names.py`);
    # null = the server default (meetings made before migration 0047, providers that take no name).
    bot_name: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(16), default="bot_sent", server_default="bot_sent")
    step: Mapped[str] = mapped_column(String(16), default="waiting", server_default="waiting")
    failure_reason: Mapped[str | None] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text)
    # What `transcript` was made from: `own` (our OpenAI transcription of the audio) or `skribby`
    # (the bot provider's transcript, `TRANSCRIPT_SOURCE=skribby`). Null before the transcript is
    # saved and for meetings made before this column existed (they were all `own`).
    transcript_source: Mapped[str | None] = mapped_column(String(16))
    speaker_transcript: Mapped[str | None] = mapped_column(Text)
    # A person's edits to the transcript (`app/transcript_edit.py`). The edit changes the displayed
    # column (`speaker_transcript`, else `transcript`; every reader falls back the same way).
    # `transcript_original` holds that column's text from before the FIRST edit, once; it is null
    # for a transcript nobody edited, and "Restore original" puts it back and nulls all three
    # edit columns. Machinery that rewrites a transcript
    # (`scripts/rebuild_meeting_from_evidence.py`) skips a meeting where this is set.
    transcript_original: Mapped[str | None] = mapped_column(Text)
    transcript_edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transcript_edited_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    # The version (`transcript_text.version_of`) of the exact text the current `notes` were written
    # from, set by the owner's rewrite from the text it sent to the model. Null = the notes were
    # written by the pipeline or the rebuild script from the transcript as it was before any edit
    # (`transcript_edit.notes_outdated` compares it with the shown text).
    notes_source_version: Mapped[str | None] = mapped_column(String(16))
    notes: Mapped[str | None] = mapped_column(Text)
    started_polling_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    audio_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The provider's id for the recording, kept when first seen so cleanup can delete the provider's
    # copy (database column `vexa_recording_id`, see `provider_bot_id`).
    provider_recording_id: Mapped[int | None] = mapped_column("vexa_recording_id", BigInteger)
    # True when some part of the transcript could not be given speaker names.
    speakers_incomplete: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    completion_reason: Mapped[str | None] = mapped_column(String(64))
    # How many bots have been sent for this meeting; Zoom sometimes turns one away.
    join_attempts: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # When a poll first saw the provider report the meeting as over.
    terminal_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When a poll last saw the bot in the live state kept in `completion_reason`; null when there
    # is none. A state older than a couple of poll intervals is not shown as current.
    bot_state_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    # The calendar event's title, or the name the owner typed for a pasted link; null if none.
    title: Mapped[str | None] = mapped_column(Text)
    # Length of the recording the pipeline prepared, in seconds; the unit of the hours cap.
    recorded_seconds: Mapped[int | None] = mapped_column(Integer)
    # Where the extraction of decisions, open questions and review items from the notes stands
    # (app/workspace.py). It never fails the meeting: the notes are the deliverable.
    extraction_status: Mapped[str | None] = mapped_column(String(16))
    extraction_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    extraction_attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The prompt version of the last finished extraction (app/ai_versions.py).
    extraction_version: Mapped[str | None] = mapped_column(String(32))
    # True for a meeting read by the backfill or by an on-demand "extract tasks": its tasks are not
    # marked New and nobody is mailed about them. Cleared when the notes are rewritten.
    extraction_quiet: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    # The one thing that makes a meeting visible to anyone but its owner (spec 4, 8.2): the team
    # it is shared with. Null = private, which is the default and what every row starts as. Only
    # `app/visibility.py` turns this into who may read; nothing else may compare it.
    shared_team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="SET NULL")
    )
    # The recorder pressed "keep private" on a meeting born shared in a team workspace (decision D4,
    # `meeting_teams.unshare`): nothing may share it again by default (`teams.apply_share_default`),
    # only the recorder's own "share" (which clears this). Never read for who may see a meeting.
    kept_private: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    # True while `shared_team_id` was set by the recorder's own "Share my new meetings with" choice
    # (`teams.apply_share_default`, the one place that sets it) and by nothing else: it is what lets
    # the meeting page say "Shared with <team> by your auto-share rule". Any other write of
    # `shared_team_id` (a manual share, unshare, move) resets it (`_forget_auto_rule` below). Only a
    # label: never read for who may see a meeting.
    shared_by_auto_rule: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    # Stage 2 of the multi-team design: the team that OWNS the meeting (moved to it), as opposed to
    # one it is merely shared with (`ck_meetings_team_xor`: never both). Null unless moved
    # (`app/meeting_teams.py`). The read and write rules are in `app/visibility.py`.
    owner_team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="SET NULL")
    )
    # The recurring meeting this one belongs to (W8, `app/series.py`). Null = not in one. Only
    # `app/series.py` sets it, and a reader must also check the series belongs to their team.
    series_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("series.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UsageEntry(Base):
    """Recorded seconds counted against a user's hours. Kept apart from `meetings` so deleting a
    meeting does not give hours back, and keyed by `email_hash` too so deleting an account and
    signing up again does not reset them."""

    __tablename__ = "usage_entries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    email_hash: Mapped[str] = mapped_column(
        String(64), index=True
    )  # sha256 of the lower-cased email
    meeting_id: Mapped[int | None] = mapped_column(
        ForeignKey("meetings.id", ondelete="SET NULL"), unique=True
    )
    seconds: Mapped[int] = mapped_column(Integer)
    counted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HourGrant(Base):
    """Hours a person holds, one row per source (billing spec section 7, stage S1).

    `seconds` is the whole grant; what is left is `seconds` minus its `usage_allocations`, always a
    sum and never a number someone edited. Keyed by `user_id` and by `email_hash` (the same
    fingerprint as `usage_entries`), so deleting an account and signing up again does not make new
    hours. `starts_at` / `expires_at` bound when it can be spent (null expiry = never). A pilot
    grant is made by migration 0049 from the person's old cap minus what they had used; its
    `starts_at` is the moment of that migration. `source_payment_id` and `subscription_id` have no
    foreign key until migration 0052 (stage S8) added them."""

    __tablename__ = "hour_grants"
    __table_args__ = (
        CheckConstraint(_in("kind", HOUR_GRANT_KINDS), name="ck_hour_grants_kind"),
        CheckConstraint("seconds >= 0", name="ck_hour_grants_seconds"),
        # A replayed payment can only ever grant once (null payments never collide).
        UniqueConstraint("kind", "source_payment_id", name="uq_hour_grants_kind_payment"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    email_hash: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    seconds: Mapped[int] = mapped_column(Integer)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_payment_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="SET NULL")
    )
    subscription_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UsageAllocation(Base):
    """The part of one counted recording (`usage_entries`) taken from one grant. A recording that
    spans two grants has two rows. S1 writes none (usage before the migration is already netted out
    of the pilot grants); stage S2 writes them as each recording is counted."""

    __tablename__ = "usage_allocations"
    __table_args__ = (
        UniqueConstraint("usage_entry_id", "grant_id", name="uq_usage_allocations_entry_grant"),
        CheckConstraint("seconds > 0", name="ck_usage_allocations_seconds"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usage_entry_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("usage_entries.id", ondelete="CASCADE"), index=True
    )
    # RESTRICT: a grant that has been spent from is not deleted out from under its audit trail.
    grant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hour_grants.id", ondelete="RESTRICT"), index=True
    )
    seconds: Mapped[int] = mapped_column(Integer)


class Payment(Base):
    """One attempt to take money, created by us BEFORE anyone is sent to a provider so every
    webhook can be matched to what we expected (billing spec sections 5.4 and 7, stage S4).

    `reference` is ours and unique (`bn-<id>-<random>`, `app/billing/payments.py`). `amount_minor`
    and `currency` are what we asked for: a payment is only marked `succeeded` when the provider,
    asked directly, reports this reference, this currency and at least this amount
    (`app/billing/settle.py`). Money records outlive the person, so `payer_user_id` is set null on
    account deletion.

    Stage S8 (migration 0052) added what a payment needs to be applied without guessing: what was
    bought (`plan_price_id` for a plan, a renewal or an upgrade; `product_id` for a pack), the
    subscription period it pays for (`cycle_end`: the subscription's `current_period_end` when the
    payment was made, so a second payment for the same period is recognised as a duplicate), the
    retry slot of a saved-card renewal (`attempt`; one slot holds one payment) and `pay_url`, the
    payer's own link for a charge that needs them."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(_in("kind", PAYMENT_KINDS), name="ck_payments_kind"),
        CheckConstraint(_in("status", PAYMENT_STATUSES), name="ck_payments_status"),
        CheckConstraint(_in("currency", BILLING_CURRENCIES), name="ck_payments_currency"),
        CheckConstraint("amount_minor > 0", name="ck_payments_amount"),
        CheckConstraint("attempt is null or attempt >= 0", name="ck_payments_attempt"),
        UniqueConstraint("provider", "provider_tx_id", name="uq_payments_provider_tx"),
        Index(
            "uq_payments_renewal_slot",
            "subscription_id",
            "cycle_end",
            "attempt",
            unique=True,
            postgresql_where=sa.text("kind = 'renewal' and attempt is not null"),
        ),
        Index(
            "ix_payments_pending",
            "created_at",
            postgresql_where=sa.text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    payer_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    subscription_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("subscriptions.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(16))
    provider_tx_id: Mapped[str | None] = mapped_column(String(128))
    reference: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(12))
    currency: Mapped[str] = mapped_column(String(3))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    card_country: Mapped[str | None] = mapped_column(String(2))
    country_mismatch: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    plan_price_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("plan_prices.id", ondelete="RESTRICT")
    )
    product_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("products.id", ondelete="RESTRICT")
    )
    cycle_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt: Mapped[int | None] = mapped_column(Integer)
    pay_url: Mapped[str | None] = mapped_column(Text)
    # When the sweeper last asked the provider about this pending payment (its back-off clock).
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Stage S9: set when a payment succeeded and nothing could use it (a second payment for a
    # period already paid, money for a cancelled subscription, a gone account): the money arrived,
    # a person refunds it. Such a payment is never invoiced, and it is what makes a refund a
    # "double charge" (`app/billing/refunds.py`).
    needs_refund_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InvoiceCounter(Base):
    """The last invoice number given in a year (stage S9). A number is taken with one atomic
    `insert ... on conflict do update ... returning`, whose row lock lasts to the end of the
    transaction that issues the invoice: two payments settled at the same moment queue on this row,
    so a number is never given twice, and a transaction that rolls back gives its number back (no
    gaps)."""

    __tablename__ = "invoice_counters"
    __table_args__ = (CheckConstraint("last_number >= 0", name="ck_invoice_counters_number"),)

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    last_number: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Invoice(Base):
    """One invoice per payment that was used (billing spec sections 6 and 7, stage S9), numbered
    `BN-<year>-<six digits>`, sequential within the year. Ours, not the provider's receipt.

    A money record: it outlives the person (`payer_user_id` is set null on account deletion) and is
    never edited, because the seller and the buyer are SNAPSHOTS taken at issue (`seller`,
    `buyer`) and `line` says what was bought. `total_minor` is what the person paid;
    `vat_minor` is the VAT that price INCLUDES at `vat_rate_bp` (default 0), `subtotal_minor` the
    rest, so `subtotal + vat = total` always (a check constraint holds it). The PDF is built when
    asked and never stored (`app/billing/invoice_pdf.py`). `test_mode` records, for the server
    only, that the invoice was made while `BILLING_LIVE` was false: it picks the number series
    (`app/billing/invoices.py`) and is never shown or returned."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(_in("currency", BILLING_CURRENCIES), name="ck_invoices_currency"),
        CheckConstraint("total_minor > 0", name="ck_invoices_total"),
        CheckConstraint("vat_minor >= 0 and subtotal_minor >= 0", name="ck_invoices_parts"),
        CheckConstraint("subtotal_minor + vat_minor = total_minor", name="ck_invoices_sum"),
        CheckConstraint("vat_rate_bp >= 0 and vat_rate_bp <= 10000", name="ck_invoices_rate"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="RESTRICT"), unique=True
    )
    payer_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    currency: Mapped[str] = mapped_column(String(3))
    subtotal_minor: Mapped[int] = mapped_column(BigInteger)
    vat_rate_bp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    vat_minor: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    total_minor: Mapped[int] = mapped_column(BigInteger)
    seller: Mapped[dict] = mapped_column(JSONB)
    buyer: Mapped[dict] = mapped_column(JSONB)
    line: Mapped[dict] = mapped_column(JSONB)
    test_mode: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Refund(Base):
    """One refund of one payment (billing spec 3.5, stage S9): always the whole payment, asked for
    by an admin for one of the three cases (`REFUND_REASONS`), checked against the facts by
    `app/billing/refunds.py`. The row is written and committed BEFORE the provider is called, with
    `reference`, our own key for it (Paystack takes it as an idempotency key; Flutterwave v3 has
    none, so it is only a note there), and a partial unique index allows one live refund per
    payment, so two admins pressing the button at once make one.

    `grant_id` and `grant_expires_before` remember the hour grant that was ended when the refund
    started (the hours the refund covers) so a refund the provider refused can give it back."""

    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint(_in("reason", REFUND_REASONS), name="ck_refunds_reason"),
        CheckConstraint(_in("status", REFUND_STATUSES), name="ck_refunds_status"),
        CheckConstraint(_in("currency", BILLING_CURRENCIES), name="ck_refunds_currency"),
        CheckConstraint("amount_minor > 0", name="ck_refunds_amount"),
        Index(
            "uq_refunds_payment_live",
            "payment_id",
            unique=True,
            postgresql_where=sa.text("status in ('pending', 'submitted', 'unknown')"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="RESTRICT"), index=True
    )
    reference: Mapped[str] = mapped_column(String(64), unique=True)
    reason: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending")
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    provider_refund_id: Mapped[str | None] = mapped_column(String(128))
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    grant_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hour_grants.id", ondelete="SET NULL")
    )
    grant_expires_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seconds_removed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Why the provider's answer is what it is, by kind only (never a provider's text).
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )


class PaymentMethod(Base):
    """A saved card: the provider's reusable token, encrypted with `app/vault.py`, never a card
    number (billing spec section 7). Stage S4 only creates the table; nothing writes it until the
    renewal stage (S8). Deleted with the account."""

    __tablename__ = "payment_methods"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(16))
    token_enc: Mapped[bytes] = mapped_column(LargeBinary)  # nonce || ciphertext
    key_version: Mapped[int] = mapped_column(Integer)
    brand: Mapped[str | None] = mapped_column(String(24))
    last4: Mapped[str | None] = mapped_column(String(4))
    expiry: Mapped[str | None] = mapped_column(String(7))
    email_at_provider: Mapped[str | None] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BillingEvent(Base):
    """The webhook inbox (billing spec section 5.4): one row per genuine webhook, written before
    anything is decided. The unique (`provider`, `dedupe_key`) makes a replay find the row it made
    the first time. `processed_at` is set once the event has been decided (applied, or refused with
    the reason in `error`); a row with it null is still waiting, and a second delivery tries it
    again. Only requests that passed the signature check are stored, so `signature_ok` is always
    true today. `payload` is the body with tokens and secrets removed (`app/billing/inbox.py`)."""

    __tablename__ = "billing_events"
    __table_args__ = (
        CheckConstraint(_in("type", BILLING_EVENT_KINDS), name="ck_billing_events_type"),
        UniqueConstraint("provider", "dedupe_key", name="uq_billing_events_dedupe"),
        # Stage S8: the sweeper's question, which stored events are still waiting to be decided.
        Index(
            "ix_billing_events_waiting",
            "received_at",
            postgresql_where=sa.text("processed_at is null"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider: Mapped[str] = mapped_column(String(16))
    dedupe_key: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSONB)
    signature_ok: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class Plan(Base):
    """What can be bought each month (billing spec section 7, stage S8): a row of data, not code.
    `monthly_seconds` is the hours of one period. `is_public` says whether a public page may list
    it (nothing does yet: the first plan is decided but its price is not printed); `active` says
    whether it can be bought now. Prices are `PlanPrice` rows."""

    __tablename__ = "plans"
    __table_args__ = (CheckConstraint("monthly_seconds > 0", name="ck_plans_seconds"),)

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    monthly_seconds: Mapped[int] = mapped_column(Integer)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    # How many team workspaces a person on this plan may own besides their personal one (workspaces
    # design, section 5). Null = unlimited. No plan (free, or a trial) is 0 in code.
    max_owned_teams: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlanPrice(Base):
    """One price of one plan in one currency, valid from `active_from` until `active_until` (null =
    until replaced). A change of price is a new row; a subscription points at the row it was sold
    at (`Subscription.price_id`) and moves to the current row only at its next renewal."""

    __tablename__ = "plan_prices"
    __table_args__ = (
        CheckConstraint(_in("currency", BILLING_CURRENCIES), name="ck_plan_prices_currency"),
        CheckConstraint("interval = 'month'", name="ck_plan_prices_interval"),
        CheckConstraint("amount_minor > 0", name="ck_plan_prices_amount"),
        CheckConstraint(
            "active_until is null or active_until > active_from", name="ck_plan_prices_window"
        ),
        UniqueConstraint("plan_code", "currency", "active_from", name="uq_plan_prices_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    plan_code: Mapped[str] = mapped_column(
        String(32), ForeignKey("plans.code", ondelete="RESTRICT"), index=True
    )
    currency: Mapped[str] = mapped_column(String(3))
    interval: Mapped[str] = mapped_column(String(8), default="month", server_default="month")
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    active_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    active_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Product(Base):
    """A pack of hours, one row per (`code`, `currency`): `seconds` of hours for `amount_minor`,
    valid `valid_months` months after the payment (billing spec 4.3)."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(_in("currency", BILLING_CURRENCIES), name="ck_products_currency"),
        CheckConstraint("seconds > 0", name="ck_products_seconds"),
        CheckConstraint("amount_minor > 0", name="ck_products_amount"),
        CheckConstraint("valid_months > 0", name="ck_products_months"),
        UniqueConstraint("code", "currency", name="uq_products_code_currency"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(80))
    currency: Mapped[str] = mapped_column(String(3))
    seconds: Mapped[int] = mapped_column(Integer)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    valid_months: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Subscription(Base):
    """A person's plan (billing spec sections 3 and 7, stage S8). `user_id` is who it is FOR (every
    gate and every grant reads it); `payer_user_id` is who pays (the same person today).

    `currency` and `provider` are the route it was SOLD on: renewals, retries and pay links use
    them, never today's country table, until a billing-country change that crossed routes takes
    effect (then the next renewal is a fresh checkout on the new route and the payment moves them).
    `price_id` is the price row it was sold at. The status machine is `app/billing/states.py`;
    `grace_ends_at`, `next_charge_at` and `retry_count` are its dunning clock (set when a renewal
    fails, cleared when one succeeds). One live (`active` or `past_due`) row per person, by a
    partial unique index."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(_in("status", SUBSCRIPTION_STATUSES), name="ck_subscriptions_status"),
        CheckConstraint(_in("currency", BILLING_CURRENCIES), name="ck_subscriptions_currency"),
        CheckConstraint(
            "current_period_end > current_period_start", name="ck_subscriptions_period"
        ),
        CheckConstraint("retry_count >= 0", name="ck_subscriptions_retry"),
        Index(
            "uq_subscriptions_one_live",
            "user_id",
            unique=True,
            postgresql_where=sa.text(_in("status", LIVE_SUBSCRIPTION_STATUSES)),
        ),
        Index(
            "ix_subscriptions_live_due",
            "current_period_end",
            postgresql_where=sa.text(_in("status", LIVE_SUBSCRIPTION_STATUSES)),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    payer_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    plan_code: Mapped[str] = mapped_column(
        String(32), ForeignKey("plans.code", ondelete="RESTRICT")
    )
    price_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("plan_prices.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3))
    provider: Mapped[str] = mapped_column(String(16))
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pending_plan_code: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("plans.code", ondelete="RESTRICT")
    )
    grace_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BillingProfile(Base):
    """Who a person is billed as, and the country that decides how they pay (billing spec sections
    5.2 and 7, stage S5). One row per person. `billing_country` is a two-letter ISO code the person
    chose; it is never guessed from an address, and it is null until they choose. Only the person
    changes their own, through `app/billing/profile.py`, which applies the change rules (immediate,
    or scheduled in `pending_billing_country` until `pending_effective_at`) and writes
    `BillingCountryChange`. The row goes with the account (the profile is personal data)."""

    __tablename__ = "billing_profiles"
    __table_args__ = (
        CheckConstraint(
            "billing_country is null or billing_country ~ '^[A-Z]{2}$'",
            name="ck_billing_profiles_country",
        ),
        CheckConstraint(
            "pending_billing_country is null or pending_billing_country ~ '^[A-Z]{2}$'",
            name="ck_billing_profiles_pending_country",
        ),
        CheckConstraint(
            "(pending_billing_country is null) = (pending_effective_at is null)",
            name="ck_billing_profiles_pending_pair",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    name_or_company: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(500))
    billing_country: Mapped[str | None] = mapped_column(String(2))
    tax_id: Mapped[str | None] = mapped_column(String(64))
    billing_email: Mapped[str | None] = mapped_column(String(254))
    pending_billing_country: Mapped[str | None] = mapped_column(String(2))
    pending_effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BillingCountryChange(Base):
    """The history behind the change rules (billing spec section 5.2): one row each time a person
    sets or changes their billing country. `old_country` is null for the first choice. `created_at`
    is when the person asked (the 30-day rule counts from it); `effective_at` is when it applies:
    the same moment for an immediate change, the end of the paid period for a scheduled one."""

    __tablename__ = "billing_country_changes"
    __table_args__ = (
        CheckConstraint(
            "old_country is null or old_country ~ '^[A-Z]{2}$'",
            name="ck_billing_country_changes_old",
        ),
        CheckConstraint("new_country ~ '^[A-Z]{2}$'", name="ck_billing_country_changes_new"),
        Index("ix_billing_country_changes_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    old_country: Mapped[str | None] = mapped_column(String(2))
    new_country: Mapped[str] = mapped_column(String(2))
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Decision(Base):
    """One bullet of a meeting's "Decisions" section. Read from the notes by code; the extraction
    adds what the model said about it and the code checked (`decided_by`, `quote`, `proposed`, the
    related tasks). `fingerprint` is the identity across a re-run, so a decision the owner hid stays
    hidden and a status, revisit date or replaced-by a person set is never overwritten.

    `status`: `approved` (default), `proposed` (from the model), `replaced` / `rejected` (by hand
    only). `replaced_by_id` is the decision that replaced this one."""

    __tablename__ = "decisions"
    __table_args__ = (
        UniqueConstraint("meeting_id", "fingerprint", name="uq_decisions_meeting_fp"),
        CheckConstraint(_in("status", DECISION_STATUSES), name="ck_decisions_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(10), default="approved", server_default="approved")
    # A speaker of the transcript and their words, kept only when the code found them there.
    decided_by: Mapped[str | None] = mapped_column(String(100))
    quote: Mapped[str | None] = mapped_column(String(300))
    revisit_on: Mapped[date | None] = mapped_column(Date)
    replaced_by_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("decisions.id", ondelete="SET NULL"), index=True
    )
    # A person touched status, revisit date or replaced-by: the extraction leaves them be.
    # (`status` itself is the source of truth; this only tells "proposed by the model" apart from
    # "set to proposed by a person".)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DecisionTask(Base):
    """A task that carries out a decision (the Related tasks of the Decisions record)."""

    __tablename__ = "decision_tasks"

    decision_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("decisions.id", ondelete="CASCADE"), primary_key=True
    )
    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class OpenQuestion(Base):
    """One bullet of a meeting's "Open questions" section."""

    __tablename__ = "open_questions"
    __table_args__ = (
        UniqueConstraint("meeting_id", "fingerprint", name="uq_open_questions_meeting_fp"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # W8: who marked it resolved (null when nobody did, or the account has gone).
    resolved_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    # W8: "On next agenda". True = the question is carried to the next meeting of the series until
    # someone resolves it. Only a question of a series meeting is ever carried.
    carry: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewItem(Base):
    """One bullet of a meeting's "Please check" section, for the Review screen. Owner only, like
    vocabulary: `owner_user_id` is the meeting's owner. `heard_as` is set only when the extraction
    call says the bullet is about a possibly misheard name or term and that word is in the
    transcript."""

    __tablename__ = "review_items"
    __table_args__ = (
        UniqueConstraint("meeting_id", "fingerprint", name="uq_review_items_meeting_fp"),
        Index("ix_review_items_owner_checked", "owner_user_id", "checked_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    text: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    heard_as: Mapped[str | None] = mapped_column(String(100))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Task(Base):
    """A thing someone has to do: an action item read from a meeting's notes (`source` `ai`) or a
    task a person typed in (`manual`, no meeting). Every task belongs to a team, which is the
    meeting owner's team for an AI task. The notes bullet is the record; the model only helps with
    the owner, the due date and the quote, and everything it said is checked (app/extraction.py).

    `ai_fingerprint` is the identity across a re-run (spec 3.3). A task a person touched
    (`edited_at` set, or `status` not `todo`) is never overwritten or removed by a re-run. A deleted
    AI task is kept as a tombstone (`deleted_at` set, text cleared) so the same bullet does not
    bring it back."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(_in("status", TASK_STATUSES), name="ck_tasks_status"),
        CheckConstraint(_in("source", TASK_SOURCES), name="ck_tasks_source"),
        CheckConstraint(
            "confidence is null or " + _in("confidence", TASK_CONFIDENCES),
            name="ck_tasks_confidence",
        ),
        Index(
            "uq_tasks_meeting_fingerprint",
            "meeting_id",
            "ai_fingerprint",
            unique=True,
            postgresql_where=sa.text("meeting_id is not null and ai_fingerprint is not null"),
        ),
        Index("ix_tasks_team_id", "team_id", "id"),
        Index("ix_tasks_assignee_user_id", "assignee_user_id"),
        Index("ix_tasks_project_id", "project_id"),
        Index("ix_tasks_milestone_id", "milestone_id"),
        Index("ix_tasks_sprint_id", "sprint_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    meeting_id: Mapped[int | None] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    assignee_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    # The name as said in the meeting, kept when no teammate matched it ("Needs owner").
    spoken_owner: Mapped[str | None] = mapped_column(String(100))
    due_date: Mapped[date | None] = mapped_column(Date)
    due_phrase: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(8), default="todo", server_default="todo")
    quote: Mapped[str | None] = mapped_column(String(300))
    is_new: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    # The model's quote was not found in the transcript: shown without a quote, counted as
    # needing attention.
    unverified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    source: Mapped[str] = mapped_column(String(8), default="manual", server_default="manual")
    ai_fingerprint: Mapped[str | None] = mapped_column(String(64))
    # Position of the bullet in the notes, so a meeting's tasks list in the order of its notes.
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The meeting's date in its owner's zone; today for a manual task.
    assigned_on: Mapped[date | None] = mapped_column(Date)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # W4. A project or milestone that goes away leaves the task with none (the task stays).
    project_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="SET NULL")
    )
    milestone_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("milestones.id", ondelete="SET NULL")
    )
    # Filing was a guess (one keyword hit or a tie): shown as "Check project" until a person
    # confirms or changes the project.
    check_project: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    # W9. The sprint it is planned into; null is the Backlog. A sprint that goes away (its project
    # was deleted) leaves the task in the Backlog.
    sprint_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sprints.id", ondelete="SET NULL")
    )
    # Moved on from a sprint that closed with the task unfinished ("Carried over").
    carried: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    # Suggested tasks (spec 2026-11-08, section 2): an action item the model was unsure about waits
    # for a person to accept it (`suggested` false) or dismiss it (the tombstone). While it waits it
    # is counted nowhere and mailed to nobody. `confidence` is the model's `high`, `medium` or `low`
    # (null: made before extract-v2, or by hand); `reason` is its plain words on why a medium or low
    # item is unclear.
    suggested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    confidence: Mapped[str | None] = mapped_column(String(8))
    reason: Mapped[str | None] = mapped_column(String(200))


class Project(Base):
    """A project of a team (spec 4, 6.3): a name, a colour and the keywords tasks are filed by.
    Visible to the whole team; the counts inside it follow what the viewer may see. Deleting one
    leaves its tasks with no project (`tasks.project_id` is SET NULL) and removes its milestones.
    `sprint_length` is the project's own sprint length (W9); null follows the team's. The
    recurring meetings link waits for W8."""

    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_team_id", "team_id", "id"),
        CheckConstraint(
            "sprint_length is null or " + _in("sprint_length", PROJECT_SPRINT_LENGTHS),
            name="ck_projects_sprint_length",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    color: Mapped[str] = mapped_column(String(7))
    keywords: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=sa.text("'{}'::text[]")
    )
    sprint_length: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Sprint(Base):
    """One sprint of a team (spec 6.4). A team has one series, and a project with its own sprint
    length has another (`project_id` set). Each series keeps exactly two open sprints: the current
    one (the earlier) and the next. Closed ones stay as history. Dates are days in the team's
    zone; the sprint's name is "Sprint {number}", numbers counting up inside the series."""

    __tablename__ = "sprints"
    __table_args__ = (
        Index("ix_sprints_team_id", "team_id", "project_id"),
        Index(
            "uq_sprints_series_number",
            "team_id",
            sa.text("coalesce(project_id, 0)"),
            "number",
            unique=True,
        ),
        CheckConstraint("end_date >= start_date", name="ck_sprints_dates"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    project_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="CASCADE")
    )
    number: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_early: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Milestone(Base):
    """A dated goal. The extraction call may propose one from a meeting (`confirmed_at` null, with
    the words said in `quote`); it only counts once someone confirms it (spec D14). The source
    meeting is kept as a plain reference: deleting the meeting deletes its proposals
    (`services.delete_meeting`) and leaves a confirmed milestone."""

    __tablename__ = "milestones"
    __table_args__ = (
        Index("ix_milestones_team_id", "team_id", "id"),
        Index("ix_milestones_source_meeting_id", "source_meeting_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    project_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("projects.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date] = mapped_column(Date)
    source_meeting_id: Mapped[int | None] = mapped_column(
        ForeignKey("meetings.id", ondelete="SET NULL")
    )
    quote: Mapped[str | None] = mapped_column(String(300))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Series(Base):
    """A recurring meeting of a team (spec 7). It comes from the calendar's recurring-event id
    (`calendar_recurring_id`, found when a calendar meeting's notes are written, or by the hourly
    sync of joined events) or from a person attaching a meeting by hand (then it has none). The
    cadence and the next date are computed, never stored. Visible to the team (title and
    settings); every list and count inside it is filtered by what the viewer may read.

    `project_id` is the W4 link (a series files its tasks into one project); it has no foreign key
    here because projects arrive in their own migration, and W4 writes it."""

    __tablename__ = "series"
    __table_args__ = (
        Index(
            "uq_series_team_recurring",
            "team_id",
            "calendar_recurring_id",
            unique=True,
            postgresql_where=sa.text("calendar_recurring_id is not null"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), index=True
    )
    owner_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    calendar_recurring_id: Mapped[str | None] = mapped_column(String(1024))
    platform: Mapped[str | None] = mapped_column(String(16))
    project_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The worker's repeat-topics job (`app/topics.py`): a hash of what the last successful call was
    # given (an unchanged series costs no call), when it last looked (null = look again now: new
    # notes, a meeting joined or left) and how many calls failed since the input last changed.
    topics_signature: Mapped[str | None] = mapped_column(String(64))
    topics_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    topics_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class SeriesIgnored(Base):
    """A recurring calendar event whose row a person REMOVED from one scope (a team's, or one
    person's personal space): `team_id` is that row's team. The writers that make a row from a
    recurring-event id (`series.link_from_calendar`, `sync_from_joins`, `place_meeting`) check it
    and make nothing, so the next calendar sync does not bring the row back and later meetings of
    the event are not regrouped. One mark per scope: removing Tech's Standup says nothing about a
    person's personal Standup or another team's. Holds the event's id only, no title or name. Goes
    with its team; `created_by` is who removed it (null once their account is gone)."""

    __tablename__ = "series_ignored"
    __table_args__ = (
        UniqueConstraint("team_id", "calendar_recurring_id", name="uq_series_ignored"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    calendar_recurring_id: Mapped[str] = mapped_column(String(1024))
    created_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


TOPIC_REASONS = ("no_decision", "no_owner", "not_final")


class SeriesTopic(Base):
    """A topic that came up in two or more meetings of a series with no decision on it ("Keeps
    coming up"). Stored by the worker's one model call per series and replaced as a set; the page
    reads these rows and never calls the model. `label` and `agenda` are text the model wrote from
    the meetings in `meeting_ids`, so a read shows a topic only to a viewer who may read at least
    two of those meetings (`series.topics_for`)."""

    __tablename__ = "series_topics"
    __table_args__ = (
        CheckConstraint(_in("reason", TOPIC_REASONS), name="ck_series_topics_reason"),
        Index("ix_series_topics_series_id", "series_id", "position"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    series_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("series.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    label: Mapped[str] = mapped_column(String(60))
    agenda: Mapped[str] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(String(12))
    meeting_ids: Mapped[list[int]] = mapped_column(JSONB)
    # Every meeting the model was shown when it wrote this topic (the cited ones are `meeting_ids`):
    # a viewer who cannot read all of them (one was unshared since) is not shown the topic.
    source_meeting_ids: Mapped[list[int]] = mapped_column(JSONB, default=list, server_default="[]")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SeriesAgendaItem(Base):
    """One typed line of a series' "Other agenda items". Consumed (kept, no longer shown) when the
    next meeting of the series is recorded: `consumed_at` is the truth, `consumed_by_meeting_id`
    only says which meeting (it goes null if that meeting is deleted; the line stays consumed)."""

    __tablename__ = "series_agenda_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    series_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("series.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    consumed_by_meeting_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("meetings.id", ondelete="SET NULL")
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SeriesAgendaSend(Base):
    """One press of "Send agenda to attendees": the id the mail rows carry and what the daily caps
    count. Holds no text; the agenda is read when each mail is sent."""

    __tablename__ = "series_agenda_sends"
    __table_args__ = (Index("ix_series_agenda_sends_sender", "sender_user_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    series_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("series.id", ondelete="CASCADE"), index=True
    )
    sender_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    recipient_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SeriesReminder(Base):
    """One reminder mail owed to one person for one occurrence of a series. The unique key is what
    makes it once, however many ticks or workers see the same event. Holds ids and times only; the
    mail is written when it is sent."""

    __tablename__ = "series_reminders"
    __table_args__ = (
        CheckConstraint(_in("kind", REMINDER_KINDS), name="ck_series_reminders_kind"),
        UniqueConstraint(
            "series_id", "user_id", "kind", "starts_at", name="uq_series_reminders_occurrence"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    series_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("series.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(4))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The occurrence the "Join meeting" button reads its link from at send time; the event row is
    # removed two days after it ends, which only drops the button.
    calendar_event_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("calendar_events.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AiRun(Base):
    """One model call made for the AI workspace, kept so the real cost per meeting hour can be
    read off. Like `usage_entries` it outlives the meeting (`meeting_id` is nulled, not cascaded),
    and `error` is the exception class name only: exception text can hold transcript words."""

    __tablename__ = "ai_runs"
    __table_args__ = (
        CheckConstraint(_in("kind", AI_RUN_KINDS), name="ck_ai_runs_kind"),
        CheckConstraint(_in("status", AI_RUN_STATUSES), name="ck_ai_runs_status"),
        Index("ix_ai_runs_meeting_id", "meeting_id"),
        Index("ix_ai_runs_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int | None] = mapped_column(ForeignKey("meetings.id", ondelete="SET NULL"))
    # Whose call it was, for the per-account daily limit on translations: the meeting may be
    # deleted later (`meeting_id` is then nulled), the account's count must not drop with it.
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    # Transcription is priced per audio minute, not per token: the seconds of audio sent.
    audio_seconds: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="ok", server_default="ok")
    error: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MeetingTranslation(Base):
    """The notes and transcript of one meeting in one other language, as a separate view: the
    original is never changed. `source_hash` is the hash of the notes and transcript that were
    translated, so a rewrite of the notes shows up as stale. `failure_code` is a short code, never
    meeting words. `started_at` and `attempts` are the worker's claim (see `app/translation.py`)."""

    __tablename__ = "meeting_translations"
    __table_args__ = (
        UniqueConstraint("meeting_id", "language", name="uq_meeting_translations_meeting_lang"),
        CheckConstraint(_in("status", TRANSLATION_STATUSES), name="ck_meeting_translations_status"),
        CheckConstraint(_in("language", NOTE_LANGUAGES), name="ck_meeting_translations_language"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(
        String(16), default="translating", server_default="translating"
    )
    notes_md: Mapped[str | None] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text)
    source_hash: Mapped[str] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(100))
    failure_code: Mapped[str | None] = mapped_column(String(32))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MeetingShare(Base):
    """One "Share notes by email" request (spec section 10). Holds ids and the sender's own words
    only: the notes are read from the meeting when each mail is SENT, never copied here or into
    `mail_outbox`. Deleted with the meeting."""

    __tablename__ = "meeting_shares"
    __table_args__ = (
        CheckConstraint(_in("status", SHARE_STATUSES), name="ck_meeting_shares_status"),
        CheckConstraint(_in("language", SHARE_LANGUAGES), name="ck_meeting_shares_language"),
        CheckConstraint(_in("attach", SHARE_ATTACH), name="ck_meeting_shares_attach"),
        Index("ix_meeting_shares_meeting_id", "meeting_id", "id"),
        Index("ix_meeting_shares_sender_created", "sender_user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    sender_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    language: Mapped[str] = mapped_column(String(2))
    attach: Mapped[str] = mapped_column(String(8), default="none", server_default="none")
    include_transcript: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    # The sender's optional note: plain text, at most 500 characters, shown escaped and unlinked.
    message: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MeetingShareRecipient(Base):
    """One person a share goes to. `user_id` is set when the address is an active member of the
    sender's team at share time. `status` is what the sender may be told: `not_sent` covers every
    reason a mail did not go (a suppressed address included, never named)."""

    __tablename__ = "meeting_share_recipients"
    __table_args__ = (
        CheckConstraint(
            _in("status", SHARE_RECIPIENT_STATUSES), name="ck_meeting_share_recipients_status"
        ),
        CheckConstraint("email = lower(email)", name="ck_meeting_share_recipients_email_lower"),
        UniqueConstraint("share_id", "email", name="uq_meeting_share_recipients_share_email"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    share_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("meeting_shares.id", ondelete="CASCADE")
    )
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str | None] = mapped_column(String(100))
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShareUsage(Base):
    """How many recipients an account asked to mail, and when: the daily limit's ledger. Kept apart
    from `meeting_shares` so deleting a meeting (which deletes its shares) does not give the day's
    capacity back. Holds no address and no meeting; goes with the account."""

    __tablename__ = "share_usage"
    __table_args__ = (Index("ix_share_usage_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    recipients: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RateHit(Base):
    """One hit on a login or sign-up limit (`app/ratelimit.py`): the bucket's name, a keyed hash of
    the key (never an address or an email), and when (seconds since the epoch)."""

    __tablename__ = "rate_hits"
    __table_args__ = (Index("ix_rate_hits_bucket_key_at", "bucket", "key", "at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    bucket: Mapped[str] = mapped_column(String(32))
    key: Mapped[str] = mapped_column(String(32))
    at: Mapped[float] = mapped_column(sa.Float(precision=53))


class AppState(Base):
    """One row (id 1) of app-wide state. `session_epoch` is bumped to sign everyone out."""

    __tablename__ = "app_state"
    __table_args__ = (CheckConstraint("id = 1", name="ck_app_state_single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_epoch: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Set by the worker on every pass; the home page warns when it goes stale.
    worker_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Pilot settings. Nobody can sign up until the admin opens the pilot. The two nullable ints
    # have a server default only, so an explicit None means "no limit".
    signups_open: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    max_accounts: Mapped[int | None] = mapped_column(Integer, server_default="10")
    # Seconds of recorded audio per account for the whole pilot; null = no cap.
    default_hours_cap_seconds: Mapped[int | None] = mapped_column(Integer, server_default="18000")
    password_signup_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    scheduler_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The join runner (app/join_runner.py): when it first led (joins due before then are closed
    # silently, never joined retroactively), and since when the operator's switch has been off
    # (joins whose deadline passed meanwhile are closed silently when it comes back on).
    autojoin_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    autojoin_paused_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


@sa.event.listens_for(Session, "before_flush")
def _complete_the_join_with_its_meeting(session: Session, flush_context, instances) -> None:
    """A calendar join that is `joined` becomes `completed` in the SAME transaction as its meeting
    leaving `bot_sent` (spec 7.7, plan C12), whichever code moves the meeting: the worker (the bot
    left, or the join failed), Cancel, End, a purge. Done here, at the one place every status
    change passes, so no path can forget it and no crash can leave the two disagreeing. It frees
    the meeting code: a recurring meeting's next event may then join (`uq_scheduled_joins_live_code`
    holds a code while its join is live)."""
    # No look at the old value: an attribute that was never loaded has no history, and the update
    # below only touches a `joined` join, so it is a harmless no-op when the meeting was not live.
    leaving = [
        obj.id
        for obj in session.dirty
        if isinstance(obj, Meeting)
        and obj.id is not None
        and obj.status != "bot_sent"
        and sa.inspect(obj).attrs.status.history.has_changes()
    ]
    if leaving:
        session.execute(
            sa.update(ScheduledJoin)
            .where(ScheduledJoin.meeting_id.in_(leaving), ScheduledJoin.state == "joined")
            .values(state="completed")
            .execution_options(synchronize_session="fetch")
        )


INTEGRATION_KINDS = ("slack_webhook", "linear")


class Integration(Base):
    """A team's connection to an outside service (W10). `config_enc` is the vault blob of the
    secret (a Slack incoming-webhook URL); it is never returned by the API and never logged.
    `status` is `connected` or `failing`; `last_error` is a short fixed sentence, never text from
    the other service. One row per team and kind."""

    __tablename__ = "integrations"
    __table_args__ = (
        CheckConstraint(_in("kind", INTEGRATION_KINDS), name="ck_integrations_kind"),
        CheckConstraint("status in ('connected', 'failing')", name="ck_integrations_status"),
        UniqueConstraint("team_id", "kind", name="uq_integrations_team_kind"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))
    config_enc: Mapped[bytes] = mapped_column(LargeBinary)  # nonce || ciphertext
    key_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="connected", server_default="connected")
    # A non-secret name to show ("Engineering" for a Linear team); never the key.
    label: Mapped[str | None] = mapped_column(String(100))
    last_error: Mapped[str | None] = mapped_column(String(200))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connected_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntegrationPost(Base):
    """One outbound post to an integration, written BEFORE the call is made: the unique index
    makes "once per meeting" true even if the worker retries, and counting a team's rows in the
    last hour is the rate cap. `meeting_id` is null for the test post made when connecting."""

    __tablename__ = "integration_posts"
    __table_args__ = (
        Index("ix_integration_posts_team_created", "team_id", "created_at"),
        Index(
            "uq_integration_posts_meeting",
            "team_id",
            "kind",
            "meeting_id",
            unique=True,
            postgresql_where=sa.text("meeting_id is not null"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))
    meeting_id: Mapped[int | None] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrackerIssue(Base):
    """The issue a task became in the team's tracker (one way, created once). Written before the
    call with `external_id` null as the claim, so two workers never create the same issue; a failed
    call deletes the claim."""

    __tablename__ = "tracker_issues"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), unique=True
    )
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))
    external_id: Mapped[str | None] = mapped_column(String(64))
    identifier: Mapped[str | None] = mapped_column(String(30))
    url: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_tracker_issues_team_created", "team_id", "created_at"),)


class TranscriptShadowMetric(Base):
    """Numbers from one meeting where, in `TRANSCRIPT_SOURCE=skribby`, our own transcription was
    ALSO run (a sampled check, `TRANSCRIPT_SHADOW_PERCENT`) and then thrown away, so the two can be
    compared over many meetings. Numbers only: never transcript text, a name or an email. The
    meeting is the one link, and the row goes with the meeting (a deleted meeting or account leaves
    nothing here)."""

    __tablename__ = "transcript_shadow_metrics"
    __table_args__ = (UniqueConstraint("meeting_id", name="uq_transcript_shadow_metrics_meeting"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    skribby_words: Mapped[int] = mapped_column(Integer)
    own_words: Mapped[int] = mapped_column(Integer)
    shared_words: Mapped[int] = mapped_column(Integer)
    # shared_words over the larger of the two counts, 0 to 1 (1 = the same words).
    shared_share: Mapped[float] = mapped_column(Float)
    skribby_speakers: Mapped[int] = mapped_column(Integer)
    unnamed_segments: Mapped[int] = mapped_column(Integer)
    segments: Mapped[int] = mapped_column(Integer)
    audio_seconds: Mapped[int] = mapped_column(Integer)
    # Which one the notes were made from: `skribby`, or `own` when Skribby's was not used.
    notes_source: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SkribbySegmentEvidence(Base):
    """What Skribby sent for one meeting, kept 7 days so a bad speaker labelling can be diagnosed
    (our own copy of Skribby's is deleted minutes after the meeting). `items` is each transcript
    item as it came (tag, `speaker_name`, the names in `potential_speaker_names`, start, end,
    text); `tags` the name the app derived for each tag and why (given, elimination, sole_candidate,
    one_to_one, meet_timeline, meet_exclusion, unknown).
    It holds the words people said: never logged, never in an API answer or a page. Deleted by the
    retention job after 7 days, with the meeting (`ON DELETE CASCADE`) and with the account."""

    __tablename__ = "skribby_segment_evidence"
    __table_args__ = (
        UniqueConstraint("meeting_id", name="uq_skribby_segment_evidence_meeting"),
        Index("ix_skribby_segment_evidence_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    items: Mapped[list] = mapped_column(JSONB)
    tags: Mapped[dict] = mapped_column(JSONB)
    # Whether SKRIBBY_NAME_BY_ELIMINATION was on when the names were derived.
    by_elimination: Mapped[bool] = mapped_column(Boolean)
    # Who was speaking when, from the meeting platform itself (Skribby's `with-speaker-events`
    # answer, as returned, capped at 400 KB; `app/skribby.py::speaker_events_record`). Null when it
    # could not be fetched. Same retention and deletion as the row.
    events: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# A meeting shared to, or owned by, a team is filed in that team's workspace (workspaces design,
# 12.1): the container follows the share on EVERY writer (the routes, `app/teams.py`, tests,
# scripts), so a team's members never find a meeting readable through the team but absent from its
# list. Clearing a share (unshare, move back) leaves the container where it is: the writers that
# move it elsewhere (`app/meeting_teams.py`, `app/teams.py`, `app/deletion.py`) say so themselves.
def _file_in_team(target: Meeting, value, oldvalue, initiator) -> None:
    if value is not None:
        target.workspace_team_id = value


event.listen(Meeting.shared_team_id, "set", _file_in_team)
event.listen(Meeting.owner_team_id, "set", _file_in_team)


# The "shared by your auto-share rule" label is true only for the write the rule made. Every other
# write of `shared_team_id` (the share and unshare routes, a move, tests, scripts) resets it, so a
# meeting the person shared or unshared by hand never carries the label.
# `teams.apply_share_default` sets it again right after its own write.
def _forget_auto_rule(target: Meeting, value, oldvalue, initiator) -> None:
    target.shared_by_auto_rule = False


event.listen(Meeting.shared_team_id, "set", _forget_auto_rule)


class Recipe(Base):
    """A recipe: what to make from a meeting (a name, the author's instruction, an output type and
    options). Personal (`team_id` null) or the team's (written by its owners and admins only).
    The ten starters are code constants (`app/recipes/library.py`), not rows; `key` is set on a row
    that was copied from one. Deleting one only archives it (`archived_at`): drafts keep the id."""

    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint(_in("output_type", RECIPE_OUTPUT_TYPES), name="ck_recipes_output_type"),
        CheckConstraint(_in("scope", RECIPE_SCOPES), name="ck_recipes_scope"),
        Index("ix_recipes_owner_user_id", "owner_user_id"),
        Index("ix_recipes_team_id", "team_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="CASCADE")
    )
    key: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(100))
    instruction: Mapped[str] = mapped_column(Text)
    output_type: Mapped[str] = mapped_column(String(16), default="document")
    options: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default=sa.text("'{}'::jsonb")
    )
    scope: Mapped[str] = mapped_column(String(8), default="one", server_default="one")
    uses_brief: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    """A draft made from one or more meetings by a recipe: schema-validated blocks, each with the
    lines or meetings it came from (`app/recipes/blocks.py`). Private to `owner_user_id` until
    shared (`DocumentShare`). `status` is `writing` from the request until the worker finishes
    (`app/recipes/service.py`, the translation queue pattern: `started_at` and `attempts` are the
    worker's claim); `failure_code` is a short code, never meeting words. `source_hash` is the hash
    of the meeting text and brief the draft was made from, so a later change shows as stale.
    `recipe_id` is the recipe row, `recipe_key` the starter (code constant) it came from.
    `left_out_count` is how many chosen meetings the owner could not read (left out, said so).
    Deleted with its owner; `DocumentMeeting` rows go with the meeting, the draft stays (a service
    removes the single-meeting drafts when their meeting is deleted)."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(_in("status", DOCUMENT_STATUSES), name="ck_documents_status"),
        CheckConstraint(_in("output_type", RECIPE_OUTPUT_TYPES), name="ck_documents_output_type"),
        Index("ix_documents_owner_created", "owner_user_id", "created_at"),
        Index("ix_documents_status_started", "status", "started_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="SET NULL")
    )
    recipe_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("recipes.id", ondelete="SET NULL")
    )
    recipe_key: Mapped[str | None] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    output_type: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="writing", server_default="writing")
    blocks: Mapped[list] = mapped_column(JSONB, default=list, server_default=sa.text("'[]'::jsonb"))
    # The person's choices at the Make dialog (tone, recipient, ...) and whether to read the brief.
    options: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default=sa.text("'{}'::jsonb")
    )
    use_brief: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    left_out_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    source_hash: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    failure_code: Mapped[str | None] = mapped_column(String(32))
    # Why a `structure` failure was refused, as the validator worded it: a sentence about positions
    # and counts ("block 7: table row 3 has 5 cells for 4 columns"), never meeting, brief or reply
    # text.
    failure_detail: Mapped[str | None] = mapped_column(String(200))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The `ai_runs` row written when the draft was asked for (`pending` until the worker settles
    # it): the daily cap counts it from then on. No foreign key: the ledger outlives the draft.
    ledger_run_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentMeeting(Base):
    """The meetings a draft was made from (one for most recipes, up to 12 for a status report)."""

    __tablename__ = "document_meetings"
    __table_args__ = (Index("ix_document_meetings_meeting_id", "meeting_id"),)

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )


class DocumentShare(Base):
    """A draft shared read-only with a team. Sharing never gives access to the draft's meetings."""

    __tablename__ = "document_shares"
    __table_args__ = (
        UniqueConstraint("document_id", "team_id", name="uq_document_shares_document_team"),
        Index("ix_document_shares_team_id", "team_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE")
    )
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"))
    shared_by_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeamBrief(Base):
    """A team's own reference text the model may use besides the meeting (services, prices, terms,
    house style). One per team, the personal team's included. Edited by owners and admins."""

    __tablename__ = "team_briefs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), unique=True
    )
    text: Mapped[str] = mapped_column(Text, default="", server_default="")
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
