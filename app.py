"""MATT-inspired training dashboard prototype. Not affiliated with the original MATT product."""
from datetime import date

from flask import Flask, Response, abort, jsonify, render_template, request
from flask_cors import CORS
from flask_login import current_user, login_required

import queries
from auth import get_team_or_abort, register_auth, visible_team_ids
from config import Config
from extensions import db, migrate
from models import Team
from seed import register_cli


def _is_small_int(text):
    """Plain ASCII digits that fit a database integer ("²" passes isdigit() but breaks int())."""
    return text.isascii() and text.isdigit() and len(text) <= 9


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    migrate.init_app(app, db)
    register_auth(app)
    CORS(app, resources={r"/api/*": {"origins": ["http://localhost:4200", "http://127.0.0.1:4200"]}})
    register_cli(app)

    @app.context_processor
    def inject_globals():
        username = current_user.username if current_user.is_authenticated else None
        return {"event": queries.event_context(username)}

    # ---------- pages (all require sign-in) ----------

    @app.get("/")
    @login_required
    def home():
        return render_template("home.html", active="home")

    @app.get("/assessment")
    @login_required
    def assessment():
        event = queries.current_event()
        team_ids = visible_team_ids(current_user)
        return render_template("assessment.html", active="assessment",
                               teams=queries.assessment_data(event, team_ids),
                               core_tasks=queries.core_task_names(event),
                               report_teams=queries.visible_teams(event, team_ids),
                               report_days=range(1, (event.day if event else 1) + 1))

    @app.get("/task-wheel")
    @login_required
    def task_wheel():
        return render_template("wheel.html", active="wheel")

    @app.get("/opfor")
    @login_required
    def opfor():
        teams = queries.visible_teams(queries.current_event(), visible_team_ids(current_user))
        return render_template("opfor.html", active="opfor", teams=[t.name for t in teams])

    # ---------- JSON API (all require sign-in; team data is limited to the user's teams) ----------

    @app.get("/api/tasks")
    @login_required
    def api_tasks():
        # The task hierarchy is the same for every team, so any signed-in user may read it.
        return jsonify(queries.task_tree(queries.current_event()))

    @app.get("/api/injects")
    @login_required
    def api_injects():
        event = queries.current_event()
        team = request.args.get("team", "all")
        if team != "all" and event is not None:
            found = Team.query.filter_by(event_id=event.id, name=team).first()
            if found is None:
                abort(404, description="Team not found.")
            get_team_or_abort(found.id)  # 403 if not assigned
        return jsonify(queries.inject_list(
            event,
            inject_type=request.args.get("type", "all").lower(),
            day=request.args.get("day", "all"),
            team=team,
            team_ids=visible_team_ids(current_user),
        ))

    @app.get("/api/assessment")
    @login_required
    def api_assessment():
        return jsonify(queries.assessment_data(queries.current_event(), visible_team_ids(current_user)))

    @app.get("/api/teams")
    @login_required
    def api_teams():
        teams = queries.visible_teams(queries.current_event(), visible_team_ids(current_user))
        return jsonify([{"id": t.id, "name": t.name} for t in teams])

    @app.get("/api/teams/<int:team_id>/evaluations")
    @login_required
    def api_team_evaluations(team_id):
        team = get_team_or_abort(team_id)
        return jsonify(queries.team_evaluations(team))

    @app.get("/api/assessor/catalog")
    @login_required
    def api_assessor_catalog():
        event = queries.current_event()
        catalog = queries.assessor_catalog(event, current_user.username)
        if catalog is None:
            return jsonify({"message": "No active event"}), 404
        return jsonify(catalog)

    @app.get("/api/report.csv")
    @login_required
    def api_report_csv():
        """Evaluation report: evaluated measures with comments, limited to the user's teams.

        Optional filters: ?team=<team id>&day=<day>. Leave either out (or send "all") for everything.
        """
        event = queries.current_event()
        team = None
        team_arg = request.args.get("team", "all").strip()
        if team_arg not in ("", "all"):
            if not _is_small_int(team_arg):
                return jsonify(error="team must be a team id."), 400
            team = get_team_or_abort(int(team_arg))  # 404 unknown, 403 not assigned
        day = None
        day_arg = request.args.get("day", "all").strip()
        if day_arg not in ("", "all"):
            if not _is_small_int(day_arg) or int(day_arg) < 1:
                return jsonify(error="day must be a whole number of 1 or more."), 400
            day = int(day_arg)

        rows = queries.evaluation_report(event, visible_team_ids(current_user),
                                         team.id if team else None, day)
        filename = queries.report_filename(event, team, day, date.today())
        return Response(queries.report_csv(rows), mimetype="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                 "Cache-Control": "no-store"})

    @app.put("/api/teams/<int:team_id>/evaluations/<int:measure_id>")
    @login_required
    def api_save_evaluation(team_id, measure_id):
        # 404 for unknown teams, 403 for teams this user can't edit (other teams, or OCs).
        get_team_or_abort(team_id, edit=True)
        event = queries.current_event()
        body = request.get_json(silent=True)
        try:
            payload = queries.parse_evaluation_payload(body, event.day if event else 1)
            record = queries.save_assessment(
                event=event,
                username=current_user.username,
                team_id=team_id,
                measure_id=measure_id,
                play_card_id=request.args.get("playCardId", payload["play_card_id"]),
                day=payload["day"],
                rating=payload["rating"],
                comment=payload["comment"],
            )
            return jsonify(queries.evaluation_to_api(record))
        except queries.ApiError as exc:
            response = {"message": exc.message}
            if exc.details:
                response["errors"] = exc.details
            return jsonify(response), exc.status_code

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
