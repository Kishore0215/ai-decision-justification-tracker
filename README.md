# AI Decision Justification Tracker

The Vercel-ready app is a Vite static UI in `frontend/` and a FastAPI service
in `backend/`. It stores records in PostgreSQL, protects API operations with a
shared app password, and can request retrospective Gemini analysis.

The original Streamlit app in `app.py` remains available for local use. It
uses a separate SQLite database and does not share records with the Vercel app.

## Features

- Record decisions, reasoning, assumptions, success checks, expectations,
  optional investment and confidence, and known risks.
- Record one outcome per decision; the app calculates actual minus expected
  and percentage difference.
- Request or retry Gemini analysis. Analysis distinguishes recorded facts,
  assumptions, possible explanations, lessons, suggestions, and unknowns.
- Review saved decision and outcome history.
- Protect API operations with the `APP_PASSWORD` environment variable.

## Run locally

Install the frontend dependencies, then run both Vercel services from the
repository root. `vercel dev --local` does not need a linked Vercel project;
provide the app's local environment variables in the same shell:

```powershell
Push-Location frontend
npm.cmd install
Pop-Location
$env:DATABASE_URL = "sqlite+pysqlite:///./local-dev.db"
$env:APP_PASSWORD = "replace-with-a-long-random-password"
npx.cmd --yes vercel dev --local
```

Open `http://localhost:3000`. The app creates its local development tables on
startup. Set `GEMINI_API_KEY` (and optionally `GEMINI_API_KEY_2`) in the
environment to enable analysis. Do not commit credentials.

## Prepare PostgreSQL and migrate existing data

Create a managed PostgreSQL database with your chosen provider. Before
migrating, make a backup of the existing root `decision_tracker.db`. Then set
`DATABASE_URL` in the same PowerShell window to that provider's connection
string (use its pooled/serverless connection option when available), for
example:

```powershell
$env:DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
```

The backend accepts `postgres://` and `postgresql://` URLs. Generate a strong
app password (at least 16 characters) and keep it private:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

From the repository root, install the backend dependencies, then run a
read-only migration check followed by the explicit write:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py --sqlite ..\decision_tracker.db
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py --sqlite ..\decision_tracker.db --apply
Pop-Location
```

The migration keeps decision and outcome IDs and copies assumptions, risks,
notes, calculated differences, and saved AI analysis. It refuses to write if
the target already has a conflicting decision ID. The SQLite file is opened
read-only and is not modified. Skip these commands if you have no existing
records to migrate.

## Deploy on Vercel

1. Push this repository to GitHub. Do not commit `.env`, database files, or
   generated local data.
2. In Vercel, choose **Add New → Project** and import the repository.
3. Keep the project **Root Directory** at the repository root. Vercel builds
   the Vite UI and FastAPI backend as separate services using `vercel.json`.
   The `app` service is public at `/`; the `backend` service is public only
   through `/api/*`. The UI calls that public same-origin path, so there are no
   service-to-service bindings and neither service is internal.
4. In **Settings → Environment Variables**, add:
   - `DATABASE_URL`: the managed PostgreSQL connection string.
   - `APP_PASSWORD`: a strong, private password for the browser UI and API.
   - `GEMINI_API_KEY`: required for AI analysis.
   - `GEMINI_API_KEY_2`: optional backup key.
   - `GEMINI_MODEL`: optional; defaults to `gemini-3.5-flash-lite`.
5. Apply variables to **Production** and **Preview** as needed. Do not paste
   credentials into source files or share them in chat.
6. Deploy. Visit `/api/health` to check the backend and `/api/docs` to inspect
   the API.
   Visit the deployment root to open the app and sign in with `APP_PASSWORD`.
7. Test creating a decision, adding an outcome, reviewing the calculated
   difference, and reopening history. Confirm the records remain after a
   redeploy.

The API creates missing database tables at startup. Changing Vercel environment
variables requires a new deployment. AI analysis is requested synchronously;
the saved outcome remains available if Gemini is unavailable, and analysis
can be retried from History.

## Tests

Backend tests default to isolated in-memory SQLite and do not call Gemini:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest tests
Pop-Location
```

If `TEST_DATABASE_URL` is set, tests refuse to drop tables unless
`ALLOW_TEST_DATABASE_RESET=1` is also set. Only enable that flag for a
dedicated disposable test database.

## Original Streamlit app

`app.py` remains a local Streamlit version using SQLite. It is not a Vercel
service, and its SQLite data is separate from the FastAPI/PostgreSQL app.
Install its separate dependencies with
`python -m pip install -r requirements-streamlit.txt` before running it.
