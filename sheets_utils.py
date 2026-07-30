"""
Handles Google Sheets read/write and advanced custom formatting operations.

Authentication: a Google Cloud service account (JSON key) that has been given
"Editor" access to the target spreadsheet.
"""

import json
import re
import os
from dotenv import load_dotenv
import logging
from datetime import datetime, timedelta
import pandas as pd
import logging
import gspread
import pandas as pd
from google.oauth2.service_account import Credentials


log = logging.getLogger("sheets_utils")

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

load_dotenv()


def _get_client() -> gspread.Client:
    """Retrieves authenticated gspread client."""
    raw = os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
    info = json.loads(raw)
    creds = Credentials.from_service_account_info(info, scopes=SCOPES)
    return gspread.authorize(creds)


def _open_sheet():
    client = _get_client()
    return client.open_by_key(os.environ["GOOGLE_SHEET_ID"])


def _get_or_create_worksheet(spreadsheet, title: str, rows=1000, cols=30):
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title=title, rows=rows, cols=cols)


def clean_header_name(name: str) -> str:
    """Removes special symbols/underscores and formats header to clean Title Case."""
    cleaned = re.sub(r'[^a-zA-Z0-9\s]', ' ', str(name))
    cleaned = " ".join(cleaned.split())
    return cleaned.title()


def get_yesterday_formatted() -> str:
    """Returns yesterday's date formatted as DD/MM/YYYY (e.g. 25/07/2026)."""
    return (datetime.utcnow() - timedelta(days=1)).strftime("%d/%m/%Y")




log = logging.getLogger(__name__)

def filter_yesterday_listings(df: pd.DataFrame) -> pd.DataFrame:
    """
    Handles Multi-Source Date Filtering (LinkedIn, Indeed, Google Jobs).
    Keeps only listings posted yesterday and stamps missing/relative dates cleanly.
    """
    if df.empty:
        return df

    date_col = 'Date Posted' if 'Date Posted' in df.columns else 'date_posted'
    if date_col not in df.columns:
        return df

    # Target yesterday's date string (e.g. "2026-07-28")
    yesterday = datetime.utcnow() - timedelta(days=1)
    yesterday_str = yesterday.strftime("%Y-%m-%d")

    def is_yesterday(val):
        # 1. Missing/NaN (LinkedIn fresh <24h posts) -> KEEP
        if pd.isna(val) or str(val).strip() == "" or str(val).lower() == "nan":
            return True
        
        val_str = str(val).strip().lower()

        # 2. Relative dates (Google Jobs / Indeed relative strings) -> KEEP
        if any(keyword in val_str for keyword in ["1 day ago", "yesterday", "hours", "today", "just now"]):
            return True
        
        # 3. Explicit Datetime strings (e.g. "2026-07-28" or "2026-07-28T10:00:00Z")
        try:
            parsed = pd.to_datetime(val_str, errors="coerce")
            if pd.notna(parsed) and parsed.strftime("%Y-%m-%d") == yesterday_str:
                return True
        except Exception:
            pass

        # 4. Explicit older dates (e.g. "2026-07-27", "2 days ago") -> REJECT
        return False

    # Apply multi-platform filter
    mask = df[date_col].apply(is_yesterday)
    filtered_df = df[mask].copy()

    # Clean date output for Google Sheets
    filtered_df[date_col] = yesterday_str

    log.info(
        f"Multi-source filter complete: Kept {len(filtered_df)} listings for {yesterday_str} "
        f"(Discarded {len(df) - len(filtered_df)} older listings)."
    )

    return filtered_df

