"""Fill the database with synthetic demo data. Run with: flask seed  (add --reset to wipe first).

Also: flask seed-users (add missing demo accounts to an already-seeded database),
      flask create-user, flask set-password.
"""
import os

import click

from extensions import db
from auth import ROLES, set_password
from models import Evaluation, Event, Inject, Node, Team, User, assessor_teams
import seed_data

# Old wheel status -> (evaluation workflow status, rating)
_STATUS_TO_EVAL = {
    "complete": ("complete", "green"),
    "in-progress": ("in-progress", "amber"),
    "unscored": ("not-started", "unscored"),
}


def _clear_all():
    """Delete every row (children before parents). Keeps the tables and migration history."""
    db.session.execute(assessor_teams.delete())
    for model in (Evaluation, Inject, Node, User, Team, Event):
        db.session.query(model).delete()
    db.session.commit()


def _add_nodes(event, items, parent=None, depth=0, leaves=None):
    labels = ["core_task", "task_group", "checkpoint"]
    for position, item in enumerate(items):
        node = Node(
            event_id=event.id, parent=parent, code=item["id"], name=item["name"],
            node_type=labels[min(depth, len(labels) - 1)], status=item["status"], position=position,
        )
        db.session.add(node)
        children = item.get("children")
        if children:
            _add_nodes(event, children, node, depth + 1, leaves)
        elif leaves is not None:
            leaves.append((node, item["status"]))


def seed_users(event, password=None):
    """Add any demo accounts that don't exist yet. Returns the usernames added.

    With no password (argument or DEMO_PASSWORD), accounts are created but can't sign in
    until `flask set-password` is run.
    """
    password = password or os.environ.get("DEMO_PASSWORD") or None
    teams = {t.name: t for t in Team.query.filter_by(event_id=event.id)}
    added = []
    for spec in seed_data.DEMO_USERS:
        existing = User.query.filter_by(username=spec["username"]).first()
        if existing is not None:
            # Databases seeded before logins existed have demo users with no password
            # (e.g. student1). Give those the demo password so they can sign in; never
            # overwrite a password someone already set.
            if password and not existing.password_hash:
                set_password(existing, password)
                added.append(existing.username + " (password set)")
            continue
        user = User(username=spec["username"], role=spec["role"])
        user.teams.extend(teams[name] for name in spec["teams"] if name in teams)
        if password:
            set_password(user, password)
        db.session.add(user)
        added.append(user.username)
    db.session.commit()
    return added


def seed_database(reset=False, demo_password=None):
    """Returns True if data was written, False if the database already had data."""
    if Event.query.first() is not None:
        if not reset:
            return False
        _clear_all()

    event = Event(**seed_data.EVENT)
    db.session.add(event)
    db.session.flush()

    teams = {}
    for name in [seed_data.ASSESSED_TEAM, *seed_data.TRAINING_TEAMS]:
        teams[name] = Team(event_id=event.id, name=name)
        db.session.add(teams[name])

    leaves = []
    _add_nodes(event, seed_data.TASKS, leaves=leaves)
    db.session.flush()
    leaf_by_code = {node.code: node for node, _ in leaves}

    for node, status in leaves:
        workflow, rating = _STATUS_TO_EVAL[status]
        db.session.add(Evaluation(
            node_id=node.id,
            team_id=teams[seed_data.ASSESSED_TEAM].id,
            play_card="general",
            day=event.day,
            status=workflow,
            rating=rating,
        ))

    for item in seed_data.INJECTS:
        inject = Inject(
            event_id=event.id, team_id=teams[item["team"]].id, code=item["id"], title=item["title"],
            inject_type=item["type"], day=item["day"], status=item["status"],
            priority=item["priority"], description=item["description"],
        )
        inject.measures = [leaf_by_code[code] for code in item.get("measure_codes", []) if code in leaf_by_code]
        db.session.add(inject)
    db.session.commit()
    seed_users(event, demo_password)
    return True


def register_cli(app):
    @app.cli.command("seed")
    @click.option("--reset", is_flag=True, help="Delete ALL existing rows first.")
    def seed_command(reset):
        """Load synthetic demo data into the configured database."""
        target = db.engine.url.render_as_string(hide_password=True)
        click.echo(f"Database: {target}")
        if reset:
            click.confirm("--reset deletes ALL data in this database. Continue?", abort=True)
        if seed_database(reset=reset):
            click.echo("Seeded demo data.")
            _password_notice()
        else:
            click.echo("Database already has data; nothing changed. Use --reset to replace it,")
            click.echo("or `flask seed-users` to add only the missing demo accounts.")

    @app.cli.command("seed-users")
    def seed_users_command():
        """Add the missing demo accounts (one per role) without touching other data."""
        event = Event.query.order_by(Event.id).first()
        if event is None:
            raise click.ClickException("No event in the database. Run `flask seed` first.")
        added = seed_users(event)
        click.echo(f"Added: {', '.join(added)}" if added else "All demo accounts already exist.")
        if added:
            _password_notice()

    @app.cli.command("create-user")
    @click.argument("username")
    @click.option("--role", type=click.Choice(ROLES), required=True)
    @click.option("--team", "team_names", multiple=True, help="Assigned team name (repeatable).")
    @click.password_option()
    def create_user_command(username, role, team_names, password):
        """Create a user. Prompts for the password so it never lands in shell history."""
        if User.query.filter_by(username=username).first() is not None:
            raise click.ClickException(f"User {username!r} already exists.")
        user = User(username=username, role=role)
        for name in team_names:
            team = Team.query.filter_by(name=name).first()
            if team is None:
                raise click.ClickException(f"No team named {name!r}.")
            user.teams.append(team)
        try:
            set_password(user, password)
        except ValueError as err:
            raise click.ClickException(str(err))
        db.session.add(user)
        db.session.commit()
        click.echo(f"Created {username} ({role}).")

    @app.cli.command("set-password")
    @click.argument("username")
    @click.password_option()
    def set_password_command(username, password):
        """Set or reset a user's password."""
        user = User.query.filter_by(username=username).first()
        if user is None:
            raise click.ClickException(f"No user {username!r}.")
        try:
            set_password(user, password)
        except ValueError as err:
            raise click.ClickException(str(err))
        db.session.commit()
        click.echo(f"Password updated for {username}.")


def _password_notice():
    if os.environ.get("DEMO_PASSWORD"):
        click.echo("Demo accounts use DEMO_PASSWORD from .env.")
    else:
        click.echo("DEMO_PASSWORD is not set, so demo accounts can't sign in yet. "
                   "Set it in .env and re-seed, or run: flask set-password <username>")
