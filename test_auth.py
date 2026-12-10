"""Logins and permissions: one test per rule.

Demo accounts (seed_data.DEMO_USERS): student1 -> CAPSTONE_COURSE, assessor_a -> Blue Team A,
assessor_b -> Blue Team B, oc_a (observer/controller) -> Blue Team A, lead1 and admin1 -> all teams.
"""
import pytest

from auth import can_edit_team, can_view_team, require_role, set_password, check_password
from conftest import TEST_PASSWORD
from extensions import db
from models import Evaluation, Node, Team, User

ALL_TEAMS = {"CAPSTONE_COURSE", "Blue Team A", "Blue Team B"}
DATA_ENDPOINTS = ["/api/tasks", "/api/injects", "/api/assessment", "/api/teams", "/api/me",
                  "/api/teams/1/evaluations"]
PAGES = ["/", "/assessment", "/task-wheel", "/opfor"]


def team(name):
    return Team.query.filter_by(name=name).one()


def user(username):
    return User.query.filter_by(username=username).one()


# ---------- signing in and out ----------

@pytest.mark.parametrize("path", DATA_ENDPOINTS)
def test_api_requires_sign_in(anon, path):
    resp = anon.get(path)
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Sign in required."}


@pytest.mark.parametrize("path", PAGES)
def test_pages_redirect_to_login(anon, path):
    resp = anon.get(path)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_login_page_loads(anon):
    assert anon.get("/login").status_code == 200


def test_login_returns_user(anon):
    resp = anon.post("/api/login", json={"username": "assessor_a", "password": TEST_PASSWORD})
    assert resp.status_code == 200
    assert resp.get_json()["username"] == "assessor_a"


@pytest.mark.parametrize("username,password", [
    ("assessor_a", "wrong-password"),
    ("nobody", TEST_PASSWORD),
    ("assessor_a", ""),
])
def test_bad_login_is_rejected_with_same_message(anon, username, password):
    resp = anon.post("/api/login", json={"username": username, "password": password})
    assert resp.status_code == 401
    # Same message for a wrong username and a wrong password, so it doesn't reveal which accounts exist.
    assert resp.get_json() == {"error": "Wrong username or password."}
    assert anon.get("/api/me").status_code == 401


def test_login_requires_json(anon):
    # A cross-site HTML form can't send JSON, so this blocks login CSRF on the API.
    resp = anon.post("/api/login", data={"username": "lead1", "password": TEST_PASSWORD})
    assert resp.status_code == 415


def test_disabled_user_cannot_sign_in(app, anon):
    user("assessor_a").is_active = False
    db.session.commit()
    resp = anon.post("/api/login", json={"username": "assessor_a", "password": TEST_PASSWORD})
    assert resp.status_code == 401


def test_disabled_user_is_signed_out_of_existing_session(app, login):
    client = login("assessor_a")
    user("assessor_a").is_active = False
    db.session.commit()
    assert client.get("/api/me").status_code == 401


def test_user_without_password_cannot_sign_in(app, anon):
    db.session.add(User(username="nopass", role="lead"))
    db.session.commit()
    resp = anon.post("/api/login", json={"username": "nopass", "password": ""})
    assert resp.status_code == 401


