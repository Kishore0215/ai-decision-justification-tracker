# AI Decision Justification Tracker

The root `app.py` is the Streamlit app and is the simplest deployment target.
The repository also contains a separate Vite/FastAPI version for Vercel; its
PostgreSQL records are not shared with the Streamlit app.

## Features

- Record decisions, reasoning, assumptions, success checks, expectations,
  optional investment and confidence, and known risks.
- Record one outcome per decision; the app calculates actual minus expected
  and percentage difference.
- Request or retry Gemini analysis. Analysis distinguishes recorded facts,
  assumptions, possible explanations, lessons, suggestions, and unknowns.
- Review saved decision and outcome history.
- Protect the Vercel API with the `APP_PASSWORD` environment variable.

## Run Streamlit locally

From PowerShell at the repository root:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The app stores local records in `decision_tracker.db`. Set `GEMINI_API_KEY`
(and optionally `GEMINI_API_KEY_2`) in the environment or local `.env` to
enable analysis. Do not commit credentials.

## Deploy the Streamlit app

1. Open [Streamlit Community Cloud](https://share.streamlit.io), choose
   **Create app**, and connect this GitHub repository.
2. Select branch `main` and set the app file path to `app.py`.
3. In the app's **Advanced settings → Secrets**, add the Gemini values you
   want to use, for example:

   ```toml
   GEMINI_API_KEY = "your-key"
   GEMINI_API_KEY_2 = "optional-backup-key"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   ```

4. Deploy the app. Streamlit Cloud installs the root `requirements.txt`.

The SQLite database is local to the app container and is not durable across
restarts or redeployments. Do not expect records from your computer's
`decision_tracker.db` to appear in the cloud app. Use a managed database for
persistent production records.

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

## Deploy the separate Vite/FastAPI app on Vercel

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
