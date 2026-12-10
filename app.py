"""MATT-inspired training dashboard prototype. Not affiliated with the original MATT product."""
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

import queries
from config import Config
from extensions import db, migrate
from seed import register_cli


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    migrate.init_app(app, db)
    CORS(app, resources={r"/api/*": {"origins": ["http://localhost:4200", "http://127.0.0.1:4200"]}})
    register_cli(app)

    @app.context_processor
    def inject_globals():
        return {"event": queries.event_context(app.config["DEMO_USER"])}

    @app.get("/")
    def home():
        return render_template("home.html", active="home")

    @app.get("/assessment")
    def assessment():
        event = queries.current_event()
        return render_template("assessment.html", active="assessment",
                               teams=queries.assessment_data(event),
                               core_tasks=queries.core_task_names(event))

    @app.get("/task-wheel")
    def task_wheel():
        return render_template("wheel.html", active="wheel")

    @app.get("/opfor")
    def opfor():
        return render_template("opfor.html", active="opfor")

    @app.get("/api/tasks")
    def api_tasks():
        return jsonify(queries.task_tree(queries.current_event()))

    @app.get("/api/injects")
    def api_injects():
        return jsonify(queries.inject_list(
            queries.current_event(),
            inject_type=request.args.get("type", "all").lower(),
            day=request.args.get("day", "all"),
            team=request.args.get("team", "all"),
        ))

    @app.get("/api/assessment")
    def api_assessment():
        return jsonify(queries.assessment_data(queries.current_event()))

    @app.get("/api/me")
    def api_me():
        event = queries.current_event()
        if event is None:
            return jsonify({"message": "No active event"}), 404
        catalog = queries.assessor_catalog(event, app.config["DEMO_USER"])
        if catalog is None:
            return jsonify({"message": "No active event"}), 404
        return jsonify(catalog["me"])

    @app.get("/api/assessor/catalog")
    def api_assessor_catalog():
        event = queries.current_event()
        catalog = queries.assessor_catalog(event, app.config["DEMO_USER"])
        if catalog is None:
            return jsonify({"message": "No active event"}), 404
        return jsonify(catalog)

    @app.put("/api/teams/<int:team_id>/evaluations/<int:measure_id>")
    def api_save_evaluation(team_id, measure_id):
        event = queries.current_event()
        body = request.get_json(silent=True)
        try:
            payload = queries.parse_evaluation_payload(body, event.day if event else 1)
            record = queries.save_assessment(
                event=event,
                username=app.config["DEMO_USER"],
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
