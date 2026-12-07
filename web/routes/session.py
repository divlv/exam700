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


def _render_form(request: Request, conn: sqlite3.Connection, error: str | None = None):
    available = questionbank.count_available(conn)
    presets = [size for size in PRESETS if size <= available]
    default = min(examsession.get_default_question_count(conn), max(available, 1))

    return templates.TemplateResponse(
        request,
        "new_session.html",
        {
            "available": available,
            "presets": presets,
            "show_all_option": available > 0 and available not in presets,
            "default": default,
            "error": error,
        },
    )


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
    raw = custom_count if count == "custom" else count
    try:
        size = int(raw)
    except ValueError:
        size = 0
    # Clamp exactly as the desktop screen's spinbox does, rather than reject
    # an out-of-range value outright: a phone number input can be nudged past
    # its own min/max by hand, and the request is a plain form post either way.
    size = max(1, min(size, max(available, 1)))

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


@router.post("/session/ms/{collection}")
def ms_test(
    collection: str,
    conn: sqlite3.Connection = Depends(get_db),
    _: str = Depends(require_login),
):
    """
    Start an MS test: every question of it, in random order.

    Like a quick question it is never started on top of an unfinished session.
    An unknown or empty MS test leads back to the menu.
    """
    if examsession.get_active_session(conn) is not None:
        return RedirectResponse(url="/exam", status_code=303)
    try:
        examsession.start_ms_test(conn, collection)
    except examsession.NoQuestionsAvailable:
        return RedirectResponse(url="/", status_code=303)
    return RedirectResponse(url="/exam", status_code=303)
