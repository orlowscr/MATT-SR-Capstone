"""Logins and role/team-based permissions.

Roles (stored in User.role):
- assessor: sees and edits only the teams assigned to them (assessor_teams).
- oc (observer/controller): sees only their assigned teams, read-only.
- lead (assessment lead): sees and edits every team.
- admin: everything a lead can do, plus user administration (later).

Every check here runs on the server. Hiding things in the front end is not access control.
"""
from functools import wraps

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import Team, User

ROLES = ("assessor", "oc", "lead", "admin")
ALL_TEAM_ROLES = {"lead", "admin"}   # see every team
EDIT_ROLES = {"assessor", "lead", "admin"}  # may change evaluations (assessors only on their teams)

login_manager = LoginManager()
bp = Blueprint("auth", __name__)

# Compared against when the username doesn't exist, so a wrong username takes as long as a
# wrong password and response time doesn't reveal which accounts exist.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


# ---------- passwords ----------

def set_password(user, password):
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    user.password_hash = generate_password_hash(password)


def check_password(user, password):
    if user is None or not user.password_hash:
        check_password_hash(_DUMMY_HASH, password or "")
        return False
    return check_password_hash(user.password_hash, password or "")


# ---------- who can see what ----------

def sees_all_teams(user):
    return user.role in ALL_TEAM_ROLES


def visible_team_ids(user):
    """None means every team; otherwise the set of team ids this user may see."""
    if sees_all_teams(user):
        return None
    return {t.id for t in user.teams}


def can_view_team(user, team):
    ids = visible_team_ids(user)
    return ids is None or team.id in ids


def can_edit_team(user, team):
    """For write endpoints (evaluation save, etc.). OCs are read-only."""
    return user.role in EDIT_ROLES and can_view_team(user, team)


def get_team_or_abort(team_id, edit=False):
    """404 if the team doesn't exist, 403 if this user isn't allowed to see (or edit) it."""
    team = db.session.get(Team, team_id)
    if team is None:
        abort(404, description="Team not found.")
    allowed = can_edit_team(current_user, team) if edit else can_view_team(current_user, team)
    if not allowed:
        abort(403, description="You are not assigned to this team.")
    return team


def require_role(*roles):
    """Route decorator: signed in AND one of the given roles, else 401/403."""
    unknown = set(roles) - set(ROLES)
    if unknown:
        raise ValueError(f"Unknown role(s): {unknown}")

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403, description="Your role can't do this.")
            return view(*args, **kwargs)
        return wrapped
    return decorator


def user_json(user):
    return {
        "username": user.username,
        "role": user.role,
        "seesAllTeams": sees_all_teams(user),
        "canEdit": user.role in EDIT_ROLES,
        "teams": [{"id": t.id, "name": t.name} for t in sorted(user.teams, key=lambda t: t.name)],
    }


# ---------- Flask-Login wiring ----------

@login_manager.user_loader
def load_user(user_id):
    user = db.session.get(User, int(user_id))
    return user if user is not None and user.is_active else None


@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith("/api/"):
        return jsonify(error="Sign in required."), 401
    return redirect(url_for("auth.login_page", next=request.path))


def _safe_next(target):
    # Only allow local paths, so ?next= can't bounce users to another site.
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("home")


# ---------- routes ----------

@bp.post("/api/login")
def api_login():
    # Requiring a JSON body blocks cross-site HTML form posts (they can't send application/json
    # without a CORS preflight), which is the CSRF risk for a cookie-based login.
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Send JSON: {\"username\": ..., \"password\": ...}"), 415
    user = User.query.filter_by(username=str(data.get("username", "")).strip()).first()
    if not check_password(user, str(data.get("password", ""))) or not user.is_active:
        return jsonify(error="Wrong username or password."), 401
    login_user(user)
    return jsonify(user_json(user))


@bp.post("/api/logout")
def api_logout():
    logout_user()
    return "", 204


@bp.get("/api/me")
@login_required
def api_me():
    return jsonify(user_json(current_user))


@bp.get("/login")
def login_page():
    return render_template("login.html", active=None, error=None, next=request.args.get("next", ""))


@bp.post("/login")
def login_form():
    user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
    if not check_password(user, request.form.get("password", "")) or not user.is_active:
        return render_template("login.html", active=None, error="Wrong username or password.",
                               next=request.form.get("next", "")), 401
    login_user(user)
    return redirect(_safe_next(request.form.get("next")))


@bp.post("/logout")
def logout_form():
    logout_user()
    return redirect(url_for("auth.login_page"))


def register_auth(app):
    login_manager.init_app(app)
    app.register_blueprint(bp)

    @app.errorhandler(403)
    @app.errorhandler(404)
    def json_errors(err):
        if request.path.startswith("/api/"):
            return jsonify(error=err.description), err.code
        return err
