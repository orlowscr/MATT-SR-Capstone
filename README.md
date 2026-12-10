# MATT Dashboard

**Standalone, unofficial prototype.** This repository belongs to the University of Cincinnati senior design team improving the Mission Assessment Tracking Tool (MATT) for the Ohio Cyber Range Institute (OCRI).

> **This repository is public.** Never commit real exercise data, controlled documents, server addresses, credentials, your `.env` file, or the Neon connection string.

| Document | Contents |
|---|---|
| [Project Plan](docs/PROJECT_PLAN.md) | Project direction, current stack decision, team responsibilities, build sequence, and sensitive-information rules |
| [Test Instance Review (11/11)](docs/findings/2026-11-11-test-instance-review.md) | Usability findings from the MATT test instance, mapped to requirements |
| [Database Setup](DATABASE_SETUP.md) | Neon Postgres connection, migrations, and seeding |

## Two apps in one repo

Both apps live at the repository root and are started from there.

| App | What it shows | Start with | Open |
|---|---|---|---|
| **Flask** (Python) | Home, Assessment scores, Task Wheel, OPFOR dashboard, and the JSON API, all reading from the database (Neon, or a local SQLite file) | `python -m flask run` | http://127.0.0.1:5000 |
| **Angular** (Node) | The new assessor screen (`/assess`), wheel (`/wheel`), and home overview. Reads the live Flask assessor API during local development | `npm start` | http://localhost:4200 |

You can run either one alone, or both at once in two terminals. For the Angular UI to show live data and save evaluations, run both apps together.

---

## 1. Install once

| Tool | Version | Check with |
|---|---|---|
| Git | any recent | `git --version` |
| Python | 3.10 or newer | `py --version` (Windows) or `python3 --version` (macOS) |
| Node.js + npm | 20.19+ or 22.12+ (needed by Angular 21) | `node --version` and `npm --version` |

