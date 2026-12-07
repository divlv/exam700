"""
Domain model of the question bank.

A question is not stored as text: the source PDFs contain no text layer at all,
so a question is a pair of pre-rendered PNG images (the question with its A/B/C/D
options, and the correct answer with its explanation) plus the geometry those
images were cut from.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: Grades a user can give themselves. Kept here because both the question bank
#: and the later exam-session module refer to the same vocabulary.
GRADE_CORRECT = "correct"
GRADE_PARTIAL = "partial"
GRADE_INCORRECT = "incorrect"
GRADES = (GRADE_CORRECT, GRADE_PARTIAL, GRADE_INCORRECT)

#: Collection of the questions cut from the source PDFs.
COLLECTION_MAIN = "main"

#: An MS test is a directory ``msexamNN`` of screenshots from a Microsoft
#: practice assessment; ``NN`` is its number, so ``msexam01`` is "MS Test 1".
MS_COLLECTION_RE = re.compile(r"^msexam(\d{2})$")

#: MS test questions get ids ``MS_ID_BASE * test number + question number``
#: (MS Test 1, Q01 -> 10001), well above the 1..370 of the main catalog. Every
#: table keys rows by a bare question id, so this keeps answers, flags and AI
#: answers of the two kinds of question apart without a schema change there.
MS_ID_BASE = 10_000


def ms_test_number(collection: str) -> int | None:
    """Return the number of an MS test collection, or ``None`` for any other."""
    match = MS_COLLECTION_RE.fullmatch(collection)
    return int(match.group(1)) if match else None


def ms_test_title(collection: str) -> str:
    """Return the name the UI shows for an MS test collection, e.g. "MS Test 1"."""
    return f"MS Test {ms_test_number(collection)}"


def ms_question_id(test_number: int, question_number: int) -> int:
    """Return the catalog id of one MS test question."""
    return MS_ID_BASE * test_number + question_number


def question_label(question_id: int) -> str:
    """
    Return how the UI names a question: ``№123`` or ``MS1 · Q01``.

    Derived from the id alone, so screens that only hold a stored answer's
    ``question_id`` can label it without loading the question.
    """
    if question_id < MS_ID_BASE:
        return f"№{question_id}"
    test_number, number = divmod(question_id, MS_ID_BASE)
    return f"MS{test_number} · Q{number:02d}"


@dataclass(frozen=True)
class MsTest:
    """
    One MS test found in the catalog.

    Attributes:
        collection: Directory name and catalog collection, e.g. ``msexam01``.
        title: Name shown on its button, e.g. "MS Test 1".
        available: How many of its questions may be drawn right now.
    """

    collection: str
    title: str
    available: int


@dataclass(frozen=True)
class Question:
    """
    One exam question with its prepared images.

    Attributes:
        id: Question number as printed in the source PDF, 1..370. Used as the
            primary key so a rebuild updates rows in place instead of duplicating.
        source_file: File name the question came from, e.g.
            ``az-700_exam_questions_with_answers_01.pdf``.
        start_page: Zero-based index of the page the question marker sits on.
        end_page: Zero-based index of the page the answer region ends on. Differs
            from ``start_page`` whenever a question or answer spans pages.
        question_image: Path of the question PNG, relative to the data directory.
        answer_image: Path of the answer PNG, relative to the data directory.
        geometry: Opaque payload describing the bands the images were cut from,
            kept so images can be re-rendered at another DPI without re-parsing
            the PDF. Produced and interpreted by the ``ingest`` module.
        has_answer: Whether the source PDF actually printed an answer. Sixty of
            the questions carry the ``Correct Answer:`` label with nothing after
            it, so self-grading them is impossible and they are never drawn for a
            session. Derived by the build, therefore overwritten on every rebuild.
        created_at: ISO-8601 timestamp of the last build of this row.
        collection: :data:`COLLECTION_MAIN` for the PDF questions, or the MS
            test directory (``msexam01``) the screenshots ship in. The image
            paths of an MS test question are relative to the MS tests directory
            instead of the data directory.
    """

    id: int
    source_file: str
    start_page: int
    end_page: int
    question_image: str
    answer_image: str
    geometry: dict[str, Any] = field(default_factory=dict)
    has_answer: bool = True
    created_at: str = ""
    collection: str = COLLECTION_MAIN


@dataclass(frozen=True)
class BrokenMark:
    """
    A question the user marked as badly cropped.

    Some questions are cut incorrectly because of defects in the source
    material. The user flags those during a session; a flagged question is
    dropped from sampling and from every statistic, until the flag is removed on
    the administration screen.

    Attributes:
        question: The flagged question, so the screen can show its image.
        marked_at: ISO-8601 timestamp of when the flag was set.
    """

    question: Question
    marked_at: str


# code-documentation-2026-09-05T18:24:39
