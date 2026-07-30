"""
Scrapes IT job listings for every (country x keyword) combination defined in config.py,
using the python-jobspy package (covers LinkedIn, Indeed, Glassdoor, Google, ZipRecruiter).

Design notes:
- Each (site, keyword, country) call is wrapped in try/except so one blocked/broken
  source never crashes the whole daily run - it just logs a warning and continues.
- A small delay between calls reduces the chance of getting rate-limited/blocked.
"""

import time
import logging
import pandas as pd
from jobspy import scrape_jobs

from config import COUNTRIES, KEYWORDS, SITES, RESULTS_PER_SEARCH, HOURS_OLD

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("scraper")

DELAY_BETWEEN_CALLS_SECONDS = 3


def scrape_all() -> pd.DataFrame:
    """Runs every configured (country, keyword) search and returns one combined DataFrame."""
    all_frames = []

    for country in COUNTRIES:
        for keyword in KEYWORDS:
            log.info(f"Scraping '{keyword}' in {country['label']} ...")
            try:
                df = scrape_jobs(
                    site_name=SITES,
                    search_term=keyword,
                    google_search_term=f"{keyword} jobs in {country['label']} since last 3 days",
                    location=country["location"],
                    country_indeed=country["country_indeed"],
                    results_wanted=RESULTS_PER_SEARCH,
                    hours_old=HOURS_OLD,
                    linkedin_fetch_description=True,
                )
            except Exception as e:
                # A single broken source/keyword should never kill the whole run.
                log.warning(f"Skipped '{keyword}' / {country['label']}: {e}")
                time.sleep(DELAY_BETWEEN_CALLS_SECONDS)
                continue

            if df is not None and not df.empty:
                df["search_keyword"] = keyword
                df["search_country"] = country["label"]
                all_frames.append(df)
                log.info(f"  -> {len(df)} listings found")
            else:
                log.info("  -> 0 listings found")

            time.sleep(DELAY_BETWEEN_CALLS_SECONDS)

    if not all_frames:
        log.warning("No listings scraped at all this run.")
        return pd.DataFrame()

    combined = pd.concat(all_frames, ignore_index=True)
    log.info(f"Total raw listings scraped: {len(combined)}")
    return combined


def dedupe(df: pd.DataFrame) -> pd.DataFrame:
    """Removes duplicate postings using a company+title key (case/space-insensitive)."""
    if df.empty:
        return df

    df["_dedupe_key"] = (
        df.get("company", "").astype(str).str.strip().str.lower()
        + "||"
        + df.get("title", "").astype(str).str.strip().str.lower()
    )
    before = len(df)
    df = df.drop_duplicates(subset="_dedupe_key", keep="first").drop(columns=["_dedupe_key"])
    log.info(f"Deduped {before} -> {len(df)} listings")
    return df


if __name__ == "__main__":
    raw = scrape_all()
    clean = dedupe(raw)
    print(clean.head())