On Windows, check **Add python.exe to PATH** when installing Python from [python.org](https://www.python.org/downloads/windows/). Get Node from [nodejs.org](https://nodejs.org) (the LTS installer).

## 2. Get the code

**First time:**

```powershell
git clone https://github.com/orlowscr/MATT-SR-Capstone.git
cd MATT-SR-Capstone
```

**Already cloned? Update before every session:**

```powershell
cd MATT-SR-Capstone
git pull
```

If `git pull` stops with *"untracked working tree files would be overwritten"* (for example `templates/*.html`), you have local copies of files that now live in the repo. Set them aside and pull again:

```powershell
git stash -u        # saves your local changes and untracked files
git pull
git stash list      # your saved copy is here if you need it back (git stash pop)
```

If `git pull` says your local changes to `.env` would be overwritten, copy your Neon string somewhere safe, run `git checkout -- .env`, pull, then recreate `.env` from `.env.example` (step 3). `.env` is no longer tracked by git, so this only happens once.

Check you are in the right folder: listing it (`ls` or `dir`) should show `app.py`, `package.json`, `templates`, and `src`. If `package.json` is missing, your copy is out of date. Run `git pull`.

## 3. Run the Flask app

### Windows (PowerShell)

```powershell
py -m venv .venv                              # first time only
.\.venv\Scripts\Activate.ps1                  # every new terminal
python -m pip install -r requirements.txt     # first time, and when requirements.txt changes
Copy-Item .env.example .env                   # first time only
python -m flask run
```

### macOS

```bash
python3 -m venv .venv                         # first time only
source .venv/bin/activate                     # every new terminal
python -m pip install -r requirements.txt     # first time, and when requirements.txt changes
cp .env.example .env                          # first time only
python -m flask run
```

Then open **http://127.0.0.1:5000**. The server keeps running in that terminal until you press **Ctrl+C**.

**Which database?** Open `.env`:

- **Team Neon database:** paste the Neon **pooled** connection string after `DATABASE_URL=`. The tables and demo data are already there.
- **Local SQLite (offline, no string needed):** leave `DATABASE_URL=` empty. The first time, run these before `flask run`:

  ```powershell
  python -m flask db upgrade
  python -m flask seed
  ```

**Signing in.** Every page and API now needs a login. Put a demo password (8+ characters, never a real one) after `DEMO_PASSWORD=` in `.env` **before** `flask seed`, then sign in as any account below. If the database was seeded before logins existed, run `python -m flask db upgrade`, then `python -m flask seed-users`.

| Username | Role | Sees |
|---|---|---|
| `student1` | assessor | CAPSTONE_COURSE only |
| `assessor_a` | assessor | Blue Team A only |
| `assessor_b` | assessor | Blue Team B only |
| `oc_a` | oc (observer/controller, read-only) | Blue Team A only |
| `lead1` | lead | every team |
| `admin1` | admin | every team |

Other account commands: `python -m flask create-user NAME --role assessor --team "Blue Team A"` and `python -m flask set-password NAME` (both prompt for the password).

## 4. Run the Angular app

Open a second terminal in the same repo folder (no venv needed):

```powershell
npm install      # first time, and after pulling changes to package.json
npm start
```

Then open **http://localhost:4200**. Press **Ctrl+C** to stop. `npm install` needs internet access.

## 5. Troubleshooting

| You see | Do this |
|---|---|
| Browser says it can't reach 127.0.0.1:5000 | The Flask server isn't running. Check its terminal: it must still show `Running on http://127.0.0.1:5000`. If it ended with an error, find that error in this table |
| `npm ERR! enoent ... package.json` | Wrong folder or an old clone. `cd` into `MATT-SR-Capstone` and `git pull` |
| `git pull` aborts: *untracked working tree files would be overwritten* | `git stash -u`, then `git pull` (see step 2) |
| *running scripts is disabled on this system* when activating the venv | `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, then activate again. In Command Prompt use `.venv\Scripts\activate.bat` |
| `flask` is not recognized | Activate the venv, or use `python -m flask ...` |
| `No module named pip` | `py -m ensurepip --upgrade`, or rebuild the venv with `py -m venv .venv` |
| `ng` is not recognized | Use `npm start` instead of `ng serve`, after `npm install` |
| Angular says the Node version is unsupported | Install Node 22 LTS from nodejs.org and open a new terminal |
| Port 4200 or 5000 already in use | Stop the other copy (Ctrl+C), or run `npm start -- --port 4201` / `python -m flask run --port 5001` |
| `TemplateNotFound` | Run from the repo root, where `app.py` and `templates/` sit together |
| `Internal Server Error`, `relation does not exist`, or `no such table` | `python -m flask db upgrade`, then `python -m flask seed` |
| `/api/tasks` returns `[]` | The tables are empty. `python -m flask seed` |
| First Flask request after a break is slow or fails | Neon's free tier was asleep. Refresh after a few seconds |
| Output says `Database: sqlite:///...` but you wanted Neon | `.env` must be named exactly `.env`, sit in the repo root, and have `DATABASE_URL` filled in |
| `db upgrade` fails through the pooled host | Temporarily use Neon's **direct** connection string in `.env` for that command |
| Angular shows loading/errors or no live exercise data | Make sure the Flask app is also running on `http://127.0.0.1:5000`, because the Angular UI now loads the live assessor catalog API |

---

## Database setup (Neon Postgres)

The app reads `DATABASE_URL` from `.env`. If it is empty or not set, the app falls back to a local SQLite file (`instance/matt_dev.db`), so it still runs offline. Full details are in [DATABASE_SETUP.md](DATABASE_SETUP.md).

**Rules for the connection string and `.env`:**
- `.env` is git-ignored. Make sure `.gitignore` lists `.env`, `.venv/`, `.idea/`, `instance/`, and `__pycache__/`.
- Never commit `.env` or paste the connection string into chat, issues, or pull requests. If it leaks, reset the password in the Neon console.
- Use **synthetic data only** in the database.

**One person on the team does this once** (then commits the new `migrations/` folder):

```powershell
python -m flask db init
python -m flask db migrate -m "initial schema"
python -m flask db upgrade
python -m flask seed
```

**Everyone else** pulls the repo and runs `python -m flask db upgrade` only when a new migration appears. Running `flask seed` against a database that already has data does nothing.

**Day to day:**

| Task | Command |
|---|---|
| Check the connection | `python -c "from app import create_app; from extensions import db; a=create_app(); a.app_context().push(); print(db.session.execute(db.text('select 1')).scalar())"` |
| Apply new migrations | `python -m flask db upgrade` |
| After changing `models.py` | `python -m flask db migrate -m "what changed"`, then `python -m flask db upgrade` |
| Reload demo data | `python -m flask seed --reset` (asks for confirmation; deletes ALL rows in the connected database) |

`flask seed` prints the database it is about to use with the password hidden. Check that it shows your Neon host before using `--reset`.

## Run the tests

```powershell
python -m pip install pytest
python -m pytest -q
```

`test_auth.py` has one test per login and permission rule. `test_report.py` covers the evaluation report export.

Tests use an in-memory SQLite database. They never touch Neon and do not need internet access.

## How to customize

| Want to change | File |
|---|---|
| Demo event, teams, task hierarchy, injects (seed input) | `seed_data.py`, then `python -m flask seed --reset` |
| Database tables and columns | `models.py`, then create a migration (see above) |
| How rows become JSON for the pages and API | `queries.py` |
| API routes and page routes | `app.py` |
| Database URL, engine settings, demo user | `config.py` and `.env` |
| Navigation bar / common layout | `templates/base.html` |
| Individual pages | `templates/*.html` |
| Design, colors, spacing | `static/css/style.css` |
| Filter/chart interactions | `static/js/app.js` |

Edit a Python file and Flask's development server should reload. Refresh the browser after changing HTML, CSS, or JavaScript. Changes to `seed_data.py` only appear after you reseed.

### Example: add a new inject

Append this dictionary to `INJECTS` inside `seed_data.py`:

```python
{
    "id": "INJ-006", "title": "New training inject", "type": "red",
    "day": 2, "team": "Blue Team A", "status": "not-started",
    "priority": "High", "description": "Description of the inject."
}
```

Then run `python -m flask seed --reset` to reload the database. Note that `--reset` wipes all rows in the connected database, so on the shared Neon database tell the team first, or use your own Neon branch.

Allowed `status` values: `not-started`, `running`, `stopped`. Allowed `type` values in current filters: `red` and `white`. The `team` must be one of the teams listed in `TRAINING_TEAMS` in `seed_data.py`. If you add a new team or inject type, update the dropdowns in `templates/opfor.html`.

## Project layout

```text
MATT-SR-Capstone/
├── app.py                 # Flask: app factory (create_app), page and API routes
├── config.py              # settings read from environment variables / .env
├── extensions.py          # shared db and migrate objects
├── models.py              # Event, Team, User, Node, Evaluation, Inject
├── queries.py             # database rows -> JSON shapes the frontend expects
├── seed.py                # `flask seed` command
├── seed_data.py           # synthetic demo data (fake data only)
├── requirements.txt       # Python dependencies
├── .env.example           # copy to .env (git-ignored) and fill in
├── DATABASE_SETUP.md
├── migrations/            # database migrations; commit this folder
├── templates/             # Flask pages (base, home, assessment, wheel, opfor)
├── static/                # Flask CSS and JavaScript
├── test_app.py            # pytest tests for the Flask app (with conftest.py)
├── test_auth.py           # one test per login and permission rule
├── test_report.py         # evaluation report export tests
├── package.json           # Angular: npm scripts and dependencies
├── angular.json
├── src/                   # Angular app (src/app holds components, services, and API-backed UI)
├── public/                # Angular static assets
└── docs/
    ├── PROJECT_PLAN.md
    └── findings/
```

## Important notes

- Task wheel uses **D3 v7.9, bundled in `static/vendor/d3.min.js`** (ISC license in `static/vendor/d3.LICENSE.txt`), so it works offline.
- The current backend implementation path is **Python Flask + SQLAlchemy + Neon PostgreSQL**.
- The Flask server runs in **development mode**; do not expose it publicly.
- **Logins and permissions** live in `auth.py`. Sign-in uses a session cookie (HttpOnly, SameSite=Lax; set `COOKIE_SECURE=1` behind HTTPS) and salted password hashes. Assessors and OCs see only their assigned teams (`assessor_teams`); leads and admins see all teams; OCs are read-only. Unknown teams return 404 and teams you aren't assigned to return 403. New team-aware routes must call `get_team_or_abort()` or filter with `visible_team_ids()`.
- Set a long random `SECRET_KEY` in `.env` for any shared database; the default is for local use only.
- Buttons marked DEMO and the CHAT placeholder are not attached to real accounts or services.
- OPFOR records and evaluations are read-only in the UI for now; the pages show whatever is in the database. Write endpoints and the MSEL import are still to be built (use `get_team_or_abort(team_id, edit=True)` in the evaluation save endpoint).
- `Node.status` (used to color the wheel) is stored directly and is not yet derived from evaluations.
- Before production deployment, add login rate limiting, CSRF tokens for write endpoints, input validation, audit logs, and secure server configuration.

## Angular frontend (prototype)

**Unofficial training prototype for senior design.** This is not an authenticated production application.

### Features

- `/` home overview with live exercise/catalog summary
- `/assess` team/day/play-card filters, measure guidance, rating and comments, save confirmation, backend validation feedback, and a **Download team report** button
- `/wheel` D3 sunburst with drill-down, Back (one level), Reset (root), click measure to navigate to assessment, and live evaluation-status coloring
- shared typed models backed by the Flask assessor catalog API during local development

### Source map

| File | Use |
|---|---|
| `src/app/models.ts` | Typed API contract interfaces |
| `src/app/evaluation.service.ts` | Live catalog load/save logic for the Angular UI |
| `src/app/assessor.component.ts` | Assessor workflow screen |
| `src/app/wheel.component.ts` | Wheel view using live catalog/evaluation data |
| `src/app/home.component.ts` | Home overview using live catalog summary |
| `src/app/app.routes.ts` | Page routes |
| `src/styles.css` | Shared styling |

### Login API (implemented in Flask)

| Method | Route | Result |
|---|---|---|
| POST | `/api/login` | JSON `{"username", "password"}` → 200 with the user (same shape as `/api/me`), or 401 |
| POST | `/api/logout` | 204 |
| GET | `/api/me` | `{"username", "role", "seesAllTeams", "canEdit", "teams": [{"id", "name"}]}`, or 401 |
| GET | `/api/teams` | Teams this user may see |
| GET | `/api/teams/{teamId}/evaluations` | That team's evaluations and comments; 403 if not assigned, 404 if unknown |

The login cookie only works when Angular and Flask share an origin; `proxy.conf.json` already forwards `/api` from the Angular dev server to `http://127.0.0.1:5000`. Until Angular has its own sign-in screen, sign in at http://localhost:5000/login and then open the Angular app at http://localhost:4200. Use the same host name (`localhost`) for both, because browsers share cookies by host name, not port. Any other `/api` call without a login returns 401, which the Angular app should treat as "go to the sign-in screen".

### Assessor API (implemented in Flask, sign-in required)

| Method | Example route | Purpose |
|---|---|---|
| GET | `/api/assessor/catalog` | Authorized assessor-facing exercise, teams, tasks, measures, play cards, and evaluations |
| PUT | `/api/teams/{teamId}/evaluations/{measureId}?playCardId=pc-b` | Upsert rating/comment for measure/card |
| GET | `/api/report.csv?team={teamId}&day={day}` | Evaluation report download (see below). Both filters are optional |

**Important:** The server must authorize each request, enforce team scope, and identify the current user; front-end filters are not access controls. The current implementation keys evaluations by `(teamId, measureId, playCardId, day)`.

### Evaluation report export

`GET /api/report.csv` downloads a CSV (it opens in Excel) with one row per evaluated measure:
team, day, play card, core task, measure code and name, rating, the assessor's comment, who saved it, and when (UTC).

- **Leaves out unevaluated items:** a measure with no rating *and* no comment isn't listed. A measure marked Not Assessed that has a comment is kept, because the comment is still the assessor's input.
- **Follows team permissions:** assessors and OCs get only their assigned teams; leads and admins get every team. Asking for a team you aren't assigned to returns 403; an unknown team returns 404; a bad `team` or `day` value returns 400.
- **Filters:** `?team=<team id>` and `?day=<n>`; leave either out (or send `all`) for everything.
- Rows are grouped by team, then day, then play card, then measure code.
- Cells that begin with `=`, `+`, `-` or `@` get a leading `'`, so a comment can't run as a spreadsheet formula.
- The response is sent with `Cache-Control: no-store`, so browsers don't keep a cached copy.

Download it from the **Evaluation report** panel on the Flask Assessment page (pick a team and day), or from **Download team report** on the Angular assessor screen. The older **Export summary CSV** button still exports only the color counts per area.

### Example PUT JSON body

```json
{
  "rating": "YELLOW",
  "comment": "Access review underway."
}
```

The current Angular UI now includes loading/error handling and server validation display, but a real production implementation still needs authenticated user context, stronger authorization, audit fields, concurrency rules, and broader automated test coverage. Do not add real access tokens or sponsor data to source control.

### Suggested next changes

1. Replace `DEMO_USER` with real auth/session handling.
2. Add Angular unit/integration tests for the API-backed views.
3. Expand live API coverage for any remaining legacy Flask-rendered overview pages if the team keeps both UIs.
4. Tighten permission rules for lead/admin access by event scope.
5. Decide how assessments marked Not Assessed should be represented and reported (the report export currently keeps them only when they have a comment).
6. Confirm the report columns and format with end users (open item in `docs/PROJECT_PLAN.md`); add a PDF or Word version if they want one.

To build for deployment, run `npm run build`. Configure production environment and API endpoints only after team review.
