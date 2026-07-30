# IT Job Market Tracker

Automated daily pipeline that scrapes IT job postings (LinkedIn, Indeed, Glassdoor, Google)
for the countries/keywords you configure, deduplicates them, saves them to Google Sheets,
runs an AI analysis (education level, field, tech stack, soft skills), appends the analysis
history to the sheet, builds a colored PDF report, and emails it to your recipient list.
Runs automatically every 24h via GitHub Actions (free).

## How it works

```
main.py
 ├── scraper.py        -> scrapes + dedupes listings (python-jobspy)
 ├── sheets_utils.py    -> saves raw listings + appends analysis to Google Sheets
 ├── analyzer.py         -> classifies each job with Gemini AI
 ├── report_generator.py -> builds the colored PDF report
 └── email_sender.py     -> emails the PDF(s) to everyone in emails.txt
```

Each country gets its own two tabs in your Google Sheet:
- `<Country> - Jobs` — current deduped listings (overwritten each run)
- `<Country> - Analysis` — every run's analysis tables appended at the bottom, with a
  dated header, so you keep full history for trend tracking over time.

## One-time setup

### 1. Create the Google Sheet + service account (for Sheets storage)
1. Go to https://console.cloud.google.com/ → create a new project (or reuse one).
2. Enable the **Google Sheets API** for that project.
3. Go to "IAM & Admin" → "Service Accounts" → "Create Service Account".
4. Once created, open it → "Keys" → "Add Key" → "Create new key" → JSON. Download it.
5. Create a new Google Sheet manually (sheets.google.com), copy its ID from the URL
   (the long string between `/d/` and `/edit`), and put it in `config.py` as `GOOGLE_SHEET_ID`.
6. Share that Google Sheet with the service account's email address (found inside the
   downloaded JSON, field `client_email`) — give it "Editor" access.

### 2. Get a free Gemini API key (for AI analysis)
1. Go to https://aistudio.google.com/apikey
2. Create a free API key.

### 3. Get a Gmail App Password (for sending the report)
1. Enable 2-Step Verification on the Gmail account you'll send from.
2. Go to https://myaccount.google.com/apppasswords and create an app password.

### 4. Add secrets to your GitHub repository
Push this project to a GitHub repo, then go to
**Settings → Secrets and variables → Actions → New repository secret**, and add:

| Secret name | Value |
|---|---|
| `GOOGLE_SERVICE_ACCOUNT_JSON` | The full content of the service account JSON file (paste as-is) |
| `GEMINI_API_KEY` | Your Gemini API key |
| `GMAIL_ADDRESS` | The Gmail address you'll send reports from |
| `GMAIL_APP_PASSWORD` | The app password generated in step 3 |

### 5. Edit your recipient list
Edit `emails.txt` — one email address per line. Commit and push.

### 6. Configure countries & keywords
Edit `config.py` — `COUNTRIES` and `KEYWORDS` lists. Add as many as you like; be aware
more combinations = longer run time and more Gemini/scraping calls per day.

### 7. Test it
- Push everything to GitHub.
- Go to the **Actions** tab → "Daily IT Job Market Tracker" → "Run workflow" to trigger
  a manual test run instead of waiting for the schedule.
- Check the run logs for any warnings (e.g. a source getting blocked) and check your
  Google Sheet + inbox afterward.

The schedule is already set to run automatically every day at 06:00 UTC
(edit the `cron` line in `.github/workflows/daily-job-tracker.yml` to change the time).

## Notes & maintenance

- **Scraper fragility**: `python-jobspy` scrapes real websites, which occasionally change
  their page structure or tighten anti-bot defenses. If a source starts returning 0 results
  consistently, check for a new version: `pip install --upgrade python-jobspy`.
- **Rate limits**: if you scrape too many keywords/countries at once you risk temporary
  IP blocks from LinkedIn/Indeed. Start with the current keyword list, and increase
  `RESULTS_PER_SEARCH` gradually rather than all at once.
- **Gemini free tier**: has daily/per-minute request limits. `ANALYSIS_BATCH_SIZE` (15 jobs
  per call) keeps the number of calls reasonable; lower it further if you hit limits, or
  raise it if you have headroom.
- **Local testing**: create a `.env` file (not committed) with the same 4 variables as
  the GitHub secrets, and load them with `python-dotenv` if you want to run `python main.py`
  locally before relying on the scheduled run.
