# AI Decision Justification Tracker

This project helps businesses learn from past decisions by comparing the
assumptions made at the time with the actual outcomes. It is retrospective:
it helps review decisions after the fact, not predict future outcomes.

## Module 1: Project setup

This module contains a small FastAPI backend with a health check. It does not
include a database, AI integration, or frontend yet.

## Requirements

- Python 3.10 or newer
- Windows PowerShell

## Set up the backend

From the project root, create a virtual environment and install the backend
packages:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

## Run the backend

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/health> to check that the backend is running. It
returns `{"status":"ok"}`.

## Run the tests

From the project root:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest
```

## Environment variables

`.env.example` is a safe starting point for local configuration. Copy it to
`.env` when needed; `.env` is ignored by Git and must not be committed.
