"""Data and page tests. `client` is signed in as lead1 (sees all teams); permission tests are in test_auth.py."""


import pytest


@pytest.fixture()
def student(login):
    """Signed in as student1 (assessor on CAPSTONE_COURSE), the old DEMO_USER these tests were written for."""
    return login("student1")


def test_pages_render(client):
    for path in ["/", "/assessment", "/task-wheel", "/opfor"]:
        assert client.get(path).status_code == 200


def test_tasks_tree_shape(client):
    data = client.get("/api/tasks").get_json()
    assert [t["id"] for t in data] == ["CT1", "CT2", "CT3", "CT4", "CT5", "CT7"]
    ct1 = data[0]
    assert ct1["children"][0]["id"] == "CT1.1"
    assert ct1["children"][0]["children"][0]["id"] == "CT1.1.P1"
    assert "children" not in ct1["children"][0]["children"][0]  # leaves have no children key


def test_injects_unfiltered(client):
    assert len(client.get("/api/injects").get_json()) == 5


def test_injects_filters(client):
    white = client.get("/api/injects?type=white").get_json()
    assert [i["id"] for i in white] == ["INJ-005"]
    day1 = client.get("/api/injects?day=1").get_json()
    assert [i["id"] for i in day1] == ["INJ-004"]
    team_a = client.get("/api/injects?team=Blue Team A").get_json()
    assert {i["id"] for i in team_a} == {"INJ-001", "INJ-002"}
    assert client.get("/api/injects?day=abc").get_json() == []


def test_inject_fields_match_old_api(client):
    inject = client.get("/api/injects").get_json()[0]
    assert set(inject) == {"id", "title", "type", "day", "team", "status", "priority", "description"}
    assert isinstance(inject["team"], str)


def test_assessment_counts_computed_from_evaluations(client):
    data = client.get("/api/assessment").get_json()
    assert [t["name"] for t in data] == ["CAPSTONE_COURSE"]
    cats = data[0]["categories"]
    assert "IDENTIFY" not in cats  # no placeholder rows, only real core tasks
    # CT1 leaves: P1 complete (green), P5 in-progress (amber), E1 unscored
    assert cats["Core Task 1"] == [1, 0, 0, 1, 1]
    # CT2 has 6 groups x 4 checkpoints, all unscored
    assert cats["Core Task 2"] == [0, 0, 0, 0, 24]


def test_seed_is_idempotent(app):
    from seed import seed_database
    assert seed_database() is False


def test_assessor_catalog_is_team_scoped_and_shaped_for_frontend(student):
    data = student.get("/api/assessor/catalog").get_json()
    assert data["me"] == {"username": "student1", "role": "ASSESSOR"}
    assert data["teams"] == [{"id": "1", "name": "CAPSTONE_COURSE"}]
    assert data["exercise"]["currentDay"] == 2
    assert data["playCards"] == []
    assert any(measure["code"] == "CT1.1.P1" for measure in data["measures"])
    saved = next(item for item in data["evaluations"] if item["rating"] == "GREEN")
    assert saved["playCardId"] == "general"
    assert saved["teamId"] == "1"


def test_put_evaluation_creates_day_and_card_scoped_record(student):
    response = student.put(
        "/api/teams/1/evaluations/35?playCardId=pc-b",
        json={"day": 2, "rating": "YELLOW", "comment": "Access review underway."},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["teamId"] == "1"
    assert data["measureId"] == "35"
    assert data["playCardId"] == "pc-b"
    assert data["day"] == 2
    assert data["rating"] == "YELLOW"
    assert data["comment"] == "Access review underway."

    catalog = student.get("/api/assessor/catalog").get_json()
    saved = next(item for item in catalog["evaluations"] if item["playCardId"] == "pc-b" and item["measureId"] == "35")
    assert saved["rating"] == "YELLOW"


def test_put_evaluation_rejects_invalid_rating(student):
    response = student.put(
        "/api/teams/1/evaluations/35",
        json={"day": 2, "rating": "PURPLE", "comment": "Nope"},
    )
    assert response.status_code == 400
    data = response.get_json()
    assert data["message"] == "Invalid evaluation payload"
    assert data["errors"]["rating"] == "Must be one of: NOT_ASSESSED, GREEN, YELLOW, RED"


def test_put_evaluation_rejects_invalid_day_and_comment_type(student):
    response = student.put(
        "/api/teams/1/evaluations/35",
        json={"day": 0, "rating": "GREEN", "comment": ["bad"]},
    )
    assert response.status_code == 400
    data = response.get_json()
    assert data["message"] == "Invalid evaluation payload"
    assert data["errors"]["day"] == "Must be greater than or equal to 1"
    assert data["errors"]["comment"] == "Must be a string"


def test_put_evaluation_requires_json_object(student):
    response = student.put(
        "/api/teams/1/evaluations/35",
        data='[]',
        content_type='application/json',
    )
    assert response.status_code == 400
    assert response.get_json()["message"] == "Invalid JSON body"


def test_put_evaluation_rejects_non_leaf_node(student):
    response = student.put(
        "/api/teams/1/evaluations/1",
        json={"day": 2, "rating": "GREEN", "comment": "Trying root node"},
    )
    assert response.status_code == 400
    data = response.get_json()
    assert data["message"] == "Measure must be a leaf node"
    assert data["errors"]["measureId"] == "Selected node is not assessable"


def test_assessor_catalog_uses_real_inject_measure_mapping(student, app):
    from models import Team, User
    from extensions import db

    # The app fixture already holds an app context, and test requests share its session,
    # so change the user there (a nested context would leave student1's teams cached as stale).
    user = User.query.filter_by(username="student1").first()
    blue_team_a = Team.query.filter_by(name="Blue Team A").first()
    blue_team_a_id = blue_team_a.id
    user.teams.append(blue_team_a)
    db.session.commit()

    data = student.get("/api/assessor/catalog").get_json()
    cards = {item["id"]: item for item in data["playCards"]}
    assert cards["INJ-001"]["teamId"] == str(blue_team_a_id)
    mapped_codes = {
        measure["code"]
        for measure in data["measures"]
        if measure["id"] in cards["INJ-001"]["measureIds"]
    }
    assert mapped_codes == {"CT2.1.P1", "CT2.2.P1"}


def test_seeded_inject_mapping_exists_for_training_teams(app):
    from models import Inject

    with app.app_context():
        inject = Inject.query.filter_by(code="INJ-001").first()
        assert inject is not None
        assert [node.code for node in inject.measures] == ["CT2.1.P1", "CT2.2.P1"]
