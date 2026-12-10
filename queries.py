"""Read-side helpers that shape database rows into the JSON the frontend already expects."""
from extensions import db
from models import Event, Evaluation, Inject, Node, Team

RATINGS = ["green", "blue", "red", "amber", "unscored"]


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