def style_data_worksheet(ws: gspread.Worksheet, num_rows: int, num_cols: int):
    """
    Styles raw data sheet:
    - Double Header Height (42px) with Slate Navy Blue fill & Centered text.
    - Uniform column width (200px per column).
    - Standard Body Row height (21px), left-aligned.
    - SOLID BLACK BORDERS across all cells.
    - NO FROZEN ROW (Removes thick gray line).
    """
    sheet_id = ws.id
    black_color = {"red": 0.0, "green": 0.0, "blue": 0.0}

    requests = [
        # Set Header Row Height to Double (42px)
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "ROWS",
                    "startIndex": 0,
                    "endIndex": 1
                },
                "properties": {"pixelSize": 42},
                "fields": "pixelSize"
            }
        },
        # Set Data Body Row Heights (21px)
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "ROWS",
                    "startIndex": 1,
                    "endIndex": max(num_rows, 2)
                },
                "properties": {"pixelSize": 21},
                "fields": "pixelSize"
            }
        },
        # Uniform Column Widths (~200px)
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": 0,
                    "endIndex": num_cols
                },
                "properties": {"pixelSize": 200},
                "fields": "pixelSize"
            }
        },
        # Header Styling (Slate Navy Blue, Bold White, Centered)
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": num_cols
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": {"red": 0.15, "green": 0.22, "blue": 0.35},
                        "textFormat": {
                            "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
                            "fontSize": 11,
                            "bold": True,
                            "fontFamily": "Arial"
                        },
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE",
                        "wrapStrategy": "WRAP"
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)"
            }
        },
        # Data Body Formatting
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 1,
                    "endRowIndex": max(num_rows, 2),
                    "startColumnIndex": 0,
                    "endColumnIndex": num_cols
                },
                "cell": {
                    "userEnteredFormat": {
                        "textFormat": {"fontSize": 10, "fontFamily": "Arial"},
                        "horizontalAlignment": "LEFT",
                        "verticalAlignment": "MIDDLE",
                        "wrapStrategy": "CLIP"
                    }
                },
                "fields": "userEnteredFormat(textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)"
            }
        },
        # Full Black Grid Borders
        {
            "updateBorders": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": max(num_rows, 2),
                    "startColumnIndex": 0,
                    "endColumnIndex": num_cols
                },
                "top": {"style": "SOLID", "color": black_color},
                "bottom": {"style": "SOLID", "color": black_color},
                "left": {"style": "SOLID", "color": black_color},
                "right": {"style": "SOLID", "color": black_color},
                "innerHorizontal": {"style": "SOLID", "color": black_color},
                "innerVertical": {"style": "SOLID", "color": black_color}
            }
        },
        # Unfreeze Header Row (Removes Gray Line)
        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"frozenRowCount": 0}
                },
                "fields": "gridProperties.frozenRowCount"
            }
        }
    ]

    ws.spreadsheet.batch_update({"requests": requests})


def style_analysis_worksheet(ws: gspread.Worksheet, rows_data: list[list[str]]):
    """
    Styles Analysis Tab with dynamic table width detection & Solid Black Borders:
    - Merges Section Titles matching ONLY the exact active column count of each table.
    - Solid Black borders for every title, header, and data cell.
    - Table Headers set to Double Height (42px) with Slate Navy Blue fill & Centered text.
    """
    sheet_id = ws.id
    num_rows = len(rows_data)
    if num_rows == 0:
        return

    black_color = {"red": 0.0, "green": 0.0, "blue": 0.0}
    requests = []

    def get_table_width(header_row_idx: int) -> int:
        if header_row_idx < len(rows_data):
            row = rows_data[header_row_idx]
            non_empty = [i for i, val in enumerate(row) if str(val).strip() != ""]
            return max(non_empty) + 1 if non_empty else 1
        return 1

    # Base Column Widths (180px per column)
    max_cols = max(len(r) for r in rows_data)
    requests.append({
        "updateDimensionProperties": {
            "range": {
                "sheetId": sheet_id,
                "dimension": "COLUMNS",
                "startIndex": 0,
                "endIndex": max_cols
            },
            "properties": {"pixelSize": 180},
            "fields": "pixelSize"
        }
    })

    # Dynamic Table Formatting with Solid Black Borders
    for idx, row in enumerate(rows_data):
        first_val = str(row[0]).strip() if row and len(row) > 0 else ""

        if first_val.startswith("---"):
            table_cols = get_table_width(idx + 1)

            # Merge section title across table columns
            requests.append({
                "mergeCells": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": table_cols
                    },
                    "mergeType": "MERGE_ALL"
                }
            })
            # Section Title Format
            requests.append({
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": table_cols
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "backgroundColor": {"red": 0.08, "green": 0.18, "blue": 0.27},
                            "textFormat": {
                                "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
                                "fontSize": 12,
                                "bold": True,
                                "fontFamily": "Arial"
                            },
                            "horizontalAlignment": "CENTER",
                            "verticalAlignment": "MIDDLE"
                        }
                    },
                    "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)"
                }
            })
            requests.append({
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": idx,
                        "endIndex": idx + 1
                    },
                    "properties": {"pixelSize": 35},
                    "fields": "pixelSize"
                }
            })
            # Solid Black Border for Section Title
            requests.append({
                "updateBorders": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": table_cols
                    },
                    "top": {"style": "SOLID", "color": black_color},
                    "bottom": {"style": "SOLID", "color": black_color},
                    "left": {"style": "SOLID", "color": black_color},
                    "right": {"style": "SOLID", "color": black_color}
                }
            })

        elif first_val in ["Job Title", "Degree Required", "Degree Level", "Field / Sector", "Technology", "Field / Niche"]:
            table_cols = get_table_width(idx)

            # Table Header Format
            requests.append({
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": table_cols
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "backgroundColor": {"red": 0.22, "green": 0.32, "blue": 0.45},
                            "textFormat": {
                                "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
                                "fontSize": 11,
                                "bold": True,
                                "fontFamily": "Arial"
                            },
                            "horizontalAlignment": "CENTER",
                            "verticalAlignment": "MIDDLE",
                            "wrapStrategy": "WRAP"
                        }
                    },
                    "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)"
                }
            })
            requests.append({
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": idx,
                        "endIndex": idx + 1
                    },
                    "properties": {"pixelSize": 42},
                    "fields": "pixelSize"
                }
            })
            # Solid Black Borders for Table Headers
            requests.append({
                "updateBorders": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": table_cols
                    },
                    "top": {"style": "SOLID", "color": black_color},
                    "bottom": {"style": "SOLID", "color": black_color},
                    "left": {"style": "SOLID", "color": black_color},
                    "right": {"style": "SOLID", "color": black_color},
                    "innerHorizontal": {"style": "SOLID", "color": black_color},
                    "innerVertical": {"style": "SOLID", "color": black_color}
                }
            })

        elif first_val != "":
            row_cols = max([i for i, val in enumerate(row) if str(val).strip() != ""] or [0]) + 1

            requests.append({
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": row_cols
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"fontSize": 10, "fontFamily": "Arial"},
                            "horizontalAlignment": "CENTER",
                            "verticalAlignment": "MIDDLE",
                            "wrapStrategy": "CLIP"
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)"
                }
            })
            requests.append({
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": idx,
                        "endIndex": idx + 1
                    },
                    "properties": {"pixelSize": 21},
                    "fields": "pixelSize"
                }
            })
            # Solid Black Borders for Data Cells
            requests.append({
                "updateBorders": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": idx,
                        "endRowIndex": idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": row_cols
                    },
                    "top": {"style": "SOLID", "color": black_color},
                    "bottom": {"style": "SOLID", "color": black_color},
                    "left": {"style": "SOLID", "color": black_color},
                    "right": {"style": "SOLID", "color": black_color},
                    "innerHorizontal": {"style": "SOLID", "color": black_color},
                    "innerVertical": {"style": "SOLID", "color": black_color}
                }
            })

    ws.spreadsheet.batch_update({"requests": requests})


