"""Read-side helpers that shape database rows into the JSON the frontend already expects."""
import csv
import io
import re

from extensions import db
from models import Event, Evaluation, Inject, Node, Team, User

RATINGS = ["green", "blue", "red", "amber", "unscored"]
RATING_ALIASES = {
    "not_assessed": "unscored",
    "yellow": "amber",
}
ALLOWED_ROLE_NAMES = {"assessor", "lead", "admin"}


class ApiError(Exception):
    def __init__(self, message, status_code=400, details=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def current_event():
    """The single active event (the app only handles one for now)."""
    return Event.query.order_by(Event.id).first()


def event_context(username):
    event = current_event()
    if event is None:  # empty database: run `flask seed`
        return {"name": "No event (run: flask seed)", "day": 1, "classification": "UNCLASSIFIED", "user": username}
    return {"name": event.name, "day": event.day, "classification": event.classification, "user": username}


def visible_teams(event, team_ids=None):
    """Teams in this event, limited to team_ids unless it is None (= all teams)."""
    if event is None:
        return []
    query = Team.query.filter(Team.event_id == event.id)
    if team_ids is not None:
        query = query.filter(Team.id.in_(team_ids))
    return query.order_by(Team.name).all()


def team_evaluations(team):
    """Every evaluation for one team, with the measure code and the assessor's comment."""
    evals = (Evaluation.query.join(Node, Evaluation.node_id == Node.id)
             .filter(Evaluation.team_id == team.id).order_by(Node.code).all())
    return [{"id": e.id, "measure": e.node.code, "measureName": e.node.name, "status": e.status,
             "rating": e.rating, "comment": e.comment,
             "updatedAt": e.updated_at.isoformat() if e.updated_at else None} for e in evals]


def task_tree(event):
    """Nested tasks, same shape as the old TASKS list. One query, tree built in Python."""
    if event is None:
        return []
    nodes = Node.query.filter_by(event_id=event.id).order_by(Node.position).all()
    items = {n.id: {"id": n.code, "name": n.name, "status": n.status} for n in nodes}
    roots = []
    for n in nodes:
        item = items[n.id]
        if n.parent_id is None:
            roots.append(item)
        else:
            items[n.parent_id].setdefault("children", []).append(item)
    return roots


def core_task_names(event):
    if event is None:
        return []
    roots = Node.query.filter_by(event_id=event.id, parent_id=None).order_by(Node.position).all()
    return [n.name for n in roots]


def assessment_data(event, team_ids=None):
    """Per team, per category: [green, blue, red, amber, unscored] counts, computed from evaluations.

    Only teams that have at least one evaluation are returned. team_ids limits the result to those
    teams (None = every team); callers pass auth.visible_team_ids(current_user).
    """
    if event is None:
        return []
    nodes = Node.query.filter_by(event_id=event.id).order_by(Node.position).all()
    by_id = {n.id: n for n in nodes}

    def top_name(node):
        while node.parent_id is not None:
            node = by_id[node.parent_id]
        return node.name

    core_names = core_task_names(event)
    evals = (Evaluation.query.join(Node, Evaluation.node_id == Node.id)
             .filter(Node.event_id == event.id))
    if team_ids is not None:
        evals = evals.filter(Evaluation.team_id.in_(team_ids))
    evals = evals.all()

    per_team = {}
    for ev in evals:
        counts = per_team.setdefault(ev.team_id, {})
        row = counts.setdefault(top_name(by_id[ev.node_id]), [0] * len(RATINGS))
        rating = ev.rating if ev.rating in RATINGS else "unscored"
        row[RATINGS.index(rating)] += 1

    result = []
    for team in Team.query.filter(Team.id.in_(per_team.keys())).order_by(Team.name).all():
        categories = {name: per_team[team.id].get(name, [0] * len(RATINGS)) for name in core_names}
        result.append({"name": team.name, "categories": categories})
    return result


def inject_list(event, inject_type="all", day="all", team="all", team_ids=None):
    """Filtered injects, same fields and filter behavior as the old /api/injects.

    team_ids limits the result to those teams (None = every team).
    """
    if event is None:
        return []
    if day != "all" and not str(day).isdigit():
        return []
    query = Inject.query.join(Team, Inject.team_id == Team.id).filter(Inject.event_id == event.id)
    if inject_type != "all":
        query = query.filter(db.func.lower(Inject.inject_type) == inject_type)
    if day != "all":
        query = query.filter(Inject.day == int(day))
    if team != "all":
        query = query.filter(Team.name == team)
    if team_ids is not None:
        query = query.filter(Inject.team_id.in_(team_ids))
    return [
        {"id": i.code, "title": i.title, "type": i.inject_type, "day": i.day, "team": i.team.name,
         "status": i.status, "priority": i.priority, "description": i.description}
        for i in query.order_by(Inject.code).all()
    ]


def current_user(username):
    if not username:
        return None
    return User.query.filter_by(username=username).first()


def normalize_role(role):
    value = str(role or "").strip().lower()
    return value if value in ALLOWED_ROLE_NAMES else "assessor"


def evaluation_to_api(item):
    return {
        "id": str(item.id),
        "teamId": str(item.team_id),
        "measureId": str(item.node_id),
        "playCardId": item.play_card,
        "day": item.day,
        "rating": item.rating.upper().replace("AMBER", "YELLOW").replace("UNSCORED", "NOT_ASSESSED"),
        "comment": item.comment or "",
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def parse_int_field(value, field_name):
    if isinstance(value, bool):
        raise ApiError(f"Invalid {field_name}", 400, {field_name: "Must be an integer"})
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ApiError(f"Invalid {field_name}", 400, {field_name: "Must be an integer"})


def parse_evaluation_payload(payload, default_day):
    if not isinstance(payload, dict):
        raise ApiError("Invalid JSON body", 400)

    errors = {}
    day_raw = payload.get("day", default_day)
    try:
        day = parse_int_field(day_raw, "day")
        if day < 1:
            errors["day"] = "Must be greater than or equal to 1"
    except ApiError as exc:
        errors.update(exc.details)
        day = default_day

    rating_raw = str(payload.get("rating", "")).strip().lower()
    normalized_rating = RATING_ALIASES.get(rating_raw, rating_raw)
    if normalized_rating not in RATINGS:
        errors["rating"] = "Must be one of: NOT_ASSESSED, GREEN, YELLOW, RED"

    play_card = str(payload.get("playCardId", payload.get("play_card", "general"))).strip() or "general"
    if len(play_card) > 120:
        errors["playCardId"] = "Must be 120 characters or fewer"

    comment = payload.get("comment", "")
    if comment is None:
        comment = ""
    if not isinstance(comment, str):
        errors["comment"] = "Must be a string"
        comment = ""
    comment = comment.strip()
    if len(comment) > 2000:
        errors["comment"] = "Must be 2000 characters or fewer"

    if errors:
        raise ApiError("Invalid evaluation payload", 400, errors)

    return {
        "day": day,
        "rating": normalized_rating,
        "play_card_id": play_card,
        "comment": comment,
    }


def allowed_teams_for_user(user, event=None):
    if user is None:
        return []
    if user.role in {"lead", "admin"}:
        query = Team.query
        if event is not None:
            query = query.filter_by(event_id=event.id)
        return query.order_by(Team.name).all()
    return sorted(user.teams, key=lambda t: t.name)


def assessor_catalog(event, username):
    """Authorized assessor-facing dataset shaped for the Angular prototype's real API replacement."""
    if event is None:
        return None

    user = current_user(username)
    teams = allowed_teams_for_user(user, event)
    team_ids = {team.id for team in teams}
    roots = Node.query.filter_by(event_id=event.id, parent_id=None).order_by(Node.position).all()
    tasks = Node.query.filter_by(event_id=event.id).order_by(Node.position).all()
    leaves = [node for node in tasks if not node.children]
    injects = Inject.query.filter_by(event_id=event.id).order_by(Inject.day, Inject.code).all()
    play_cards = []
    for inject in injects:
        if inject.team_id not in team_ids and user is not None and user.role not in {"lead", "admin"}:
            continue
        play_cards.append({
            "id": inject.code,
            "title": inject.title,
            "day": inject.day,
            "teamId": str(inject.team_id),
            "measureIds": [str(node.id) for node in inject.measures],
        })

    evaluations = (
        Evaluation.query.join(Team, Evaluation.team_id == Team.id)
        .filter(Team.event_id == event.id)
        .filter(Evaluation.team_id.in_(team_ids) if team_ids else db.false())
        .order_by(Evaluation.updated_at.desc())
        .all()
    ) if team_ids else []

    return {
        "exercise": {
            "id": str(event.id),
            "name": event.name,
            "dayCount": max([event.day, *[card["day"] for card in play_cards]], default=event.day),
            "currentDay": event.day,
        },
        "me": {
            "username": user.username if user else username,
            "role": normalize_role(user.role if user else "assessor").upper(),
        },
        "teams": [{"id": str(team.id), "name": team.name} for team in teams],
        "coreTasks": [
            {
                "id": str(root.id),
                "name": root.name,
                "tasks": [
                    {
                        "id": str(child.id),
                        "code": child.code,
                        "title": child.name,
                        "coreTaskId": str(root.id),
                    }
                    for child in sorted(root.children, key=lambda item: item.position)
                ],
            }
            for root in roots
        ],
        "measures": [
            {
                "id": str(node.id),
                "code": node.code,
                "title": node.name,
                "guidance": node.guidance or node.name,
                "taskId": str(node.parent_id) if node.parent_id is not None else None,
            }
            for node in leaves
        ],
        "playCards": play_cards,
        "evaluations": [evaluation_to_api(item) for item in evaluations],
    }


def save_assessment(event, username, team_id, measure_id, play_card_id, day, rating, comment):
    if event is None:
        raise ApiError("No active event", 404)

    user = current_user(username)
    if user is None:
        raise ApiError("Unknown user", 404)

    team = Team.query.filter_by(id=team_id, event_id=event.id).first()
    if team is None:
        raise ApiError("Unknown team", 404)

    if normalize_role(user.role) not in {"lead", "admin"} and all(allowed.id != team.id for allowed in allowed_teams_for_user(user, event)):
        raise ApiError("Team not assigned", 403)

    node = Node.query.filter_by(id=measure_id, event_id=event.id).first()
    if node is None:
        raise ApiError("Unknown measure", 404)
    if node.children:
        raise ApiError("Measure must be a leaf node", 400, {"measureId": "Selected node is not assessable"})

    if rating not in RATINGS:
        raise ApiError("Invalid rating", 400, {"rating": "Must be one of: NOT_ASSESSED, GREEN, YELLOW, RED"})

    if day < 1:
        raise ApiError("Invalid day", 400, {"day": "Must be greater than or equal to 1"})

    play_card = str(play_card_id).strip() or "general"
    record = Evaluation.query.filter_by(node_id=node.id, team_id=team.id, play_card=play_card, day=day).first()
    if record is None:
        record = Evaluation(node_id=node.id, team_id=team.id, play_card=play_card, day=day)
        db.session.add(record)

    record.rating = rating
    record.comment = comment
    record.status = "complete" if rating != "unscored" else "not-started"
    record.updated_by_id = user.id
    db.session.commit()
    return record


# ---------- evaluation report (CSV export) ----------

REPORT_COLUMNS = ["Team", "Day", "Play card", "Core task", "Measure code", "Measure",
                  "Rating", "Comment", "Assessor", "Last updated (UTC)"]
# Same wording as the assessor screen, so the report reads the way assessors entered it.
REPORT_RATING_LABELS = {
    "green": "Green (Complete)",
    "amber": "Yellow (Partial)",
    "red": "Red (Needs improvement)",
    "blue": "Blue",
    "unscored": "Not assessed",
}
# Spreadsheet apps run cells that start with these as formulas ("CSV injection"), and a
# comment is free text typed by an assessor, so such cells get a leading apostrophe.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def evaluation_report(event, team_ids=None, team_id=None, day=None):
    """One row per evaluated measure, with the assessor's comment, for the report export.

    Unevaluated items (no rating and no comment) are left out. team_ids limits the rows to the
    teams the user may see (None = every team); team_id and day narrow the report further.
    """
    if event is None:
        return []
    nodes = {n.id: n for n in Node.query.filter_by(event_id=event.id).all()}

    def core_task(node):
        while node.parent_id is not None:
            node = nodes[node.parent_id]
        return node.name

    has_comment = db.func.length(db.func.trim(db.func.coalesce(Evaluation.comment, ""))) > 0
    query = (Evaluation.query
             .join(Node, Evaluation.node_id == Node.id)
             .join(Team, Evaluation.team_id == Team.id)
             .filter(Node.event_id == event.id)
             .filter(db.or_(Evaluation.rating != "unscored", has_comment)))
    if team_ids is not None:
        query = query.filter(Evaluation.team_id.in_(team_ids))
    if team_id is not None:
        query = query.filter(Evaluation.team_id == team_id)
    if day is not None:
        query = query.filter(Evaluation.day == day)
    evals = query.order_by(Team.name, Evaluation.day, Evaluation.play_card, Node.code).all()

    card_titles = {i.code: i.title for i in Inject.query.filter_by(event_id=event.id)}
    user_ids = {e.updated_by_id for e in evals if e.updated_by_id is not None}
    usernames = {u.id: u.username for u in User.query.filter(User.id.in_(user_ids))} if user_ids else {}

    def card_label(code):
        if code == "general":
            return "General (no play card)"
        title = card_titles.get(code)
        return f"{code} - {title}" if title else code

    return [{
        "Team": e.team.name,
        "Day": e.day,
        "Play card": card_label(e.play_card),
        "Core task": core_task(nodes[e.node_id]),
        "Measure code": e.node.code,
        "Measure": e.node.name,
        "Rating": REPORT_RATING_LABELS.get(e.rating, e.rating),
        "Comment": (e.comment or "").strip(),
        "Assessor": usernames.get(e.updated_by_id, ""),
        "Last updated (UTC)": e.updated_at.strftime("%Y-%m-%d %H:%M") if e.updated_at else "",
    } for e in evals]


def _safe_cell(value):
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def report_csv(rows):
    """CSV text for evaluation_report() rows. Starts with a UTF-8 BOM so Excel shows accents correctly."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=REPORT_COLUMNS)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _safe_cell(value) for key, value in row.items()})
    return "\ufeff" + out.getvalue()


def report_filename(event, team=None, day=None, today=None):
    """e.g. matt-report_capstone-course_blue-team-a_day-2_2026-12-10.csv"""
    def slug(text):
        return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "x"

    parts = ["matt-report", slug(event.name if event else "no-event")]
    if team is not None:
        parts.append(slug(team.name))
    if day is not None:
        parts.append(f"day-{day}")
    if today is not None:
        parts.append(today.isoformat())
    return "_".join(parts) + ".csv"
