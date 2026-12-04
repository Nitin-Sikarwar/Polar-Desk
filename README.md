# Polar Desk
### Digital Platform for Efficient Remote Management of Indian Antarctic Research Stations

Polar Desk is a complete academic Django web application for demonstrating how operations at **Bharati** and **Maitri** Antarctic research stations could be tracked from a central office. It uses **Django templates, HTML, CSS, JavaScript, and SQLite**. No external frontend build tooling is required. Temperature charts are drawn with vanilla JavaScript Canvas.

> **Important:** Polar Desk is a college prototype, not an official NCPOR or Government of India system. Seeded data, staff names, incident reports and all initial weather readings are fictional. It is not suitable for critical equipment control, emergency communications or live safety decisions.

## Requirements

- Python **3.11–3.13**
- Internet access on first setup to install Django via pip
- A modern web browser
- No PostgreSQL, Node.js, React or paid API keys required

## Windows quick start

1. Extract the ZIP into a normal local folder.
2. Double-click `START_WINDOWS.bat` while connected to the internet.
3. It creates a virtual environment, installs Django, creates the **SQLite** database, runs migrations, seeds sample data and starts the server.
4. Open <http://127.0.0.1:8000/login/>.

**You can also run commands manually:**

```powershell
cd Polar_Desk
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python manage.py makemigrations desk
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## macOS / Linux quick start

```bash
cd Polar_Desk
chmod +x START_MAC_LINUX.sh
./START_MAC_LINUX.sh
```

Or create your own venv and run the same Django commands. The SQLite database `db.sqlite3` is created in the project root during migration. Database migrations are generated from the included models on first setup using `makemigrations desk`.

## Demo accounts

The seed command creates the following local accounts. **For local demonstration only.** The password for all newly created accounts is `Demo@12345` by default. You can change it with `python manage.py seed_demo --password YOUR_PASSWORD` on the first run. Running the seed a second time does **not** reset existing passwords.

| Username | Role | Station |
|---|---|---|
| `admin` | Central Administrator | All stations |
| `manager_bharati` | Station Manager | Bharati |
| `manager_maitri` | Station Manager | Maitri |
| `scientist_bharati` | Scientist | Bharati |
| `scientist_maitri` | Scientist | Maitri |
| `tech_bharati` | Technician | Bharati |
| `tech_maitri` | Technician | Maitri |

The admin can create additional accounts from **Personnel → Create account**. The built-in Django admin is at `/admin/` for staff/superusers.

## Features implemented

- Four user roles with backend permission checks and station isolation
- Role-aware dashboards with station indicators, alerts, and temperature charts
- Bharati and Maitri station profiles
- Personnel directory and admin-managed account creation
- Inventory CRUD, stock receipts, consumption, transaction history, low-stock alerts
- Equipment registry and maintenance service dates
- Maintenance ticket lifecycle: Open → Assigned → In Progress → Ready for Verification → Closed
- Research projects with assigned lead scientists and progress updates
- Simulated weather records, manual entries, history and Canvas charts
- Incident reporting, acknowledgement, resolution and notifications
- Notification center and read/unread tracking
- Audit log for important changes
- Fuel endurance estimation from recorded consumption
- CSV exports: inventory, equipment, maintenance, incidents, and research
- Responsive dashboard with custom CSS and vanilla JavaScript
- Django automated test cases for permissions, inventory and workflow transitions

## Operating workflows

**Inventory shortage:** Admin or manager opens Inventory → Stock Transaction → records consumption → stock quantity decreases. If `quantity <= minimum_stock`, a station alert is created and the central admin / station manager receives a notification. Later stock receipts deactivate the alert when the quantity exceeds the threshold.

**Maintenance:** Technician or manager reports a fault → manager assigns technician → technician starts work → technician sends ticket for verification → manager adds resolution and closes it. A critical ticket also generates an alert. Invalid state transitions return HTTP 403.

**Research:** Manager creates a project → assigns a scientist at the same station → scientist posts dated progress notes. Scientists can only access projects they lead.

**Incident:** Any station user reports an incident → high/critical incidents create active alerts → manager acknowledges and resolves it with mandatory resolution notes. This is recordkeeping, not an emergency dispatch system.

**Weather:** Seeded data is marked `SIMULATED`. Authorized managers may enter `MANUAL` readings. No fake live API data is presented.

**Analytics:** Fuel endurance is estimated using the amount consumed divided by the number of distinct recorded consumption dates among the last 15 OUT transactions. This is a basic heuristic, not a production-grade logistics forecast.

## Architecture

```text
Browser (HTML + CSS + Vanilla JS)
             |
      Django Templates
             |
    Views + Permissions
             |
     Django ORM/Services
             |
         SQLite
```

The app is organized into `models.py` (entities), `forms.py` (validation), `permissions.py` (station scoping / RBAC), `services.py` (atomic inventory and alerts), `views.py` (workflows), `urls.py` (routes), `admin.py` (management UI) and `templates/` (pages). This is intentionally packaged as one cohesive Django app with separated responsibilities so a final-year team can understand and extend it quickly.

## Key URLs

| Path | Page |
|---|---|
| `/login/` | Login |
| `/` | Dashboard |
| `/stations/` | Station cards |
| `/people/` | Personnel directory (admin/manager) |
| `/inventory/` | Inventory ledger |
| `/equipment/` | Equipment |
| `/tickets/` | Maintenance |
| `/research/` | Research activities |
| `/weather/` | Weather monitoring |
| `/incidents/` | Incident management |
| `/notifications/` | Notification center |
| `/reports/` | Analytics, printable summary, CSV exports |
| `/admin/` | Django admin (staff only) |

## Test commands

```bash
python manage.py check
python manage.py test desk
```

## Customization and local use

- Update example data in `desk/management/commands/seed_demo.py`.
- The dashboard theme is in `static/css/app.css`.
- Chart rendering is in `static/js/app.js`.
- Operational thresholds are stored per inventory item.
- Avoid opening the database directly while Django server is running; use Django admin or application forms.
- To reset all fictional demo data: stop the server, remove `db.sqlite3`, then run `python manage.py migrate` followed by `python manage.py seed_demo`.

## Security and deployment note

The project defaults to `DEBUG=1` and uses a local-only fallback secret for ease of demonstration. **Do not expose the development server publicly.** A public deployment would require a strong `POLAR_DESK_SECRET_KEY`, `POLAR_DESK_DEBUG=0`, production host configuration, TLS, secure cookies, proper static-file serving, data backups, authentication hardening, and appropriate operational security review. SQLite is well-suited to this educational demo but not recommended for heavy multi-site concurrent updates in a critical station environment.

## Project report

See `docs/PROJECT_BLUEPRINT.md` for system scope, database relationships, permissions, requirements, and a suggested final-year demonstration flow.
