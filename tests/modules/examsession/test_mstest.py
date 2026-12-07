"""
Tests for MS test sessions: every question of one MS test, in random order.

An MS test session is an ordinary session in every other respect - listed,
counted and scored - but it draws only from its own collection, and an ordinary
session never draws from it.
"""

from __future__ import annotations

import random

import pytest

from api.modules.examsession import api as examsession
from api.modules.questionbank import api as questionbank
from api.modules.shared.api import get_connection

C, I = examsession.GRADE_CORRECT, examsession.GRADE_INCORRECT
MS_IDS = [10001, 10002, 10003, 10022]


def make_question(number: int, collection: str = "main") -> questionbank.Question:
    return questionbank.Question(
        id=number,
        source_file=collection,
        start_page=0,
        end_page=0,
        question_image=f"q{number}_question.png",
        answer_image=f"q{number}_answer.png",
        collection=collection,
    )


@pytest.fixture()
def connection(tmp_path):
    """Ten PDF questions and an MS test of four."""
    conn = get_connection(tmp_path / "test.sqlite")
    questionbank.ensure_schema(conn)
    examsession.ensure_schema(conn)
    for number in range(1, 11):
        questionbank.upsert_question(conn, make_question(number))
    for qid in MS_IDS:
        questionbank.upsert_question(conn, make_question(qid, "msexam01"))
    conn.commit()
    yield conn
    conn.close()


def test_plan_is_the_whole_test_without_repeats(connection):
    runner = examsession.start_ms_test(connection, "msexam01", random.Random(1))

    plan = [entry.question_id for entry in runner.entries()]
    assert sorted(plan) == MS_IDS
    assert runner.session.kind == "msexam01"
    assert runner.session.planned_count == 4


def test_order_is_random(connection):
    orders = set()
    for seed in range(10):
        runner = examsession.start_ms_test(connection, "msexam01", random.Random(seed))
        orders.add(tuple(entry.question_id for entry in runner.entries()))
        runner.abandon()

    assert len(orders) > 1


def test_ordinary_sessions_never_draw_ms_questions(connection):
    for seed in range(10):
        runner = examsession.start_session(connection, 10, random.Random(seed))
        assert all(entry.question_id <= 10 for entry in runner.entries())
        runner.abandon()


def test_unknown_or_empty_test_is_refused(connection):
    with pytest.raises(examsession.NoQuestionsAvailable):
        examsession.start_ms_test(connection, "main")
    with pytest.raises(examsession.NoQuestionsAvailable):
        examsession.start_ms_test(connection, "msexam09")


def test_answers_count_in_list_and_overview(connection):
    runner = examsession.start_ms_test(connection, "msexam01", random.Random(1))
    for grade in (C, C, C, I):
        runner.grade(grade)
    runner.finish()

    (summary,) = examsession.list_sessions(connection)
    assert summary.session.kind == "msexam01"
    assert summary.tally.correct == 3
    assert summary.tally.incorrect == 1

    overview = examsession.get_overview(connection)
    assert overview.sessions == 1
    assert overview.completed_sessions == 1
    assert overview.passed_sessions == 1
    assert overview.tally.correct == 3


def test_flag_drops_the_position_as_no_replacement_is_left(connection):
    runner = examsession.start_ms_test(connection, "msexam01", random.Random(1))
    first = runner.current().id

    assert runner.flag_broken() is None
    assert runner.pool_exhausted
    assert runner.total == 3
    assert first not in [entry.question_id for entry in runner.entries()]
    assert questionbank.available_question_ids(connection, "msexam01") == sorted(
        set(MS_IDS) - {first}
    )


def test_flag_in_ordinary_session_never_brings_ms_question(connection):
    runner = examsession.start_session(connection, 9, random.Random(1))
    replacement = runner.flag_broken()

    assert replacement is not None
    assert replacement.id <= 10


def test_resume_keeps_order_and_grades(connection):
    runner = examsession.start_ms_test(connection, "msexam01", random.Random(1))
    runner.grade(C)
    plan = [entry.question_id for entry in runner.entries()]

    resumed = examsession.resume_session(connection, runner.session.id)

    assert [entry.question_id for entry in resumed.entries()] == plan
    assert resumed.graded == 1
    assert resumed.current().id == plan[1]


def test_algorithm_change_leaves_ms_plan_alone(connection):
    runner = examsession.start_ms_test(connection, "msexam01", random.Random(1))
    plan = [entry.question_id for entry in runner.entries()]

    assert runner.redraw_upcoming() == 0
    current = examsession.get_selection_algorithm(connection)
    other = next(a for a in examsession.SELECTION_ALGORITHMS if a != current)
    examsession.set_selection_algorithm(connection, other)

    resumed = examsession.resume_session(connection, runner.session.id)
    assert [entry.question_id for entry in resumed.entries()] == plan


def test_a_chosen_number_of_distinct_questions_from_the_test(connection):
    for seed in range(10):
        runner = examsession.start_ms_test(connection, "msexam01", random.Random(seed), size=2)
        plan = [entry.question_id for entry in runner.entries()]
        assert len(set(plan)) == 2 and set(plan) <= set(MS_IDS)
        assert runner.session.planned_count == 2
        runner.abandon()


@pytest.mark.parametrize("size", [0, 5])
def test_a_size_outside_the_test_is_refused(connection, size):
    with pytest.raises(examsession.NoQuestionsAvailable):
        examsession.start_ms_test(connection, "msexam01", size=size)


def test_flag_in_partial_test_replaces_from_the_same_test(connection):
    runner = examsession.start_ms_test(connection, "msexam01", random.Random(1), size=2)
    before = {entry.question_id for entry in runner.entries()}

    replacement = runner.flag_broken()

    assert replacement is not None
    assert replacement.id in set(MS_IDS) - before
    assert runner.total == 2


def test_kind_helpers():
    assert examsession.is_ms_kind("msexam01")
    assert not examsession.is_ms_kind(examsession.KIND_TEST)
    assert not examsession.is_ms_kind(examsession.KIND_QUICK)


# code-documentation-2026-12-07T12:00:00
