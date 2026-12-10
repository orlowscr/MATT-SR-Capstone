"""Evaluation report export (GET /api/report.csv): content, filters, and team permissions."""
import csv
import io
from datetime import date

import pytest

import queries
from models import Event, Node, Team


def team_id(name):
    return Team.query.filter_by(name=name).one().id


def measure_id(code):
    return Node.query.filter_by(code=code).one().id


def report(client, query=""):
    resp = client.get("/api/report.csv" + query)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    text = resp.get_data(as_text=True)
    assert text.startswith("﻿")  # BOM so Excel reads UTF-8
    return resp, list(csv.DictReader(io.StringIO(text[1:])))


def save(client, team, code, rating, comment="", card="general", day=2):
    resp = client.put(f"/api/teams/{team_id(team)}/evaluations/{measure_id(code)}",
                      json={"day": day, "rating": rating, "comment": comment, "playCardId": card})
    assert resp.status_code == 200, resp.get_json()


def test_report_is_a_csv_download(client):
    resp, rows = report(client)
    assert resp.mimetype == "text/csv"
    assert resp.headers["Cache-Control"] == "no-store"
    disposition = resp.headers["Content-Disposition"]
    assert disposition.startswith('attachment; filename="matt-report_capstone-course_')
    assert disposition.endswith('.csv"')
    assert list(rows[0].keys()) == queries.REPORT_COLUMNS


def test_report_leaves_out_unevaluated_measures(client):
    # Seed data: CAPSTONE_COURSE has CT1.1.P1 green, CT1.1.P5 amber, and ~100 unscored measures.
    _, rows = report(client)
    assert [(r["Team"], r["Measure code"], r["Rating"]) for r in rows] == [
        ("CAPSTONE_COURSE", "CT1.1.P1", "Green (Complete)"),
        ("CAPSTONE_COURSE", "CT1.1.P5", "Yellow (Partial)"),
    ]
    assert rows[0]["Core task"] == "Core Task 1"
    assert rows[0]["Measure"] == "Verify required authority to operate on the network"
    assert rows[0]["Play card"] == "General (no play card)"


def test_report_includes_comments_assessor_and_play_card(login):
    student = login("student1")
    save(student, "CAPSTONE_COURSE", "CT1.1.P1", "RED", "Authority letter missing; café wifi used.",
         card="INJ-002")
    # An unrated item that has a comment is still the assessor's input, so it is kept.
    save(student, "CAPSTONE_COURSE", "CT1.2.E1", "NOT_ASSESSED", "Evidence not provided yet.")
    _, rows = report(student)
    by_code = {(r["Measure code"], r["Play card"]): r for r in rows}

    red = by_code[("CT1.1.P1", "INJ-002 - Unusual outbound traffic")]
    assert red["Rating"] == "Red (Needs improvement)"
    assert red["Comment"] == "Authority letter missing; café wifi used."
    assert red["Assessor"] == "student1"
    assert red["Day"] == "2"
    assert red["Last updated (UTC)"]

    unrated = by_code[("CT1.2.E1", "General (no play card)")]
    assert unrated["Rating"] == "Not assessed"
    assert unrated["Comment"] == "Evidence not provided yet."


def test_report_blank_comment_on_unscored_item_is_left_out(login):
    student = login("student1")
    save(student, "CAPSTONE_COURSE", "CT1.2.E1", "NOT_ASSESSED", "   ")
    _, rows = report(student)
    assert "CT1.2.E1" not in {r["Measure code"] for r in rows}


def test_assessor_report_only_has_their_teams(login):
    lead = login("lead1")
    save(lead, "Blue Team B", "CT3.1.P1", "GREEN", "Team B handled it.", card="INJ-003")
    assessor_a = login("assessor_a")
    _, rows = report(assessor_a)
    assert rows == []  # nothing evaluated yet on Blue Team A, and nothing from other teams

    save(assessor_a, "Blue Team A", "CT2.1.P1", "YELLOW", "Partial triage.", card="INJ-001")
    _, rows = report(assessor_a)
    assert {r["Team"] for r in rows} == {"Blue Team A"}
    assert rows[0]["Comment"] == "Partial triage."


