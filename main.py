"""
Entry point for the daily IT job market tracking run.
"""

import logging
import tempfile
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables (.env) before importing modules that initialize API clients
load_dotenv()

from config import COUNTRIES
from scraper import scrape_all, dedupe
from sheets_utils import save_raw_listings, append_analysis, filter_yesterday_listings
from analyzer import classify_jobs, build_summary_rows
from report_generator import build_pdf_report
from email_sender import send_reports

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("main")


def run():
    log.info("=== Starting daily IT job market tracking run ===")

    # 1. Scrape and Deduplicate by Company + Title
    raw_all = scrape_all()
    clean_all = dedupe(raw_all)

    if clean_all.empty:
        log.warning("Nothing scraped this run - stopping early.")
        return

    pdf_paths = {}
    tmp_dir = Path(tempfile.mkdtemp())

    for country in COUNTRIES:
        label = country["label"]

        if "search_country" not in clean_all.columns:
            log.error("Column 'search_country' missing in scraped data - skipping filtering.")
            continue

        country_df = clean_all[clean_all["search_country"] == label].reset_index(drop=True)

        # Strictly filter for unique listings posted on target date (yesterday)
        filtered_df = filter_yesterday_listings(country_df).reset_index(drop=True)

        if filtered_df.empty:
            log.info(f"No valid new listings for {label} this run - skipping.")
            continue

        log.info(f"--- Processing {label}: {len(filtered_df)} unique clean listings ---")

        try:
            # Step 3: Raw listings -> Google Sheets
            save_raw_listings(filtered_df, label)

            # Step 4: AI classification on CLEAN filtered data only
            classified = classify_jobs(filtered_df)

            # Step 5: Build & append analysis snapshot matching ONLY the filtered jobs
            summary_rows = build_summary_rows(classified)
            append_analysis(label, summary_rows)

            # Step 6: Build PDF report matching the exact Google Sheets summary tables
            pdf_path = tmp_dir / f"{label.replace(' ', '_')}_report.pdf"
            
            # Pass summary_rows to match the updated PDF generator layout
            build_pdf_report(label, summary_rows, str(pdf_path))
            
            pdf_paths[label] = str(pdf_path)
            log.info(f"PDF report built successfully: {pdf_path}")

        except Exception as e:
            log.error(f"Failed processing run for country {label}: {e}", exc_info=True)
            continue

    # Step 7: Email reports if any PDFs were successfully rendered
    if pdf_paths:
        log.info(f"Sending out email report for {len(pdf_paths)} countries...")
        send_reports(pdf_paths)
    else:
        log.warning("No PDF reports were generated to send.")

    log.info("=== Run complete ===")


if __name__ == "__main__":
    run()