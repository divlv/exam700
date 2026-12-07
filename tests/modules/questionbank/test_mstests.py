"""
Tests for MS tests: screenshot sets registered as catalog collections of their own.

What the rest of the application relies on: MS test questions get ids that never
collide with the PDF questions, the PDF-question figures and draws do not see
them unless asked, and registering them is safe to repeat on every startup.
"""

from __future__ import annotations

import random

import pytest

from api.modules.questionbank import api as questionbank
from api.modules.shared import api as shared
from api.modules.shared.api import get_connection


@pytest.fixture()
def connection(tmp_path):
    """A catalog with five PDF questions."""
    conn = get_connection(tmp_path / "test.sqlite")
    questionbank.ensure_schema(conn)
    for number in range(1, 6):
        questionbank.upsert_question(
            conn,
            questionbank.Question(
                id=number,
                source_file="az-700_exam_questions_with_answers_01.pdf",
                start_page=0,
                end_page=0,
                question_image=f"images/q{number:04d}_question.png",
                answer_image=f"images/q{number:04d}_answer.png",
            ),
        )
    yield conn
    conn.close()


def write_ms_test(root, name: str, numbers: list[int]) -> None:
    """Create an MS test directory with a question/answer pair per number."""
    directory = root / name
    directory.mkdir(parents=True)
    for number in numbers:
        for kind in ("question", "answer"):
            (directory / f"AZ700_PA01_Q{number:02d}_{kind}.png").write_bytes(b"png")


def test_sync_registers_pairs_with_derived_ids(connection, tmp_path):
    root = tmp_path / "mstests"
    write_ms_test(root, "msexam01", [1, 2, 22])

    assert questionbank.sync_ms_tests(connection, root) == {"msexam01": 3}

    question = questionbank.get_question(connection, 10022)
    assert question.collection == "msexam01"
    assert question.question_image == "msexam01/AZ700_PA01_Q22_question.png"
    assert question.answer_image == "msexam01/AZ700_PA01_Q22_answer.png"
    assert questionbank.available_question_ids(connection, "msexam01") == [10001, 10002, 10022]


def test_sync_is_idempotent(connection, tmp_path):
    root = tmp_path / "mstests"
    write_ms_test(root, "msexam01", [1, 2])

    questionbank.sync_ms_tests(connection, root)
    questionbank.sync_ms_tests(connection, root)

    assert questionbank.count(connection, "msexam01") == 2


def test_sync_skips_incomplete_pairs_and_foreign_names(connection, tmp_path):
    root = tmp_path / "mstests"
    write_ms_test(root, "msexam01", [1])
    (root / "msexam01" / "AZ700_PA01_Q02_question.png").write_bytes(b"png")
    (root / "msexam01" / "notes.png").write_bytes(b"png")
    write_ms_test(root, "drafts", [1])

    assert questionbank.sync_ms_tests(connection, root) == {"msexam01": 1}
    assert questionbank.count(connection, None) == 6


def test_sync_without_directory_registers_nothing(connection, tmp_path):
    assert questionbank.sync_ms_tests(connection, tmp_path / "missing") == {}


def test_pdf_question_figures_ignore_ms_tests(connection, tmp_path):
    """The menu, the ordinary draw and the size ceiling stay about the PDF questions."""
    root = tmp_path / "mstests"
    write_ms_test(root, "msexam01", [1, 2, 3])
    questionbank.sync_ms_tests(connection, root)

    assert questionbank.count(connection) == 5
    assert questionbank.count_available(connection) == 5
    assert questionbank.available_question_ids(connection) == [1, 2, 3, 4, 5]
    drawn = questionbank.sample_questions(connection, 5, random.Random(1))
    assert {q.id for q in drawn} == {1, 2, 3, 4, 5}
    assert questionbank.count_available(connection, None) == 8


def test_flag_removes_ms_question_from_its_test(connection, tmp_path):
    root = tmp_path / "mstests"
    write_ms_test(root, "msexam01", [1, 2])
    questionbank.sync_ms_tests(connection, root)

    questionbank.mark_broken(connection, 10001)

    assert questionbank.available_question_ids(connection, "msexam01") == [10002]
    assert questionbank.is_available(connection, 10001) is False


def test_list_ms_tests_in_number_order(connection, tmp_path):
    root = tmp_path / "mstests"
    write_ms_test(root, "msexam02", [1])
    write_ms_test(root, "msexam01", [1, 2])
    questionbank.sync_ms_tests(connection, root)

    assert questionbank.list_ms_tests(connection) == [
        questionbank.MsTest("msexam01", "MS Test 1", 2),
        questionbank.MsTest("msexam02", "MS Test 2", 1),
    ]


def test_question_label():
    assert questionbank.question_label(123) == "№123"
    assert questionbank.question_label(10001) == "MS1 · Q01"
    assert questionbank.question_label(20045) == "MS2 · Q45"


def test_image_path_by_collection(connection, tmp_path, monkeypatch):
    monkeypatch.setattr(shared, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(shared, "MSTESTS_DIR", tmp_path / "mstests")
    write_ms_test(tmp_path / "mstests", "msexam01", [1])
    questionbank.sync_ms_tests(connection, tmp_path / "mstests")

    pdf = questionbank.get_question(connection, 1)
    ms = questionbank.get_question(connection, 10001)

    assert questionbank.image_path(pdf, "answer") == tmp_path / "data" / "images" / "q0001_answer.png"
    assert questionbank.image_path(ms, "question") == (
        tmp_path / "mstests" / "msexam01" / "AZ700_PA01_Q01_question.png"
    )


# code-documentation-2026-12-07T12:00:00