def test_lead_report_covers_every_team(login):
    lead = login("lead1")
    save(lead, "Blue Team A", "CT2.1.P1", "GREEN", card="INJ-001")
    _, rows = report(lead)
    assert {r["Team"] for r in rows} == {"Blue Team A", "CAPSTONE_COURSE"}
    assert [r["Team"] for r in rows] == sorted(r["Team"] for r in rows)  # grouped by team


def test_oc_can_download_report_for_assigned_team(login):
    save(login("lead1"), "Blue Team A", "CT2.1.P1", "GREEN", "Seen by OC.", card="INJ-001")
    _, rows = report(login("oc_a"))
    assert [(r["Team"], r["Comment"]) for r in rows] == [("Blue Team A", "Seen by OC.")]


def test_team_and_day_filters(login):
    lead = login("lead1")
    save(lead, "Blue Team A", "CT2.1.P1", "GREEN", card="INJ-001", day=1)
    save(lead, "Blue Team A", "CT2.2.P1", "RED", card="INJ-001", day=2)

    resp, rows = report(lead, f"?team={team_id('Blue Team A')}")
    assert {r["Team"] for r in rows} == {"Blue Team A"}
    assert len(rows) == 2
    assert "_blue-team-a_" in resp.headers["Content-Disposition"]

    resp, rows = report(lead, f"?team={team_id('Blue Team A')}&day=1")
    assert [r["Measure code"] for r in rows] == ["CT2.1.P1"]
    assert "_day-1_" in resp.headers["Content-Disposition"]

    _, rows = report(lead, "?team=all&day=all")
    assert len(rows) == 4


def test_assessor_cannot_request_another_teams_report(login):
    resp = login("assessor_a").get(f"/api/report.csv?team={team_id('CAPSTONE_COURSE')}")
    assert resp.status_code == 403
    assert resp.get_json() == {"error": "You are not assigned to this team."}


@pytest.mark.parametrize("query, status", [
    ("?team=99999", 404),
    ("?team=abc", 400),
    ("?day=0", 400),
    ("?day=two", 400),
    ("?day=\u00b2", 400),
    ("?team=99999999999999999999", 400),
])
def test_bad_filters_are_rejected(client, query, status):
    resp = client.get("/api/report.csv" + query)
    assert resp.status_code == status
    assert "error" in resp.get_json()


def test_report_requires_sign_in(anon):
    resp = anon.get("/api/report.csv")
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Sign in required."}


def test_formula_like_comments_are_neutralized(login):
    student = login("student1")
    save(student, "CAPSTONE_COURSE", "CT1.1.P1", "GREEN", '=HYPERLINK("http://example.com","x")')
    _, rows = report(student)
    comment = next(r["Comment"] for r in rows if r["Measure code"] == "CT1.1.P1")
    assert comment == '\'=HYPERLINK("http://example.com","x")'


def test_assessment_page_offers_report_for_own_teams_only(login):
    html = login("assessor_a").get("/assessment").get_data(as_text=True)
    assert "Download report (CSV)" in html
    assert f'<option value="{team_id("Blue Team A")}">Blue Team A</option>' in html
    assert "CAPSTONE_COURSE</option>" not in html
    assert '<option value="2">Day 2</option>' in html


def test_report_filename(app):
    event = Event.query.first()
    team = Team.query.filter_by(name="Blue Team A").one()
    assert queries.report_filename(event, team, 2, date(2026, 12, 10)) == \
        "matt-report_capstone-course_blue-team-a_day-2_2026-12-10.csv"
    assert queries.report_filename(None) == "matt-report_no-event.csv"
