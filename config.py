"""
Central configuration for the IT job market tracker.
Edit COUNTRIES and KEYWORDS to control what gets scraped every run.
"""

# --- Countries to scan ---
# "location" must be a string jobspy understands (city, region or country name).
# "country_indeed" is required by jobspy for Indeed/Glassdoor (uses their country codes).
COUNTRIES = [
  {"label": "Morocco", "location": "Morocco", "country_indeed": "Morocco"},
  {"label": "Germany", "location": "Germany", "country_indeed": "Germany"}
]

# --- IT-related keywords to search for, per country ---
# Keep this list focused - each keyword x each site x each country = one search call.
KEYWORDS = [
  "software engineer",
  "machine learning",
  "data scientist",
  "data engineer",
  "devops",
  "full stack developer",
  "backend developer",
  "frontend developer",
  "cybersecurity"
]

# --- Sites jobspy will query --- ,
# Options supported by python-jobspy: "linkedin", "indeed", "glassdoor", "google", "zip_recruiter"
SITES = ["linkedin", "indeed", "google"]

# How many results to request per (site, keyword, country) combination.
# Keep conservative to avoid rate-limit bans - increase gradually once stable.
RESULTS_PER_SEARCH = 5000

# How many hours old a listing can be to still be included (jobspy hours_old param)
HOURS_OLD = 72

# --- Gemini AI analysis ---
GEMINI_MODEL = "gemini-3.1-flash-lite"
# How many jobs to send to Gemini per API call (keeps prompts small & reliable)
ANALYSIS_BATCH_SIZE = 5

# --- Email ---
EMAIL_SUBJECT_PREFIX = "Rapport veille emploi IT"