def save_raw_listings(df: pd.DataFrame, country_label: str):
    """Saves raw listings to tab named e.g. '25/07/2026 US'."""
    df = filter_yesterday_listings(df)

    if df.empty:
        log.info(f"No listings found for yesterday's date ({country_label}). Skipping.")
        return

    spreadsheet = _open_sheet()
    date_str = get_yesterday_formatted()
    sheet_title = f"{date_str} {country_label}"

    ws = _get_or_create_worksheet(spreadsheet, sheet_title)

    keep_cols = [c for c in [
        "title", "company", "location", "job_url", "site", "date_posted",
        "job_type", "is_remote", "min_amount", "max_amount", "currency",
        "search_keyword", "description",
    ] if c in df.columns]

    export_df = df[keep_cols].fillna("").astype(str)
    clean_headers = [clean_header_name(c) for c in export_df.columns]

    ws.clear()
    data_to_write = [clean_headers] + export_df.values.tolist()
    ws.update(data_to_write, value_input_option="RAW")

    style_data_worksheet(ws, num_rows=len(data_to_write), num_cols=len(clean_headers))
    log.info(f"Saved and styled raw listings in tab: '{sheet_title}'")


def append_analysis(country_label: str, summary_rows: list[list[str]]):
    """Appends formatted analysis summary into tab named e.g. '25/07/2026 US - Analysis'."""
    spreadsheet = _open_sheet()
    date_str = get_yesterday_formatted()
    sheet_title = f"{date_str} {country_label} - Analysis"

    ws = _get_or_create_worksheet(spreadsheet, sheet_title)
    ws.clear()

    # Write summary block directly
    ws.update(summary_rows, value_input_option="RAW")

    # Apply specialized Analysis Tab styling
    style_analysis_worksheet(ws, summary_rows)
    log.info(f"Saved and styled analysis in tab: '{sheet_title}'")


def save_analysis(country_label: str, summary_rows: list[list[str]]):
    """Alias for append_analysis to guarantee complete function backward-compatibility."""
    return append_analysis(country_label, summary_rows)