"""The JSON API under `/api/`: everything the pages do, for the Next.js frontend.

Same session cookie, same login limit and same rules as the pages (the work is in
`app/services.py`). What differs is the wire format:

- `app/auth.py` `guard` runs first: no login gives 401 JSON, never a redirect, and every call
  that is not a read must send the session's token in the `X-CSRF-Token` header (403 otherwise).
- Every error has one shape, `{"error": {"code": "...", "message": "..."}}`; see `install_errors`.
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, Query, Request, Response
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import (
    api_accounts,
    api_admin,
    api_ask,
    api_integrations,
    api_projects,
    api_recipe_board,
    api_recipe_exports,
    api_recipe_library,
    api_recipe_picker,
    api_recipes,
    api_series,
    api_settings,
    api_shares,
    api_sprints,
    api_tasks,
    api_team,
    api_teams,
    api_translation,
    api_workspace,
    api_workspace_prefs,
    auth,
    calendar_api,
    calendar_recurring,
    entitlements,
    export,
    export_text,
    meeting_teams,
    notifications,
    services,
    tasks,
    team_admin,
    teams,
    transcript_edit,
    translation,
    usage,
    visibility,
    workspace,
    workspace_context,
)
from app import series as series_rules
from app.api_schemas import (
    BadgesOut,
    ErrorResponse,
    Login,
    MeetingDetail,
    MeetingList,
    MeetingSummary,
    MoveRequest,
    NewMeeting,
    NewTerm,
    OtherWorkspace,
    Regenerate,
    SessionState,
    ShareRequest,
    TeamRef,
    TemplateCopyOut,
    TemplateIn,
    TemplateList,
    TemplateOut,
    TermCopyOut,
    TermList,
    TermOut,
    TranscriptEdit,
    TranscriptRestore,
    UsageOut,
    UserOut,
    WorkspaceRef,
)
from app.bot_invite import meeting_invite_email
from app.config import get_settings
from app.db import get_session
from app.models import Decision, Meeting, MeetingTranslation, ReviewItem, Team, User, UserSettings
from app.notes_document import (
    build_notes_document,
    content_disposition,
    export_filename,
    parse_transcript,
)
from app.pipeline import (
    MAX_JOIN_ATTEMPTS,
    REASON_UNEXPECTED,
    REMOVAL_REASONS,
    is_join_failure,
    join_retry_at,
)
from app.services import Refused, get_bot_provider, get_openai_client
from app.transcript_text import version_of

REFRESH_SECONDS = 30  # how often the Jinja page refreshes while a meeting is active
LIST_DEFAULT, LIST_MAX = 50, 100

router = APIRouter(
    prefix="/api",
    responses={
        401: {"model": ErrorResponse, "description": "Not logged in"},
        403: {"model": ErrorResponse, "description": "Missing or wrong X-CSRF-Token"},
        422: {"model": ErrorResponse, "description": "Malformed request"},
    },
    # Operation ids are the function names, so generated client methods read well.
    generate_unique_id_function=lambda route: route.name,
)


# ---- errors ----

HTTP_CODES = {
    401: "not_authenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
}


def is_api_path(request: Request) -> bool:
    path = auth.request_path(request)
    return path == "/api" or path.startswith(auth.API_PREFIX)


def error_response(
    status: int,
    code: str,
    message: str,
    fields: list[dict] | None = None,
    headers=None,
    reason: str | None = None,
) -> JSONResponse:
    error: dict = {"code": code, "message": message}
    if fields is not None:
        error["fields"] = fields
    if reason is not None:  # only `hours_cap_reached` under HOURS_MODE=enforce has one
        error["reason"] = reason
    return JSONResponse({"error": error}, status_code=status, headers=headers)


def _validation_fields(exc: RequestValidationError) -> list[dict]:
    """Which fields failed and why. The submitted values are left out: one is a password."""
    fields = []
    for problem in exc.errors():
        path = [part for part in problem["loc"][1:] if isinstance(part, str)]
        fields.append({"field": ".".join(path) or "body", "message": problem["msg"]})
    return fields


def install_errors(app: FastAPI) -> None:
    """Make every error under `/api/` the one JSON shape. Other paths keep their own handling.

    The 401 and 403 handlers are in `app/main.py` beside the page versions of the same two.
    """

    @app.exception_handler(Refused)
    async def _refused(request: Request, exc: Refused):
        return error_response(exc.status, exc.code, exc.message, reason=exc.reason)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        if not is_api_path(request):
            return await http_exception_handler(request, exc)
        code = HTTP_CODES.get(exc.status_code, "error")
        return error_response(exc.status_code, code, str(exc.detail), headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError):
        if not is_api_path(request):
            return await request_validation_exception_handler(request, exc)
        message = "Some fields are missing or not valid."
        return error_response(422, "validation_error", message, _validation_fields(exc))

    @app.exception_handler(Exception)
    async def _crashed(request: Request, exc: Exception):
        # Starlette re-raises after this, so the cause is still logged. Nothing of it is sent.
        if is_api_path(request):
            return error_response(500, "server_error", "Something went wrong on our side.")
        return PlainTextResponse("Internal Server Error", status_code=500)


# ---- session ----


def _usage_out(db: Session, user, settings) -> UsageOut:
    """The `usage` of the session. Off and shadow: the old cap and what is used, as always (the new
    fields are null). Enforce: the same two numbers read from the person's grants, plus the new
    fields (`app/entitlements.py`)."""
    now, poll = datetime.now(UTC), settings.max_poll_hours * 3600
    if settings.hours_mode != "enforce":
        return UsageOut(
            used_seconds=usage.hours_used(db, user, now, poll),
            cap_seconds=usage.effective_cap(db, user),
        )
    held = entitlements.status(db, user, now, poll)
    if held.unlimited:  # the platform admin: no limit, whatever they have recorded
        return UsageOut(
            used_seconds=usage.hours_used(db, user, now, poll),
            cap_seconds=None,
            state=held.state,
            can_record=True,
            unlimited=True,
        )
    # `check_join` with the reserve: a person with a meeting running and few hours left cannot
    # start a second one, and the screen should not offer it.
    can_record = entitlements.check_join(
        db, user, now, poll, reserve_seconds=settings.hours_reserve_minutes * 60
    ).allowed
    # A pilot grant holds what was LEFT of the old allowance; add the usage counted before it was
    # made to both numbers so the bar reads "4 of 5 h", not "0 of 1 h".
    offset = held.display_offset_seconds
    return UsageOut(
        used_seconds=held.holdings_seconds - held.seconds_left + offset,
        cap_seconds=held.holdings_seconds + offset,
        state=held.state,
        seconds_left=held.seconds_left,
        warning=held.warning,
        can_record=can_record,
        unlimited=False,
        period_ends_at=held.period_ends_at,
        trial_ends_at=held.trial_ends_at,
    )


def _workspace_ref(db: Session, user: User, team_id: int) -> WorkspaceRef:
    team = db.get(Team, team_id)
    return WorkspaceRef(
        id=team.id, name=team.name, is_personal=teams.is_personal_of(team, user.id), kind=team.kind
    )


def _other_workspaces(db: Session, user: User, active_id: int) -> list[OtherWorkspace]:
    """Every workspace the person is in except the active one, with how many notifications are
    unread there (the switcher's dot), oldest membership first."""
    unread = notifications.unread_by_workspace(db, user)
    return [
        OtherWorkspace(
            **_workspace_ref(db, user, team_id).model_dump(), unread_notifications=unread[team_id]
        )
        for team_id in teams.team_ids_of(db, user.id)
        if team_id != active_id
    ]


def _session_state(request: Request, db: Session, team_id: int | None = None) -> SessionState:
    current, user = request.state.session, request.state.user
    if user is None:
        return SessionState(
            authenticated=False,
            csrf_token=current["csrf"],
            user=None,
            usage=None,
            unread_notifications=None,
            badges=None,
            active_workspace=None,
            other_workspaces=None,
            multi_team=True,
        )
    settings = request.app.state.settings
    active = team_admin.active_team_or_default(db, user, team_id)
    return SessionState(
        authenticated=True,
        csrf_token=current["csrf"],
        user=UserOut(
            email=user.email,
            name=user.name,
            is_admin=user.is_admin,
            email_verified=user.email_verified_at is not None,
            recording_acknowledged=user.recording_ack_at is not None,
            time_zone=db.scalar(
                select(UserSettings.time_zone).where(UserSettings.user_id == user.id)
            ),
        ),
        usage=_usage_out(db, user, settings),
        unread_notifications=notifications.unread_count(db, user, active.id),
        badges=BadgesOut(
            review_open=workspace.open_review_count(db, user, active),
            tasks_new=tasks.new_count(db, user, active.id),
        ),
        active_workspace=_workspace_ref(db, user, active.id),
        other_workspaces=_other_workspaces(db, user, active.id),
        multi_team=True,
    )


@router.get("/session", tags=["session"])
def read_session(
    request: Request,
    team_id: int | None = Depends(team_admin.requested_team),
    session: Session = Depends(get_session),
) -> SessionState:
    """Whether the cookie is a logged-in session, plus the CSRF token to send on writes.

    Public. Call it first: it also gives a logged-out visitor a cookie to log in with. Logged in,
    it names the user and reports their recorded hours (`usage`).

    The active workspace (`active_workspace`) is the `X-Team-Id` header's, else the person's
    default one (their only team, else their personal workspace: the one the web opens on, the same
    as `is_default` in `GET /api/teams`). `badges` and `unread_notifications` count that workspace
    only, and `other_workspaces` lists the rest with their unread count (the switcher's dot). A team
    the caller is not in is NOT an error here (this call is every page's first): it answers the
    default workspace. Every other route with no header acts on that same default workspace.
    """
    return _session_state(request, session, team_id)


@router.post(
    "/session",
    tags=["session"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
)
def log_in(body: Login, request: Request, session: Session = Depends(get_session)) -> SessionState:
    """Log in with email and password. Public, but needs the X-CSRF-Token from `GET /session`.

    401 `invalid_credentials` for a wrong password or an unknown email (the same answer for
    both, and for an account whose email was never confirmed). 403 `account_suspended` when the
    password was right but the account is suspended. The login limits are the page's: 5 failed
    attempts per client address in 5 minutes and 10 per email in an hour, then 429. The response
    carries the new session's CSRF token: it replaces the one from before login.
    """
    services.log_in(request, session, body.email, body.password)
    return _session_state(request, session)


@router.delete("/session", tags=["session"])
def log_out(request: Request, session: Session = Depends(get_session)) -> SessionState:
    """Log this user out everywhere: every session cookie they were issued stops working.
    Other users are not affected."""
    services.log_out(request, session)
    return _session_state(request, session)


# ---- meetings ----


_title = services.meeting_title


def _platform_label(meeting: Meeting) -> str:
    return {"zoom": "Zoom", "teams": "Microsoft Teams"}.get(meeting.platform, "Google Meet")


def _summary(meeting: Meeting, template_name: str, tasks_count: int = 0) -> MeetingSummary:
    return MeetingSummary(
        id=meeting.id,
        title=_title(meeting),
        platform=meeting.platform,
        native_id=meeting.native_id,
        status=meeting.status,
        step=meeting.step,
        status_text=services.status_text(meeting),
        status_tone=services.status_tone(meeting),
        template_id=meeting.template_id,
        template_name=template_name,
        created_at=meeting.created_at,
        tasks_count=tasks_count,
    )


def _participants(meeting: Meeting) -> list[str]:
    """Speaker names from the labelled transcript, each once, in order of first speaking."""
    if not meeting.speaker_transcript:
        return []
    names: list[str] = []
    for turn in parse_transcript(meeting.speaker_transcript):
        if turn.speaker and turn.speaker not in names:
            names.append(turn.speaker)
    return names


def _workspace_counts(meeting: Meeting, session: Session) -> tuple[int, int]:
    """(shown decisions, open review items) of a meeting, as the Decisions and Review screens
    count them."""
    decisions = session.scalar(
        select(func.count())
        .select_from(Decision)
        .where(Decision.meeting_id == meeting.id, Decision.hidden_at.is_(None))
    )
    review = session.scalar(
        select(func.count())
        .select_from(ReviewItem)
        .where(ReviewItem.meeting_id == meeting.id, ReviewItem.checked_at.is_(None))
    )
    return decisions or 0, review or 0


def _owner_name(session: Session, meeting: Meeting) -> str | None:
    owner = session.get(User, meeting.owner_user_id)
    if owner is None:
        return None
    return visibility.former_or_name(owner)


def _team_ref(session: Session, meeting: Meeting) -> TeamRef | None:
    """The team a meeting is shared with or owned by (the viewer reads it through that team, or is
    the recorder who shared it)."""
    team = session.get(Team, meeting.owner_team_id or meeting.shared_team_id or 0)
    return TeamRef(id=team.id, name=team.name) if team is not None else None


def _can_move_back(session: Session, user: User, meeting: Meeting) -> bool:
    if meeting.owner_team_id is None:
        return False
    member = teams.membership(session, user.id, meeting.owner_team_id)
    return member is not None and member.role in teams.MANAGER_ROLES


def _editor_name(session: Session, meeting: Meeting) -> str | None:
    """Who made the last edit of the transcript, shown to anyone who reads it; null if nobody has
    (or the account is gone)."""
    if meeting.transcript_edited_by_user_id is None:
        return None
    editor = session.get(User, meeting.transcript_edited_by_user_id)
    return visibility.former_or_name(editor) if editor is not None else None


def _detail(meeting: Meeting, session: Session, user: User) -> MeetingDetail:
    """The meeting as its page shows it. The meeting link is never included: a Zoom link
    carries its meeting password. The `can_*` flags are false for a teammate reading a shared
    meeting: only the owner may change it (those routes answer 404 to anyone else)."""
    failed, ready = meeting.status == "failed", meeting.status == "ready"
    owner = visibility.owns(session, user, meeting)  # may change it (the recorder; a team's admin)
    recorder = meeting.owner_user_id == user.id
    block = services.retry_block(meeting) if failed else None
    active = meeting.status in services.ACTIVE
    decisions_count, review_open_count = _workspace_counts(meeting, session) if ready else (0, 0)
    review_open_count = review_open_count if recorder else 0  # review items are the recorder's
    task_rows = tasks.meeting_tasks(session, user, meeting.id) if ready else []
    in_workspace = teams.membership(session, user.id, meeting.workspace_team_id) is not None
    return MeetingDetail(
        workspace_team_id=meeting.workspace_team_id,
        workspace=_workspace_ref(session, user, meeting.workspace_team_id)
        if in_workspace
        else None,
        **_summary(
            meeting,
            services.template_names(session, [meeting])[meeting.template_id],
            sum(1 for task in task_rows if not task.suggested),  # a suggestion is not counted
        ).model_dump(),
        failure_reason=(meeting.failure_reason or REASON_UNEXPECTED) if failed else None,
        bot_invite_email=meeting_invite_email(meeting, get_settings()),
        retry_block=block,
        retry_block_message=services.retry_block_message(meeting, block),
        can_cancel=owner and services.can_cancel(meeting),
        can_end=owner and services.can_end(meeting),
        can_retry=owner and failed and block is None,
        can_regenerate=owner and ready,
        can_delete=owner and not active,
        shared_with_team=visibility.is_shared(meeting),
        can_share=owner and meeting.owner_team_id is None,
        shared_by=None if recorder else _owner_name(session, meeting),
        team=_team_ref(session, meeting),
        owned_by_team=meeting.owner_team_id is not None,
        shared_by_auto_share=recorder
        and visibility.is_shared(meeting)
        and meeting.shared_by_auto_rule,
        kept_private=recorder and meeting.kept_private,
        can_move=(owner and ready and meeting.owner_team_id is None and recorder),
        can_move_back=_can_move_back(session, user, meeting),
        join_attempts=meeting.join_attempts,
        max_join_attempts=MAX_JOIN_ATTEMPTS,
        bot_left_early=ready and meeting.completion_reason in REMOVAL_REASONS,
        speakers_incomplete=meeting.speakers_incomplete,
        refresh_after_seconds=(
            REFRESH_SECONDS if active or (block is not None and is_join_failure(meeting)) else None
        ),
        worker_stale=active and services.worker_is_stale(session),
        join_retry_at=join_retry_at(meeting),
        extraction_status=meeting.extraction_status if ready else None,
        notes=meeting.notes if ready else None,
        notes_html=str(services.render_markdown(meeting.notes)) if ready else None,
        transcript=meeting.speaker_transcript or meeting.transcript or None,
        can_edit_transcript=owner and ready,
        transcript_version=(
            version_of(transcript_edit.shown_text(meeting))
            if transcript_edit.shown_text(meeting)
            else None
        ),
        transcript_edited=transcript_edit.is_edited(meeting),
        transcript_edited_at=meeting.transcript_edited_at,
        transcript_edited_by=_editor_name(session, meeting),
        notes_outdated=ready and transcript_edit.notes_outdated(meeting),
        duration_seconds=meeting.recorded_seconds,
        participants=_participants(meeting),
        decisions_count=decisions_count,
        review_open_count=review_open_count,
        tasks=api_tasks.present(session, user, task_rows),
        series=api_series.meeting_series(session, user, meeting),
        suggest_recurring=recorder
        and owner
        and ready
        and series_rules.can_group(session, user, meeting)
        and series_rules.reused_code(session, meeting),
        can_make_recurring=owner and recorder and series_rules.can_group(session, user, meeting),
        recurring_team_id=series_rules.recurring_team_id(session, user, meeting),
        open_questions=api_series.meeting_questions(session, user, meeting) if ready else [],
        translations=[
            api_translation.brief(row, meeting)
            for row in session.scalars(
                select(MeetingTranslation)
                .where(MeetingTranslation.meeting_id == meeting.id)
                .order_by(MeetingTranslation.language)
            )
        ]
        if ready
        else [],
    )


@router.get(
    "/meetings",
    tags=["meetings"],
    responses={
        422: {"model": ErrorResponse, "description": "`invalid_date`, `invalid_date_range`"}
    },
)
def list_meetings(
    limit: int = Query(LIST_DEFAULT, ge=1, le=LIST_MAX),
    before_id: int | None = Query(None, ge=1, le=services.MAX_ID),
    from_day: str | None = Query(None, alias="from"),
    to_day: str | None = Query(None, alias="to"),
    tz: str | None = Query(None),
    q: str | None = Query(
        None,
        description="Keywords: keep the meetings whose title contains the text, or whose notes "
        "or transcript contain every word of it. 2 to 100 characters.",
    ),
    team_id: int | None = Depends(team_admin.requested_team),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingList:
    """The active team's meetings, newest first. For the next page pass `before_id` =
    `next_before_id`.

    The team is the `X-Team-Id` header (404 `not_found` "No such team." for a team the caller is not
    in), else their default team while multi-team is on. An ordinary team lists the meetings shared
    to it or moved to it, whoever recorded them; the personal team lists only the meetings the
    caller recorded that are neither shared nor moved. The list only narrows what the caller may
    read: a meeting opened by its link opens whatever team is active. With multi-team off and no
    header, the caller's meetings plus any shared with their team, as before.

    `from` and `to` (both optional, `YYYY-MM-DD`) keep only the meetings made on those calendar
    days, both included, in the caller's stored time zone (Settings > Time zone; UTC when none),
    by the same `created_at` the list's day headings use. They work with `before_id`,
    `has_more` and `next_before_id` as without them. 422 `invalid_date` for a value that is not
    a date, 422 `invalid_date_range` when `from` is after `to`. With neither, nothing changes.

    `tz` (optional, an IANA name such as `America/New_York`) is the zone for the days when the
    caller has NO stored zone: the page sends its browser's zone, which is the zone it writes its
    day headings in, so the filter's days are always the headings' days. A stored zone wins and
    `tz` is then ignored. 422 `invalid_time_zone` for a name the server does not know.

    `q` (optional, trimmed, 2 to 100 characters) is the search box: it keeps a meeting when its
    title contains the text (upper and lower case alike; `%` and `_` count as themselves), or,
    for a meeting whose notes are ready, when every word of it appears in the notes or the
    transcript (a word matches by its start, so "pricing" finds "price"). A meeting that is not
    ready can match on its title only. It only narrows the list: the team, the visibility rule,
    the dates, the order and `before_id` paging are as without it. 422 `invalid_query` for a
    value outside 2 to 100 characters. No model is called, so it costs nothing."""
    keywords = services.parse_keywords(q)
    first = services.parse_day(from_day, "From")
    last = services.parse_day(to_day, "To")
    stored = session.scalar(select(UserSettings.time_zone).where(UserSettings.user_id == user.id))
    zone = services.pick_zone(stored, tz)
    created_from, created_before = services.day_range_utc(zone, first, last)
    active = team_admin.active_team(session, user, team_id)
    rows = services.list_meetings(
        session, user, limit + 1, before_id, created_from, created_before, active, keywords
    )
    page = rows[:limit]
    names = services.template_names(session, page)
    counts = tasks.counts_for_meetings(session, user, [m.id for m in page])
    return MeetingList(
        meetings=[
            _summary(meeting, names[meeting.template_id], counts.get(meeting.id, 0))
            for meeting in page
        ],
        has_more=len(rows) > limit,
        next_before_id=page[-1].id if len(rows) > limit else None,
        worker_stale=services.worker_is_stale(session),
        refresh_after_seconds=(
            REFRESH_SECONDS if any(m.status in services.ACTIVE for m in page) else None
        ),
    )


@router.get("/meetings/{meeting_id:id}", tags=["meetings"])
def get_meeting(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    return _detail(services.visible_meeting_or_404(session, user, meeting_id), session, user)


EXPORT_RESPONSES = {
    200: {
        "description": "The file. Built for this request and not stored.",
        "content": {
            "application/pdf": {"schema": {"type": "string", "format": "binary"}},
            export.FORMATS["docx"][0]: {"schema": {"type": "string", "format": "binary"}},
            export_text.TEXT_FORMATS["md"][0]: {"schema": {"type": "string"}},
            export_text.TEXT_FORMATS["txt"][0]: {"schema": {"type": "string"}},
        },
    },
    404: {
        "model": ErrorResponse,
        "description": "No such meeting (or not one the caller may read)",
    },
    409: {
        "model": ErrorResponse,
        "description": "`not_ready`: the notes are not written yet; `translation_missing`: no "
        "finished, current translation in that language",
    },
    500: {"model": ErrorResponse, "description": "`export_failed`: the file could not be built"},
    503: {"model": ErrorResponse, "description": "`export_busy`: another file is being built"},
    504: {"model": ErrorResponse, "description": "`export_timeout`: it took too long"},
}


@router.get(
    "/meetings/{meeting_id:id}/export",
    tags=["meetings"],
    response_class=Response,
    responses=EXPORT_RESPONSES,
)
def export_meeting(
    meeting_id: int,
    format: Literal["pdf", "docx", "md", "txt"] = Query("pdf"),
    transcript: bool = Query(False),
    language: Literal["en", "fr", "es"] = Query("en"),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> Response:
    """The notes (and, with `transcript=true`, the full transcript) as a PDF, Word, Markdown or
    plain-text file.

    `language` `fr` or `es` builds it from the finished, current translation (409
    `translation_missing` when there is none: translate first); `en`, the default, is the
    original.

    Built when asked and never stored. PDF and Word are built one at a time per server process: a
    second request meanwhile gets 503 `export_busy` with `Retry-After`. `md` (the notes as they
    are stored, Markdown, with the title and date above and each speaker's turn bold) and `txt`
    (the same with the marks taken off) are text made in the request itself, so they are never
    busy. The file name is the meeting's title, cleaned, in `Content-Disposition`.
    """
    meeting = services.visible_meeting_or_404(session, user, meeting_id)
    if meeting.status != "ready" or not meeting.notes:
        raise Refused(409, "not_ready", "The notes are not ready yet.")
    title = _title(meeting)
    notes, words = meeting.notes, meeting.speaker_transcript or meeting.transcript
    if language != "en":
        row = session.scalars(
            select(MeetingTranslation).where(
                MeetingTranslation.meeting_id == meeting.id,
                MeetingTranslation.language == language,
            )
        ).first()
        name = translation.language_name(language)
        if row is not None and translation.is_stale(row, meeting):
            raise Refused(
                409,
                "translation_missing",
                f"The {name} translation is out of date. Translate again first.",
            )
        if row is None or row.status != "ready":
            raise Refused(409, "translation_missing", f"Translate the notes to {name} first.")
        notes, words = row.notes_md, row.transcript
    doc = build_notes_document(
        title=title,
        platform_label=_platform_label(meeting),
        started_at=meeting.created_at,
        recorded_seconds=meeting.recorded_seconds,
        notes=notes,
        transcript=words if transcript else None,
        generated_at=datetime.now(UTC),
    )
    session.close()  # the build can take seconds: do not hold a database connection meanwhile
    if format in export_text.TEXT_FORMATS:
        media_type, extension = export_text.TEXT_FORMATS[format]
        text = (
            export_text.build_markdown(doc, notes)
            if format == "md"
            else export_text.build_text(doc)
        )
        return _file_response(text, media_type, export_filename(title, extension))
    media_type, extension = export.FORMATS[format]
    try:
        content = export.build_file(doc, format)
    except export.ExportBusy:
        return error_response(
            503,
            "export_busy",
            "Another file is being prepared. Try again in a few seconds.",
            headers={"Retry-After": "5"},
        )
    except export.ExportFailed as failure:
        if failure.timed_out:
            return error_response(
                504,
                "export_timeout",
                "Preparing the file took too long. Try again, or leave the transcript out.",
            )
        return error_response(500, "export_failed", "The file could not be prepared. Try again.")
    return _file_response(content, media_type, export_filename(title, extension))


def _file_response(content: bytes, media_type: str, filename: str) -> Response:
    """A file built for this request: an attachment, never cached, never sniffed."""
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": content_disposition(filename),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/meetings",
    status_code=201,
    tags=["meetings"],
    responses={code: {"model": ErrorResponse} for code in (400, 403, 409, 502)},
)
def create_meeting(
    body: NewMeeting,
    request: Request,
    response: Response,
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
    provider=Depends(get_bot_provider),
) -> MeetingDetail:
    """Send the bot to a Google Meet or Zoom link, through the same placement as every other way a
    bot is sent. 403 `hours_cap_reached` once the account has used its recorded hours. 409 for the
    rest: `user_limit` (the account is at the most bots allowed at once), `already_in_meeting` (a
    bot of the account's is already in that meeting), `meeting_has_note_taker` (another account's
    bot is in that meeting; the text names nobody) and `bot_busy` (the note taker is full, or a
    placement is under way; the text never says whose meeting holds it). 502 `bot_send_failed`
    when the bot host did not take the bot. The meeting is born in the active workspace (the
    `X-Team-Id` header, else the default one): a member may record into any workspace they belong
    to, on their own hours. `template_id` may be left out: the notes then use the workspace's
    default template (a workspace with none is given the four standard ones first); a template
    named that is not a live one of this workspace is 400 `template_required`."""
    meeting = services.create_meeting(
        session,
        provider,
        user,
        body.url,
        body.template_id,
        request.app.state.settings,
        body.title,
        workspace.id,
    )
    response.headers["Location"] = f"/api/meetings/{meeting.id}"
    return _detail(meeting, session, user)


@router.delete(
    "/meetings/{meeting_id:id}",
    status_code=204,
    tags=["meetings"],
    responses={code: {"model": ErrorResponse} for code in (404, 409, 502)},
)
def delete_meeting(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
    provider=Depends(get_bot_provider),
) -> Response:
    """Delete a meeting and everything taken from it: transcript, notes, translations, decisions,
    open questions, review items, notifications, mail still waiting to be sent, the audio and the
    provider's copy of it. The recorded hours stay counted. Only the one who recorded it (a teammate
    or anyone else gets 404). 409 `meeting_active` while the bot is in the call or the notes are
    being written, 409 `meeting_busy` when the worker holds it (try again), 502
    `recording_delete_failed` when the provider would not remove the recording: nothing is
    deleted."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    services.delete_meeting(session, provider, meeting)
    return Response(status_code=204)


@router.post(
    "/meetings/{meeting_id:id}/share",
    tags=["meetings"],
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No such meeting, or no such team (of the caller's)",
        },
        409: {"model": ErrorResponse, "description": "`personal_team`, `meeting_team_owned`"},
        422: {"model": ErrorResponse, "description": "`team_required`"},
    },
)
def share_meeting(
    meeting_id: int,
    body: ShareRequest | None = None,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    """Share the meeting with one of the caller's teams (the "Share with team" switch): its members
    may read the notes, transcript and tasks, never change them. Only the one who recorded it (a
    teammate or anyone else gets 404). Send `{"team_id": ...}` for a team the caller belongs to
    (404 `not_found` for any other, 409 `personal_team` for their own personal space); send
    nothing and the default team is used, as before multi-team, unless the caller is on two or more
    teams (422 `team_required`). A meeting is shared with one team: sharing again moves it. 409
    `meeting_team_owned` for a meeting moved to a team. The team's default (`share_new_meetings`)
    is read once, when the notes are first written; this is how a person shares one by hand."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    meeting_teams.share(session, user, meeting, body.team_id if body else None)
    session.commit()
    return _detail(meeting, session, user)


@router.delete(
    "/meetings/{meeting_id:id}/share",
    tags=["meetings"],
    responses={
        404: {"model": ErrorResponse, "description": "No such meeting (or not the caller's)"},
        409: {"model": ErrorResponse, "description": "`meeting_team_owned`"},
    },
)
def unshare_meeting(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    """Make the meeting private again: teammates lose it at once. Only the owner; 404 for anyone
    else. Doing it twice is fine. 409 `meeting_team_owned` for a meeting moved to a team."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    meeting_teams.unshare(session, meeting)
    session.commit()
    return _detail(meeting, session, user)


@router.post(
    "/meetings/{meeting_id:id}/move",
    tags=["meetings"],
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No such meeting, or no such team (of the caller's)",
        },
        409: {
            "model": ErrorResponse,
            "description": "`personal_team`, `already_moved`, `meeting_not_ready`",
        },
    },
)
def move_meeting(
    meeting_id: int,
    body: MoveRequest,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    """Move the meeting to a team the caller belongs to: the team owns it from now on. Every member
    reads it; the recorder (while a member) and the team's owners and admins change it; it stays
    with the team if the recorder leaves it or deletes their account (they then show as "Former
    member"). Only the recorder, only a finished meeting. Doing it again for the same team is
    fine. The page must say so first: "This meeting will belong to the team. It stays with the
    team even if you leave or delete your account." Its tasks move to the team."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    meeting_teams.move(session, user, meeting, body.team_id)
    session.commit()
    return _detail(meeting, session, user)


@router.post(
    "/meetings/{meeting_id:id}/move-back",
    tags=["meetings"],
    responses={
        403: {"model": ErrorResponse, "description": "`team_forbidden`"},
        404: {"model": ErrorResponse, "description": "No such meeting"},
        409: {"model": ErrorResponse, "description": "`not_moved`, `recorder_gone`"},
    },
)
def move_meeting_back(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    """Give a team's meeting back to its recorder (private to them again; its tasks go to their
    personal team). Only an owner or admin of the team that owns it (403 `team_forbidden` for any
    other reader, the recorder included). 409 `not_moved` for a meeting no team owns, 409
    `recorder_gone` when the recorder deleted their account."""
    meeting = services.visible_meeting_or_404(session, user, meeting_id)
    meeting_teams.move_back(session, user, meeting)
    session.commit()
    return _detail(meeting, session, user)


@router.post(
    "/meetings/{meeting_id:id}/cancel",
    tags=["meetings"],
    responses={code: {"model": ErrorResponse} for code in (404, 409, 502)},
)
def cancel_meeting(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
    provider=Depends(get_bot_provider),
) -> MeetingDetail:
    """Take the bot out of a meeting that is still `bot_sent` and discard it. Only when `can_cancel`
    is true: once the bot has been ended with `POST /end` (the notes are being written) it is 409
    `already_ending`, and while the bot is still starting (its send got no clear answer; the page
    reads "Starting the bot") it is 409 `bot_starting`: try again in a minute; 409 `meeting_busy`
    when the worker holds the meeting, try again."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    return _detail(services.cancel_meeting(session, provider, meeting), session, user)


@router.post(
    "/meetings/{meeting_id:id}/end",
    tags=["meetings"],
    responses={code: {"model": ErrorResponse} for code in (404, 409, 502)},
)
def end_meeting(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
    provider=Depends(get_bot_provider),
) -> MeetingDetail:
    """ "End now and write the notes": take the bot out of the call and write the notes from what
    it recorded. Only when `can_end` is true (409 `not_endable` otherwise, 409 `already_ending`
    when it was asked already, 409 `meeting_busy` when the worker holds the meeting: try again).
    The meeting stays `bot_sent` while the bot leaves, then follows the usual steps; it is not a
    cancel and nothing is discarded."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    return _detail(services.end_meeting(session, provider, meeting), session, user)


@router.post(
    "/meetings/{meeting_id:id}/retry",
    tags=["meetings"],
    responses={code: {"model": ErrorResponse} for code in (403, 404, 409, 502)},
)
def retry_meeting(
    meeting_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
    provider=Depends(get_bot_provider),
) -> MeetingDetail:
    """Resume a failed meeting at the step that failed. Only when `can_retry` is true. For a
    meeting whose join the worker ended (Google refused the bot, or it hung on a prompt) this
    sends a new bot instead, no sooner than 5 minutes after the failure."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    return _detail(services.retry_meeting(session, meeting, provider), session, user)


@router.post(
    "/meetings/{meeting_id:id}/regenerate",
    tags=["meetings"],
    responses={
        **{code: {"model": ErrorResponse} for code in (400, 404, 409, 502)},
        403: {
            "model": ErrorResponse,
            "description": "Missing or wrong X-CSRF-Token; or `plan_inactive`: the caller has no "
            "live plan or trial (only when the server runs `FEATURE_GATES_MODE=enforce`)",
        },
    },
)
def regenerate_notes(
    meeting_id: int,
    body: Regenerate,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
    openai_client=Depends(get_openai_client),
) -> MeetingDetail:
    """Rewrite the notes of a `ready` meeting with a template. Runs in the request: allow 5 min."""
    meeting = services.owned_meeting_or_404(session, user, meeting_id)
    return _detail(
        services.regenerate_notes(session, user, meeting, body.template_id, openai_client),
        session,
        user,
    )


_EDIT_ERRORS = {code: {"model": ErrorResponse} for code in (404, 409, 422)}


@router.patch(
    "/meetings/{meeting_id:id}/transcript",
    tags=["meetings"],
    responses={
        **_EDIT_ERRORS,
        403: {
            "model": ErrorResponse,
            "description": "Missing or wrong X-CSRF-Token, or `team_forbidden`: the caller can "
            "read the meeting but may not change it",
        },
    },
)
def edit_transcript(
    meeting_id: int,
    body: TranscriptEdit,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    """Edit the transcript of a `ready` meeting: rename a speaker everywhere (`rename`), or change
    one line's words and/or speaker (`line`, the 1-based row of the page, with `text` and/or
    `speaker`). The number and order of lines never change. The original is kept once, before the
    first edit (`POST .../transcript/restore` puts it back). Nothing is rewritten: the response has
    `notes_outdated: true` until the owner rewrites the notes. Who may: whoever may delete the
    meeting (its recorder; a team's owner and admins); 403 `team_forbidden` for a reader, 404 when
    the caller cannot read it. 409 `not_ready`, `transcript_changed` (the `version` is old),
    `speaker_exists` (renaming into an existing speaker needs `merge: true`), `meeting_busy`; 422
    `no_speakers`, `speaker_not_found`, `invalid_name`, `empty_text`, `no_change`,
    `line_out_of_range`, `invalid_edit`."""
    meeting = transcript_edit.editable_meeting(session, user, meeting_id)
    if body.rename is not None:
        meeting = transcript_edit.rename(
            session,
            user,
            meeting,
            body.version,
            body.rename.from_,
            body.rename.to,
            body.rename.merge,
        )
    else:
        assert body.line is not None
        meeting = transcript_edit.change_line(
            session, user, meeting, body.version, body.line, body.text, body.speaker
        )
    return _detail(meeting, session, user)


@router.post(
    "/meetings/{meeting_id:id}/transcript/restore",
    tags=["meetings"],
    responses={
        **_EDIT_ERRORS,
        403: {
            "model": ErrorResponse,
            "description": "Missing or wrong X-CSRF-Token, or `team_forbidden`",
        },
    },
)
def restore_transcript(
    meeting_id: int,
    body: TranscriptRestore,
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> MeetingDetail:
    """Put back the transcript as it was before the first edit and forget the edits. 409
    `nothing_to_restore` when it was never edited; the other refusals are those of the edit."""
    meeting = transcript_edit.editable_meeting(session, user, meeting_id)
    meeting = transcript_edit.restore(session, meeting, body.version)
    return _detail(meeting, session, user)


# ---- templates ----

_WRITER_ERRORS = {
    403: {"model": ErrorResponse, "description": "`team_forbidden`: only an owner or admin writes"},
    404: {"model": ErrorResponse, "description": "A team the caller is not in"},
}


@router.get("/templates", tags=["templates"], responses={404: _WRITER_ERRORS[404]})
def list_templates(
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TemplateList:
    """The active workspace's templates (the `X-Team-Id` header, else the default workspace),
    sorted by name. Every member reads and uses them; owners and admins write them."""
    rows = services.list_templates(session, workspace)
    return TemplateList(templates=[TemplateOut.model_validate(row) for row in rows])


@router.post(
    "/templates",
    status_code=201,
    tags=["templates"],
    responses={400: {"model": ErrorResponse}, **_WRITER_ERRORS},
)
def create_template(
    body: TemplateIn,
    response: Response,
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TemplateOut:
    template = services.save_template(session, user, workspace, None, body.name, body.instructions)
    response.headers["Location"] = f"/api/templates/{template.id}"
    return TemplateOut.model_validate(template)


@router.post(
    "/templates/copy-from-personal",
    tags=["templates"],
    responses={409: {"model": ErrorResponse, "description": "`personal_team`"}, **_WRITER_ERRORS},
)
def copy_templates_from_personal(
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TemplateCopyOut:
    """Copy the caller's personal-workspace templates into the active workspace (owners and
    admins). A name already in the workspace is skipped, never overwritten. 409 `personal_team`
    when the active workspace is the personal one."""
    copied, skipped, rows = services.copy_templates_from_personal(session, user, workspace)
    return TemplateCopyOut(
        copied=copied,
        skipped=skipped,
        templates=[TemplateOut.model_validate(row) for row in rows],
    )


@router.put(
    "/templates/{template_id:id}",
    tags=["templates"],
    responses={400: {"model": ErrorResponse}, **_WRITER_ERRORS},
)
def update_template(
    template_id: int,
    body: TemplateIn,
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TemplateOut:
    """Replace the name and instructions of one of the active workspace's templates. A template
    of another workspace is a 404."""
    template = services.template_or_404(session, workspace, template_id)
    services.save_template(session, user, workspace, template, body.name, body.instructions)
    return TemplateOut.model_validate(template)


@router.delete(
    "/templates/{template_id:id}",
    status_code=204,
    tags=["templates"],
    responses={409: {"model": ErrorResponse}, **_WRITER_ERRORS},
)
def delete_template(
    template_id: int,
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> Response:
    """Delete a template of the active workspace. Meetings written with it keep their notes and the
    template name they show; a calendar setting that pointed at it moves to the workspace's oldest
    template left. 409 `last_template` for the only one."""
    services.delete_template(session, user, workspace, template_id)
    return Response(status_code=204)


# ---- vocabulary ----


@router.get("/vocabulary", tags=["vocabulary"], responses={404: _WRITER_ERRORS[404]})
def list_terms(
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TermList:
    """The active workspace's terms, sorted alphabetically."""
    return TermList(
        terms=[TermOut(id=row.id, term=row.term) for row in services.list_terms(session, workspace)]
    )


@router.post(
    "/vocabulary",
    status_code=201,
    tags=["vocabulary"],
    responses={400: {"model": ErrorResponse}, **_WRITER_ERRORS},
)
def add_term(
    body: NewTerm,
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TermOut:
    row = services.add_term(session, user, workspace, body.term)
    return TermOut(id=row.id, term=row.term)


@router.post(
    "/vocabulary/copy-from-personal",
    tags=["vocabulary"],
    responses={409: {"model": ErrorResponse, "description": "`personal_team`"}, **_WRITER_ERRORS},
)
def copy_terms_from_personal(
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> TermCopyOut:
    """Copy the caller's personal-workspace terms into the active workspace (owners and admins),
    never doubling one that is there. 409 `personal_team` for the personal workspace itself."""
    copied, skipped, rows = services.copy_terms_from_personal(session, user, workspace)
    return TermCopyOut(
        copied=copied,
        skipped=skipped,
        terms=[TermOut(id=row.id, term=row.term) for row in rows],
    )


@router.delete(
    "/vocabulary/{term_id:id}",
    status_code=204,
    tags=["vocabulary"],
    responses={404: {"model": ErrorResponse}, 403: _WRITER_ERRORS[403]},
)
def delete_term(
    term_id: int,
    workspace: Team = Depends(workspace_context.current),
    session: Session = Depends(get_session),
    user: User = Depends(auth.current_user),
) -> Response:
    if not services.delete_term(session, user, workspace, term_id):
        raise StarletteHTTPException(404, "No such term")
    return Response(status_code=204)


router.include_router(api_accounts.router)
router.include_router(api_admin.router)
router.include_router(api_settings.router)
router.include_router(api_workspace_prefs.router)
router.include_router(api_integrations.router)
router.include_router(calendar_api.router)
router.include_router(calendar_api.joins_router)
router.include_router(calendar_recurring.router)
router.include_router(api_workspace.router)
router.include_router(api_tasks.router)
router.include_router(api_teams.router)
router.include_router(api_series.router)
router.include_router(api_projects.router)
router.include_router(api_sprints.router)
router.include_router(api_team.router)
router.include_router(api_translation.router)
router.include_router(api_recipes.router)
router.include_router(api_recipe_board.router)
router.include_router(api_recipe_picker.router)
router.include_router(api_ask.router)
router.include_router(api_shares.router)
router.include_router(api_recipe_library.router)
router.include_router(api_recipe_exports.router)