def test_logout_ends_session(login):
    client = login("lead1")
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_html_login_form_and_sign_out(anon):
    resp = anon.post("/login", data={"username": "lead1", "password": TEST_PASSWORD, "next": "/opfor"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/opfor")
    assert anon.get("/").status_code == 200
    anon.post("/logout")
    assert anon.get("/").status_code == 302


def test_html_login_form_rejects_bad_password(anon):
    resp = anon.post("/login", data={"username": "lead1", "password": "nope"})
    assert resp.status_code == 401
    assert b"Wrong username or password." in resp.data


@pytest.mark.parametrize("evil", ["//evil.example", "https://evil.example", "/\\evil.example"])
def test_login_redirect_stays_on_site(anon, evil):
    resp = anon.post("/login", data={"username": "lead1", "password": TEST_PASSWORD, "next": evil})
    assert resp.headers["Location"] in ("/", "http://localhost/")


def test_session_cookie_is_httponly_and_samesite(anon):
    resp = anon.post("/api/login", json={"username": "lead1", "password": TEST_PASSWORD})
    cookie = resp.headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


# ---------- passwords ----------

def test_passwords_are_hashed_not_stored(app):
    u = user("lead1")
    assert TEST_PASSWORD not in u.password_hash
    assert check_password(u, TEST_PASSWORD)
    assert not check_password(u, TEST_PASSWORD + "x")


def test_short_password_rejected(app):
    with pytest.raises(ValueError):
        set_password(user("lead1"), "short")


# ---------- /api/me for each role ----------

@pytest.mark.parametrize("username,role,teams,sees_all,can_edit", [
    ("student1", "assessor", ["CAPSTONE_COURSE"], False, True),
    ("assessor_a", "assessor", ["Blue Team A"], False, True),
    ("oc_a", "oc", ["Blue Team A"], False, False),
    ("lead1", "lead", [], True, True),
    ("admin1", "admin", [], True, True),
])
def test_me_reports_role_and_teams(login, username, role, teams, sees_all, can_edit):
    me = login(username).get("/api/me").get_json()
    assert me["role"] == role
    assert [t["name"] for t in me["teams"]] == teams
    assert me["seesAllTeams"] is sees_all
    assert me["canEdit"] is can_edit


# ---------- team limits ----------

@pytest.mark.parametrize("username,expected", [
    ("assessor_a", {"Blue Team A"}),
    ("assessor_b", {"Blue Team B"}),
    ("oc_a", {"Blue Team A"}),
    ("lead1", ALL_TEAMS),
    ("admin1", ALL_TEAMS),
])
def test_team_list_is_limited_to_assigned_teams(login, username, expected):
    teams = login(username).get("/api/teams").get_json()
    assert {t["name"] for t in teams} == expected


def test_assessor_sees_only_own_team_injects(login):
    injects = login("assessor_a").get("/api/injects").get_json()
    assert {i["team"] for i in injects} == {"Blue Team A"}
    assert {i["id"] for i in injects} == {"INJ-001", "INJ-002"}


def test_lead_sees_all_injects(login):
    assert len(login("lead1").get("/api/injects").get_json()) == 5


def test_assessor_cannot_filter_to_another_team(login):
    resp = login("assessor_a").get("/api/injects?team=Blue Team B")
    assert resp.status_code == 403


def test_unknown_team_is_404_not_500(login):
    # The original MATT returns HTTP 500 here.
    assert login("lead1").get("/api/injects?team=No Such Team").status_code == 404
    assert login("lead1").get("/api/teams/9999/evaluations").status_code == 404


def test_team_evaluations_scoped(app, login):
    own, other = team("CAPSTONE_COURSE").id, team("Blue Team A").id
    student = login("student1")
    resp = student.get(f"/api/teams/{own}/evaluations")
    assert resp.status_code == 200 and len(resp.get_json()) > 0
    assert student.get(f"/api/teams/{other}/evaluations").status_code == 403
    assert login("lead1").get(f"/api/teams/{other}/evaluations").status_code == 200


def test_assessment_counts_limited_to_own_teams(app, login):
    # Give Blue Team B one evaluation so two teams have data.
    node = Node.query.filter_by(code="CT1.1.P1").one()
    db.session.add(Evaluation(node_id=node.id, team_id=team("Blue Team B").id, rating="red"))
    db.session.commit()
    assert {t["name"] for t in login("lead1").get("/api/assessment").get_json()} == {
        "CAPSTONE_COURSE", "Blue Team B"}
    assert [t["name"] for t in login("assessor_b").get("/api/assessment").get_json()] == ["Blue Team B"]
    assert login("assessor_a").get("/api/assessment").get_json() == []


def test_assessment_page_shows_only_own_team(app, login):
    page = login("assessor_a").get("/assessment").data
    assert b"CAPSTONE_COURSE" not in page
    page = login("student1").get("/assessment").data
    assert b"CAPSTONE_COURSE" in page


def test_opfor_team_dropdown_limited(login):
    page = login("assessor_a").get("/opfor").data
    assert b"<option>Blue Team A</option>" in page
    assert b"<option>Blue Team B</option>" not in page


def test_removing_team_assignment_takes_effect_immediately(app, login):
    client = login("assessor_a")
    user("assessor_a").teams.clear()
    db.session.commit()
    assert client.get("/api/teams").get_json() == []


# ---------- edit rights (for the upcoming evaluation save endpoint) ----------

@pytest.mark.parametrize("username,team_name,view,edit", [
    ("assessor_a", "Blue Team A", True, True),
    ("assessor_a", "Blue Team B", False, False),
    ("oc_a", "Blue Team A", True, False),       # observers are read-only
    ("oc_a", "Blue Team B", False, False),
    ("lead1", "Blue Team B", True, True),
    ("admin1", "CAPSTONE_COURSE", True, True),
])
def test_view_and_edit_rules(app, username, team_name, view, edit):
    u, t = user(username), team(team_name)
    assert can_view_team(u, t) is view
    assert can_edit_team(u, t) is edit


# ---------- require_role ----------

def test_require_role_decorator(app, anon, login):
    @app.get("/api/test-admin-only")
    @require_role("admin")
    def admin_only():
        return {"ok": True}

    assert anon.get("/api/test-admin-only").status_code == 401
    assert login("lead1").get("/api/test-admin-only").status_code == 403
    assert login("admin1").get("/api/test-admin-only").status_code == 200


def test_require_role_rejects_unknown_role():
    with pytest.raises(ValueError):
        require_role("superuser")


# ---------- evaluation save + assessor catalog (merged from main) ----------

SAVE_BODY = {"day": 2, "rating": "GREEN", "comment": "ok"}


def _leaf_measure_id(app):
    from models import Node
    return next(n.id for n in Node.query.all() if not n.children)


def test_save_and_catalog_need_sign_in(anon, app):
    assert anon.get("/api/assessor/catalog").status_code == 401
    assert anon.put(f"/api/teams/1/evaluations/{_leaf_measure_id(app)}", json=SAVE_BODY).status_code == 401


def test_oc_cannot_save_evaluations(login, app):
    team_a = Team.query.filter_by(name="Blue Team A").first()
    resp = login("oc_a").put(f"/api/teams/{team_a.id}/evaluations/{_leaf_measure_id(app)}", json=SAVE_BODY)
    assert resp.status_code == 403


def test_assessor_saves_only_on_own_team(login, app):
    team_a = Team.query.filter_by(name="Blue Team A").first()
    team_b = Team.query.filter_by(name="Blue Team B").first()
    client = login("assessor_a")
    measure = _leaf_measure_id(app)
    assert client.put(f"/api/teams/{team_b.id}/evaluations/{measure}", json=SAVE_BODY).status_code == 403
    assert client.put(f"/api/teams/{team_a.id}/evaluations/{measure}", json=SAVE_BODY).status_code == 200
    assert client.put(f"/api/teams/9999/evaluations/{measure}", json=SAVE_BODY).status_code == 404


def test_catalog_lists_only_signed_in_users_teams(login):
    data = login("assessor_b").get("/api/assessor/catalog").get_json()
    assert data["me"]["username"] == "assessor_b"
    assert [t["name"] for t in data["teams"]] == ["Blue Team B"]


def test_seed_users_sets_password_on_old_demo_user_without_one(app):
    from seed import seed_users
    from models import Event
    user = User.query.filter_by(username="student1").first()
    user.password_hash = None
    db.session.commit()
    added = seed_users(Event.query.first(), password="another-pass-123")
    assert "student1 (password set)" in added
    assert check_password(user, "another-pass-123")
    # A password that is already set is never overwritten.
    seed_users(Event.query.first(), password="third-pass-1234")
    assert check_password(user, "another-pass-123")
