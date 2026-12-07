"""MS test mode on the web: its button, the session it starts, and its screenshots."""

from __future__ import annotations

MS_IMAGE = "/img/ms/msexam01/AZ700_PA01_Q01_question.png"


def test_the_menu_offers_each_ms_test(logged_in_client):
    menu = logged_in_client.get("/")

    assert 'href="/session/ms/msexam01"' in menu.text
    assert "MS Test 1" in menu.text
    assert "Доступно вопросов: 3 из 3" in menu.text, "the PDF-question figures ignore MS tests"


def test_an_ms_test_asks_every_question_and_counts_as_a_session(logged_in_client):
    asked = logged_in_client.post("/session/ms/msexam01")

    assert asked.url.path == "/exam"
    assert "MS Test 1 · Вопрос 1 из 2" in asked.text
    assert "MS1 · Q0" in asked.text
    assert 'id="selection-badge"' not in asked.text
    assert "/img/ms/msexam01/AZ700_PA01_Q0" in asked.text
    assert 'id="mark-btn"' in asked.text, "postponing works as in any test"

    logged_in_client.post("/exam/grade", data={"grade": "correct"})
    result = logged_in_client.post("/exam/grade", data={"grade": "correct"})

    assert "/results/" in str(result.url)
    assert "MS Test 1" in result.text
    results = logged_in_client.get("/results")
    assert "Сессий: 1 · завершено: 1 · сдано по порогу: 1" in results.text
    assert "📝 MS Test 1" in results.text


def test_the_button_is_hidden_and_the_post_returns_while_a_session_runs(logged_in_client):
    logged_in_client.post("/session/new", data={"count": "2"})

    menu = logged_in_client.get("/")
    assert 'href="/session/ms/msexam01"' not in menu.text

    for back in (
        logged_in_client.get("/session/ms/msexam01"),
        logged_in_client.post("/session/ms/msexam01", data={"count": "1"}),
    ):
        assert back.url.path == "/exam"
        assert "MS Test 1" not in back.text, "the running session is shown, not a new MS test"


def test_an_unknown_ms_test_leads_back_to_the_menu(logged_in_client):
    assert logged_in_client.get("/session/ms/msexam09").url.path == "/"
    assert logged_in_client.post("/session/ms/msexam09", data={"count": "1"}).url.path == "/"


def test_the_size_form_offers_the_whole_test_by_default(logged_in_client):
    form = logged_in_client.get("/session/ms/msexam01")

    assert form.status_code == 200
    assert "📝 MS Test 1" in form.text
    assert 'action="/session/ms/msexam01"' in form.text
    assert 'value="2" checked' in form.text, "every question is preselected"
    assert 'max="2"' in form.text


def test_a_chosen_size_is_asked(logged_in_client):
    asked = logged_in_client.post("/session/ms/msexam01", data={"count": "1"})

    assert "MS Test 1 · Вопрос 1 из 1" in asked.text


def test_a_custom_size_is_clamped_to_the_test(logged_in_client):
    asked = logged_in_client.post(
        "/session/ms/msexam01", data={"count": "custom", "custom_count": "99"}
    )

    assert "MS Test 1 · Вопрос 1 из 2" in asked.text


def test_choosing_an_ms_size_keeps_the_default_session_size(logged_in_client):
    before = logged_in_client.get("/session/new").text
    logged_in_client.post("/session/ms/msexam01", data={"count": "1"})
    logged_in_client.post("/exam/abandon")

    assert logged_in_client.get("/session/new").text == before


def test_ms_image_is_served_behind_login(client, logged_in_client):
    response = logged_in_client.get(MS_IMAGE)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "immutable" in response.headers["cache-control"]


def test_ms_image_requires_login(client):
    response = client.get(MS_IMAGE, follow_redirects=False)
    assert response.status_code == 303


def test_ms_image_names_are_validated(logged_in_client):
    for url in (
        "/img/ms/msexam01/AZ700_PA01_Q01_question.png.bak",
        "/img/ms/images/q0001_question.png",
        "/img/ms/msexam01/..%2F..%2Fdata%2Faz700.sqlite",
        "/img/ms/msexam01/AZ700_PA01_Q99_question.png",
    ):
        assert logged_in_client.get(url).status_code == 404, url


# code-documentation-2026-12-07T12:00:00
