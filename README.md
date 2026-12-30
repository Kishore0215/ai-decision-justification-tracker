# AI Decision Justification Tracker

A Streamlit app for learning from past business decisions. Record the reason
for a decision, its assumptions and expected result, then add the actual
outcome later. The original decision is read-only.

## Run on Windows

Install Python 3.10 or newer. From the project folder, create the virtual
environment and install the packages:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create a project-root `.env` file. Put your Gemini API key there; do not share
or commit this file:

```text
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
GEMINI_MODEL=gemini-2.5-flash
```

Replace the key placeholder with your own key locally. `.env`, `.venv`, and
SQLite database files are ignored by Git.

Start the app from the project folder:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The app has three tabs:

- **New decision** records the reason, assumptions and success checks,
  expected metric, date, and optional investment and confidence.
- **Add outcome** records the later actual value. The code calculates actual
  minus expected, and percentage difference when the expected value is not
  zero.
- **History** shows saved decisions, outcomes, calculations, and analysis.

## What Gemini adds

The code—not Gemini—does the expected-versus-actual arithmetic. Gemini reviews
the recorded decision and outcome to help identify assumptions contradicted by
evidence, summarize lessons, and suggest what to measure or review in future
decisions. One result alone usually cannot prove why it happened. The prompt
requires Gemini to distinguish facts from possible explanations and say
**unknown** when the saved evidence is not enough. This is retrospective
learning, not prediction or a substitute for human judgment.

If the API key is missing or Gemini fails, the outcome remains saved and the
app reports the problem. An outcome without analysis can be retried from
**Add outcome**.

## Test

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_app.py
```

Tests use temporary SQLite files and a fake Gemini response; they do not call
the live Gemini service. The app stores its normal history in
`decision_tracker.db` in the project folder.
