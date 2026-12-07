"""
Starting a new exam session, or a single quick question.

The only choice offered for a session - on the desktop and here - is how many
questions to draw: no topic filters, no difficulty, no "mistakes only" mode. The
questions themselves are chosen by the answer-history rules in
``examsession``; a quick question is chosen by the very same rules.
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from api.modules.examsession import api as examsession
from api.modules.questionbank import api as questionbank
from web.deps import get_db, require_login
from web.templating import templates

router = APIRouter()

#: Same preset sizes the desktop new-session screen offers.
PRESETS = (10, 20, 30, 50, 100)


def _render_form(
    request: Request,
    conn: sqlite3.Connection,
    error: str | None = None,
    *,
    title: str = "Новая сессия",
    action: str = "/session/new",
    available: int | None = None,
    default: int | None = None,
    ms_test: bool = False,
):
    """
    Render the session-size form: for an ordinary session by default, or for an
    MS test when the caller passes its title, form address and question count.
    """
    if available is None:
        available = questionbank.count_available(conn)
    presets = [size for size in PRESETS if size <= available]
    if default is None:
        default = examsession.get_default_question_count(conn)
    default = min(default, max(available, 1))

    return templates.TemplateResponse(
        request,
        "new_session.html",
        {
            "title": title,
            "action": action,
            "ms_test": ms_test,
            "available": available,
            "presets": presets,
            "show_all_option": available > 0 and available not in presets,
            "default": default,
            "error": error,
        },
    )


def _requested_size(count: str, custom_count: str, available: int) -> int:
    """
    Read the size chosen on the form, clamped to 1..available.

    Clamped exactly as the desktop screen's spinbox does, rather than rejected:
    a phone number input can be nudged past its own min/max by hand, and the
    request is a plain form post either way.
    """
    raw = custom_count if count == "custom" else count
    try:
        size = int(raw)
    except ValueError:
        size = 0
    return max(1, min(size, max(available, 1)))


@router.get("/session/new")
def new_session_form(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
    _: str = Depends(require_login),
):
    return _render_form(request, conn)


@router.post("/session/new")
def new_session_submit(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
    _: str = Depends(require_login),
    count: str = Form(...),
    custom_count: str = Form(""),
):
    available = questionbank.count_available(conn)
    size = _requested_size(count, custom_count, available)

    try:
        examsession.start_session(conn, size)
    except examsession.NoQuestionsAvailable:
        return _render_form(request, conn, error="Недостаточно доступных вопросов.")

    examsession.set_default_question_count(conn, size)
    return RedirectResponse(url="/exam", status_code=303)


@router.post("/session/quick")
def quick_question(
    conn: sqlite3.Connection = Depends(get_db),
    _: str = Depends(require_login),
):
    """
    Ask one question on its own, chosen like any session's questions.

    Never started on top of an unfinished session: that one would be left
    hanging, so the user is taken back to it instead.
    """
    if examsession.get_active_session(conn) is not None:
        return RedirectResponse(url="/exam", status_code=303)
    try:
        examsession.start_quick_question(conn)
    except examsession.NoQuestionsAvailable:
        return RedirectResponse(url="/", status_code=303)
    return RedirectResponse(url="/exam", status_code=303)


def _ms_test(conn: sqlite3.Connection, collection: str) -> questionbank.MsTest | None:
    """The MS test of this collection, if it exists and has questions to ask."""
    for test in questionbank.list_ms_tests(conn):
        if test.collection == collection and test.available > 0:
            return test
    return None


@router.get("/session/ms/{collection}")
def ms_test_form(
    request: Request,
    collection: str,
    conn: sqlite3.Connection = Depends(get_db),
    _: str = Depends(require_login),
):
    """
    Ask how many questions of an MS test to take; every one is preselected.

    Like a quick question it is never started on top of an unfinished session,
    and an unknown or empty MS test leads back to the menu.
    """
    if examsession.get_active_session(conn) is not None:
        return RedirectResponse(url="/exam", status_code=303)
    test = _ms_test(conn, collection)
    if test is None:
        return RedirectResponse(url="/", status_code=303)
    return _render_form(
        request,
        conn,
        title=f"📝 {test.title}",
        action=f"/session/ms/{test.collection}",
        available=test.available,
        default=test.available,
        ms_test=True,
    )


@router.post("/session/ms/{collection}")
def ms_test_submit(
    collection: str,
    conn: sqlite3.Connection = Depends(get_db),
    _: str = Depends(require_login),
    count: str = Form(""),
    custom_count: str = Form(""),
):
    """
    Start an MS test of the chosen size: random questions of it, no repeats.

    Without a size (an old form, a stray post) the whole test is asked. The
    choice is not remembered: the default size setting is about ordinary
    sessions.
    """
    if examsession.get_active_session(conn) is not None:
        return RedirectResponse(url="/exam", status_code=303)
    test = _ms_test(conn, collection)
    if test is None:
        return RedirectResponse(url="/", status_code=303)
    size = _requested_size(count, custom_count, test.available) if count else None
    try:
        examsession.start_ms_test(conn, collection, size=size)
    except examsession.NoQuestionsAvailable:
        return RedirectResponse(url="/", status_code=303)
    return RedirectResponse(url="/exam", status_code=303)
