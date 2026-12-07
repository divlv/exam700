"""
MS tests: screenshot sets of Microsoft practice assessments shipped in the image.

Each ``msexamNN`` directory under ``shared.MSTESTS_DIR`` holds pairs of
``<prefix>_Q<number>_question.png`` / ``<prefix>_Q<number>_answer.png``. At
startup :func:`sync_ms_tests` registers every pair as a catalog row of its own
collection, so the rest of the application - sessions, grades, flags, AI checks -
treats them like any other question. Adding "MS Test 2" means adding a
directory; no code changes.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from api.modules.questionbank import repo
from api.modules.questionbank.domain import (
    COLLECTION_MAIN,
    MsTest,
    Question,
    ms_question_id,
    ms_test_number,
    ms_test_title,
)
from api.modules.shared import api as shared

logger = shared.get_logger(__name__)

_MS_FILE_RE = re.compile(r"^(?P<prefix>.+)_Q(?P<number>\d+)_(?P<kind>question|answer)\.png$")


def _scan_ms_test(directory: Path) -> dict[int, dict[str, str]]:
    """
    Pair up the screenshots of one MS test directory.

    Returns:
        Question number -> ``{"question": file name, "answer": file name}``,
        complete pairs only.
    """
    found: dict[int, dict[str, str]] = {}
    for path in sorted(directory.glob("*.png")):
        match = _MS_FILE_RE.fullmatch(path.name)
        if not match:
            logger.warning("MS test %s: unexpected file name %s, skipped", directory.name, path.name)
            continue
        found.setdefault(int(match.group("number")), {})[match.group("kind")] = path.name

    pairs: dict[int, dict[str, str]] = {}
    for number, files in found.items():
        if "question" in files and "answer" in files:
            pairs[number] = files
        else:
            logger.warning(
                "MS test %s: Q%02d has no %s image, skipped",
                directory.name,
                number,
                "answer" if "question" in files else "question",
            )
    return pairs


def sync_ms_tests(conn: sqlite3.Connection, root: Path | None = None) -> dict[str, int]:
    """
    Register every MS test question found on disk in the catalog.

    Idempotent: a row is upserted by its derived id, so running it on every
    startup is cheap and picks up new directories. A row whose files are gone is
    kept, together with the answers already given to it.

    Args:
        conn: Open connection; the caller commits.
        root: Directory holding the ``msexamNN`` directories. Defaults to
            ``shared.MSTESTS_DIR``.

    Returns:
        Collection -> number of questions registered.
    """
    root = root or shared.MSTESTS_DIR
    registered: dict[str, int] = {}
    if not root.is_dir():
        logger.warning("MS tests directory %s not found, no MS tests", root)
        return registered

    for directory in sorted(p for p in root.iterdir() if p.is_dir()):
        test_number = ms_test_number(directory.name)
        if test_number is None:
            logger.warning("MS tests: directory %s is not msexamNN, skipped", directory.name)
            continue
        pairs = _scan_ms_test(directory)
        for number, files in pairs.items():
            repo.upsert(
                conn,
                Question(
                    id=ms_question_id(test_number, number),
                    source_file=directory.name,
                    start_page=0,
                    end_page=0,
                    question_image=f"{directory.name}/{files['question']}",
                    answer_image=f"{directory.name}/{files['answer']}",
                    collection=directory.name,
                ),
            )
        registered[directory.name] = len(pairs)
        logger.info("MS test %s: %d questions registered", directory.name, len(pairs))
    return registered


def list_ms_tests(conn: sqlite3.Connection) -> list[MsTest]:
    """Return every MS test in the catalog, in test-number order."""
    tests = [
        MsTest(
            collection=collection,
            title=ms_test_title(collection),
            available=repo.count_available(conn, collection),
        )
        for collection in repo.list_collections(conn)
        if ms_test_number(collection) is not None
    ]
    return sorted(tests, key=lambda test: ms_test_number(test.collection) or 0)


def image_path(question: Question, which: str) -> Path:
    """
    Return the file of a question's ``"question"`` or ``"answer"`` image.

    PDF questions live on the data volume; MS test screenshots ship in the image.
    """
    relative = question.question_image if which == "question" else question.answer_image
    root = shared.DATA_DIR if question.collection == COLLECTION_MAIN else shared.MSTESTS_DIR
    return root / relative


# code-documentation-2026-12-07T12:00:00
