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
GEMINI_API_KEY_2=YOUR_BACKUP_GEMINI_API_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
```

Replace the key placeholders with your own keys locally. The second key is
optional and is tried if the first key is rejected or its model attempts fail.
Keep both keys private. `.env`, `.venv`, and SQLite database files are ignored
by Git. If both keys belong to the same Google project, they share that
project's usage limits.
The app uses Google's free-tier `gemini-3.5-flash-lite` model by default. If
your existing `.env` still names the deprecated `gemini-2.5-flash`, the app
automatically switches that setting to `gemini-3.5-flash-lite`. Google
project-level free-tier usage limits still apply.
If that model is temporarily unavailable, it tries `gemini-3.1-flash-lite`.
The app only accepts Flash-Lite models, so a higher-tier model in `GEMINI_MODEL`
is rejected. Google lists the backup model for shutdown on May 7, 2027; update
the fallback before then. Fallback is attempted for temporary server errors,
rate limits, network errors, unavailable models, or an empty response, but not
for an invalid/rejected API key.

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

## What goes in and what comes out

1. In **New decision**, enter what you decided, why, what you expect, and
   measurable assumptions. While the form is open, a temporary copy is kept
   in this browser's local storage. It is limited to 8 KB and expires after
   15 minutes. Saving the decision removes that browser draft.
2. The saved decision and later outcome are kept in the local SQLite database.
   The original decision cannot be edited.
3. When you add an outcome, the app calculates `actual - expected` and the
   percentage difference. For example, expected 80 orders and actual 62 orders
   gives `62 - 80 = -18` orders and `-22.5%`. The calculation is done by the
   app, not by Gemini.
4. Gemini reviews the saved information to help describe assumptions,
   possible explanations, lessons, and suggestions. It must not claim a cause
   without evidence; unsupported conclusions should be marked **unknown**.
5. **History** reads the SQLite records. For speed, the app may keep one copy
   in server memory for up to 30 seconds; saving an item clears this cache.

The browser draft is only a convenience: it is not the permanent record,
does not sync to another browser or device, and may be cleared by browser
settings. SQLite remains the source of truth for saved decisions.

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

### If Gemini analysis does not appear

Saving an outcome starts Gemini analysis. If it fails, open **Add outcome** and
select **Generate AI analysis** under **Outcomes waiting for AI analysis**.
The app shows a different message for an invalid or unauthorized key, an
unknown model, a usage limit, or a network problem. After changing `.env`,
stop and restart Streamlit so it reads the updated settings. While Gemini is
working, the app shows a spinner; each request is limited to 45 seconds.

## Test

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_app.py
```

Tests use temporary SQLite files and a fake Gemini response; they do not call
the live Gemini service. The app stores its normal history in
`decision_tracker.db` in the project folder.
