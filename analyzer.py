"""
Updated Job Market Analyzer Script
----------------------------------
Parses job descriptions using Gemini API via the `google-genai` SDK in batched API calls.
Reduces token overhead and avoids API rate-limits while extracting structured technical metrics.
Categorizes roles strictly into defined domains without fallback to generic 'Other'.
"""

import logging
import json
import os
import re
import time
from collections import Counter
import pandas as pd
from google import genai
from google.genai import types
from google.genai.errors import APIError
from config import GEMINI_MODEL, ANALYSIS_BATCH_SIZE

log = logging.getLogger("analyzer")

# Initialize Gemini Client (automatically reads GEMINI_API_KEY from environment)
client = genai.Client()


def parse_experience_value(val):
    """
    Cleans raw experience strings/values to handle scraping artifacts.
    Returns float if numeric, or None if unstated/unspecified.
    """
    if val is None:
        return None

    if isinstance(val, (int, float)):
        return float(val)

    s_val = str(val).strip()
    if s_val.lower() in ["not specified", "unspecified", "none", "n/a", "null", ""]:
        return None

    # Match artifacts like 2./5 or 2/5 and normalize to 2.5
    match = re.search(r"(\d+)\.\/(\d+)", s_val)
    if match:
        return float(f"{match.group(1)}.{match.group(2)}")

    match_slash = re.search(r"(\d+)\/(\d+)", s_val)
    if match_slash:
        return float(f"{match_slash.group(1)}.{match_slash.group(2)}")

    # Standard float extraction
    match_num = re.search(r"\d+(?:\.\d+)?", s_val)
    if match_num:
        try:
            return float(match_num.group(0))
        except ValueError:
            return None

    return None


# Comprehensive canonical lookup dictionary.
# Strictly maps raw variants to specific domain buckets without using "Other".
FIELD_ALIASES = {
    # Software Engineering & General Systems
    "software engineering": "Software Engineering",
    "systems engineering": "Software Engineering",
    "engineering": "Software Engineering",
    "software development": "Software Engineering",

    # Frontend
    "frontend": "Frontend",
    "frontend engineering": "Frontend",
    "front-end": "Frontend",
    "front end": "Frontend",

    # Backend
    "backend": "Backend",
    "backend engineering": "Backend",
    "backend & devops": "Backend",
    "back-end": "Backend",
    "back end": "Backend",

    # Full Stack
    "full stack": "Full Stack",
    "full-stack": "Full Stack",
    "fullstack": "Full Stack",
    "fullstack engineering": "Full Stack",

    # Mobile
    "mobile": "Mobile",
    "mobile engineering": "Mobile",
    "mobile development": "Mobile",

    # Data & AI
    "data & ai": "Data & AI",
    "data and ai": "Data & AI",
    "data engineering": "Data & AI",
    "data science": "Data & AI",
    "ai": "Data & AI",
    "ml": "Data & AI",
    "machine learning": "Data & AI",

    # DevOps & Cloud
    "devops & cloud": "DevOps & Cloud",
    "devops": "DevOps & Cloud",
    "cloud": "DevOps & Cloud",
    "automation engineering": "DevOps & Cloud",
    "site reliability engineering": "DevOps & Cloud",
    "sre": "DevOps & Cloud",

    # Cybersecurity
    "cybersecurity": "Cybersecurity",
    "cyber security": "Cybersecurity",
    "it security": "Cybersecurity",
    "security engineering": "Cybersecurity",
    "identity & access management": "Cybersecurity",
    "identity and access management": "Cybersecurity",
    "iam": "Cybersecurity",
    "it audit": "Cybersecurity",
    "it-audit": "Cybersecurity",

    # QA & Testing
    "qa & testing": "QA & Testing",
    "qa": "QA & Testing",
    "testing": "QA & Testing",
    "quality engineering": "QA & Testing",
    "quality assurance": "QA & Testing",

    # Embedded & Hardware
    "embedded & hardware": "Embedded & Hardware",
    "embedded software engineering": "Embedded & Hardware",
    "embedded systems": "Embedded & Hardware",
    "firmware engineering": "Embedded & Hardware",
    "hardware engineering": "Embedded & Hardware",
    "robotics & control engineering": "Embedded & Hardware",
    "robotics": "Embedded & Hardware",

    # Industrial & Manufacturing
    "industrial & manufacturing engineering": "Industrial & Manufacturing Engineering",
    "industrial engineering": "Industrial & Manufacturing Engineering",
    "manufacturing engineering": "Industrial & Manufacturing Engineering",
    "method engineer": "Industrial & Manufacturing Engineering",
    "methods engineer": "Industrial & Manufacturing Engineering",
    "methods engineering": "Industrial & Manufacturing Engineering",
    "process engineering": "Industrial & Manufacturing Engineering",
    "industrialization engineer": "Industrial & Manufacturing Engineering",
    "mechanical engineering": "Industrial & Manufacturing Engineering",

    # IT Support & Operations
    "it support & operations": "IT Support & Operations",
    "it administration": "IT Support & Operations",
    "it operations": "IT Support & Operations",
    "it support": "IT Support & Operations",
    "operations": "IT Support & Operations",
    "system administration": "IT Support & Operations",
    "systems administration": "IT Support & Operations",
    "networking": "IT Support & Operations",

    # Customer & Technical Support
    "customer & technical support": "Customer & Technical Support",
    "customer success": "Customer & Technical Support",
    "customer support": "Customer & Technical Support",
    "technical support": "Customer & Technical Support",

    # Product & Design
    "product & design": "Product & Design",
    "product design": "Product & Design",
    "product management": "Product & Design",
    "ux design": "Product & Design",
    "ui design": "Product & Design",

    # Sales & Business
    "sales & business": "Sales & Business",
    "business development": "Sales & Business",
    "sales & account management": "Sales & Business",

    # Consulting
    "consulting": "Consulting",
    "technology consulting": "Consulting",
    "it consulting": "Consulting",

    # Strict fallback for explicit "other" inputs
    "other": "Software Engineering",
    "not specified": "Not specified",
}


def normalize_field(field) -> str:
    """
    Normalizes raw field strings into canonical buckets.
    Intercepts any 'other' strings and maps them safely to 'Software Engineering'.
    """
    if not field or not isinstance(field, str):
        return "Not specified"
    
    key = field.strip().lower()
    if key == "other":
        return "Software Engineering"
        
    return FIELD_ALIASES.get(key, field.strip())


def classify_job_batch(batch_descriptions: list[str], max_retries: int = 3) -> list[dict]:
    """
    Calls Gemini API with a batch of job descriptions to classify them in a single call.
    Drastically reduces token usage and API latency compared to per-job requests.
    """
    default_res = {
        "education_level": "Not specified",
        "min_experience_years": None,
        "field": "Software Engineering",
        "tech_stack": [],
        "soft_skills": []
    }

    if not batch_descriptions:
        return []

    # Prepare formatted input payload
    formatted_jobs = []
    for idx, desc in enumerate(batch_descriptions):
        clean_desc = desc.strip() if isinstance(desc, str) and len(desc.strip()) >= 20 else "No description provided."
        formatted_jobs.append(f"--- JOB ID {idx} ---\n{clean_desc}")

    joined_descriptions = "\n\n".join(formatted_jobs)

    prompt = f"""
Analyze the following list of {len(batch_descriptions)} job descriptions and extract key technical metrics for EACH job in the exact input order.

Job Descriptions:
{joined_descriptions}

Instructions:
- Return a JSON array of objects containing exactly {len(batch_descriptions)} items corresponding to JOB ID 0 to {len(batch_descriptions) - 1}.
- education_level: Choose ONLY from ["Bac+2", "Bac+3 / Bachelor", "Bac+5 / Master", "Not specified"].
- min_experience_years: Minimum required experience in numeric years (e.g., 0, 1, 2.5, 3, 5). 
  IMPORTANT: If experience is not explicitly mentioned or requested in the text, return null.
- field: Classify into the MOST precise engineering or technical category from this exact list (DO NOT use "Other", generic terms, or invent new ones):
  ["Software Engineering", "Frontend", "Backend", "Full Stack", "Mobile", "Data & AI",
   "DevOps & Cloud", "Cybersecurity", "QA & Testing", "Embedded & Hardware",
   "Industrial & Manufacturing Engineering", "IT Support & Operations",
   "Customer & Technical Support", "Product & Design", "Sales & Business", "Consulting", "Not specified"]
- tech_stack: List of extracted programming languages, frameworks, databases, and cloud tools.
- soft_skills: List of soft skills or operational traits required.

Return ONLY a valid JSON array of objects matching this exact structure:
[
  {{
    "education_level": "Bac+3 / Bachelor",
    "min_experience_years": 2.5,
    "field": "Software Engineering",
    "tech_stack": ["React", "TypeScript", "Next.js"],
    "soft_skills": ["Problem Solving", "Autonomy"]
  }}
]
"""

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1
                )
            )

            raw_text = response.text.strip()

            if raw_text.startswith("```"):
                raw_text = re.sub(r"^```(?:json)?\n?", "", raw_text)
                raw_text = re.sub(r"\n?```$", "", raw_text).strip()

            batch_data = json.loads(raw_text)

            if isinstance(batch_data, list):
                # Clean min_experience_years and field across all returned batch items
                for item in batch_data:
                    if isinstance(item, dict):
                        item["min_experience_years"] = parse_experience_value(item.get("min_experience_years"))
                        item["field"] = normalize_field(item.get("field"))
                
                # Fill missing entries if LLM outputs fewer items than expected
                while len(batch_data) < len(batch_descriptions):
                    batch_data.append(default_res.copy())

                return batch_data[:len(batch_descriptions)]

        except APIError as e:
            if getattr(e, 'code', None) == 429 or "429" in str(e):
                wait_time = 15 * attempt
                log.warning(f"Rate limit reached (429). Retrying in {wait_time}s... (Attempt {attempt}/{max_retries})")
                time.sleep(wait_time)
            else:
                log.error(f"API Error during batch classification: {e}")
                break

        except Exception as e:
            log.error(f"Failed to parse batch classification output: {e}")
            break

    # Fallback default values if batch fails completely
    return [default_res.copy() for _ in batch_descriptions]


def classify_jobs(df: pd.DataFrame) -> pd.DataFrame:
    """
    Executes AI classification on DataFrame using chunked batch processing and attaches parsed metadata.
    """
    if df.empty:
        return df

    classified = df.copy()

    column_mappings = {
        'Title': 'title',
        'Company': 'company',
        'Location': 'location',
        'Description': 'description'
    }
    for old_col, new_col in column_mappings.items():
        if old_col in classified.columns and new_col not in classified.columns:
            classified[new_col] = classified[old_col]

    education_levels = []
    min_experiences = []
    fields = []
    tech_stacks = []
    soft_skills_list = []

    descriptions = classified['description'].tolist() if 'description' in classified.columns else []
    total_jobs = len(descriptions)

    log.info(f"Classifying {total_jobs} job listings with Gemini in batches of {ANALYSIS_BATCH_SIZE}...")

    # Iterate through DataFrame in chunks of ANALYSIS_BATCH_SIZE
    for i in range(0, total_jobs, ANALYSIS_BATCH_SIZE):
        batch = descriptions[i : i + ANALYSIS_BATCH_SIZE]
        batch_num = (i // ANALYSIS_BATCH_SIZE) + 1
        total_batches = (total_jobs + ANALYSIS_BATCH_SIZE - 1) // ANALYSIS_BATCH_SIZE
        
        log.info(f"Processing batch {batch_num}/{total_batches} ({len(batch)} jobs)...")
        extracted_batch = classify_job_batch(batch)

        for extracted in extracted_batch:
            education_levels.append(extracted.get('education_level', 'Not specified'))
            min_experiences.append(parse_experience_value(extracted.get('min_experience_years')))
            fields.append(normalize_field(extracted.get('field', 'Software Engineering')))
            tech_stacks.append(extracted.get('tech_stack', []))
            soft_skills_list.append(extracted.get('soft_skills', []))

        # Brief rate limiter protection between batches
        time.sleep(1)

    classified['education_level'] = education_levels
    classified['min_experience_years'] = min_experiences
    classified['field'] = fields
    classified['tech_stack'] = tech_stacks
    classified['soft_skills'] = soft_skills_list

    return classified


def build_summary_rows(classified_df: pd.DataFrame) -> list[list[str]]:
    """
    Formats classified dataset into structured summary rows for Google Sheets upload.
    Handles 'Not specified' experience gracefully across all matrices.
    """
    summary_rows = []
    total_jobs = len(classified_df) if len(classified_df) > 0 else 1

    # --- SECTION 1: Unified Data Extraction Table ---
    summary_rows.append(["--- 1. UNIFIED DATA EXTRACTION TABLE ---", "", "", "", "", ""])
    summary_rows.append([
        "Job Title", "Company & Location", "Field / Niche", 
        "Degree Req", "Min Exp (Yrs)", "Key Technologies"
    ])

    for idx, row in classified_df.iterrows():
        tech_list = row.get('tech_stack', [])
        tech_str = ", ".join(tech_list) if isinstance(tech_list, list) else str(tech_list)
        
        company = str(row.get('company', row.get('Company', '')))
        location = str(row.get('location', row.get('Location', '')))
        company_loc = f"{company} ({location})" if location else company

        exp_val = row.get('min_experience_years')
        exp_str = f"{exp_val}+ yrs" if exp_val is not None and pd.notna(exp_val) else "Not specified"

        summary_rows.append([
            str(row.get('title', row.get('Title', 'N/A'))),
            company_loc,
            str(row.get('field', 'Software Engineering')),
            str(row.get('education_level', 'Not specified')),
            exp_str,
            tech_str
        ])

    summary_rows.append(["", "", "", "", "", ""])  # Spacer row

    # --- SECTION 2: Degree vs. Experience Matrix ---
    summary_rows.append(["--- 2. DEGREE VS. EXPERIENCE MATRIX ---", "", "", "", "", "", ""])
    summary_rows.append(["Degree Required", "0-2 Years (Junior)", ">2-5 Years (Mid)", ">5 Years (Senior)", "Not Specified (Exp)", "Total Jobs", ""])

    degrees = ["Bac+2", "Bac+3 / Bachelor", "Bac+5 / Master", "Not specified"]
    tot_0_2 = tot_2_5 = tot_5 = tot_none = tot_all = 0

    for deg in degrees:
        deg_group = classified_df[classified_df['education_level'] == deg] if 'education_level' in classified_df.columns else pd.DataFrame()
        
        if not deg_group.empty:
            c_0_2 = len(deg_group[deg_group['min_experience_years'].apply(lambda x: x is not None and pd.notna(x) and x <= 2.0)])
            c_2_5 = len(deg_group[deg_group['min_experience_years'].apply(lambda x: x is not None and pd.notna(x) and 2.0 < x <= 5.0)])
            c_5 = len(deg_group[deg_group['min_experience_years'].apply(lambda x: x is not None and pd.notna(x) and x > 5.0)])
            c_none = len(deg_group[deg_group['min_experience_years'].apply(lambda x: x is None or pd.isna(x))])
        else:
            c_0_2 = c_2_5 = c_5 = c_none = 0

        c_tot = len(deg_group)

        tot_0_2 += c_0_2
        tot_2_5 += c_2_5
        tot_5 += c_5
        tot_none += c_none
        tot_all += c_tot

        summary_rows.append([deg, str(c_0_2), str(c_2_5), str(c_5), str(c_none), str(c_tot), ""])

    summary_rows.append(["Total", str(tot_0_2), str(tot_2_5), str(tot_5), str(tot_none), str(tot_all), ""])
    summary_rows.append(["", "", "", "", "", "", ""])  # Spacer row

    # --- SECTION 3: Degree Breakdown ---
    summary_rows.append(["--- 3. DEGREE BREAKDOWN ---", "", "", "", "", ""])
    summary_rows.append(["Degree Level", "Count", "Percentage", "", "", ""])

    deg_counts = classified_df['education_level'].value_counts() if 'education_level' in classified_df.columns else {}
    for deg, cnt in deg_counts.items():
        pct = (cnt / total_jobs) * 100
        summary_rows.append([str(deg), str(cnt), f"{pct:.1f}%", "", "", ""])

    summary_rows.append(["", "", "", "", "", ""])  # Spacer row

    # --- SECTION 4: Field / Niche Breakdown ---
    summary_rows.append(["--- 4. FIELD / NICHE BREAKDOWN ---", "", "", "", "", ""])
    summary_rows.append(["Field / Sector", "Count", "Percentage", "", "", ""])

    field_counts = classified_df['field'].value_counts() if 'field' in classified_df.columns else {}
    for fld, cnt in field_counts.items():
        pct = (cnt / total_jobs) * 100
        summary_rows.append([str(fld), str(cnt), f"{pct:.1f}%", "", "", ""])

    summary_rows.append(["", "", "", "", "", ""])  # Spacer row

    # --- SECTION 5: Field vs. Degree & Experience Cross-Analysis ---
    summary_rows.append(["--- 5. FIELD SENIORITY & EDUCATION MATRIX ---", "", "", "", "", "", "", "", "", ""])
    summary_rows.append([
        "Field / Niche", "Total Jobs", "Bac+2", "Bac+3/Bachelor", 
        "Bac+5/Master", "Not Specified (Degree)", "0-2 Yrs (Junior)", ">2-5 Yrs (Mid)", ">5 Yrs (Senior)", "Not Specified (Exp)"
    ])

    if 'field' in classified_df.columns and not classified_df.empty:
        # Get unique fields sorted by job count (descending)
        field_order = classified_df['field'].value_counts().index.tolist()
        
        for fld in field_order:
            fld_df = classified_df[classified_df['field'] == fld]
            f_tot = len(fld_df)
            
            b2 = len(fld_df[fld_df['education_level'] == 'Bac+2'])
            b3 = len(fld_df[fld_df['education_level'] == 'Bac+3 / Bachelor'])
            b5 = len(fld_df[fld_df['education_level'] == 'Bac+5 / Master'])
            b_none = len(fld_df[fld_df['education_level'] == 'Not specified'])

            exp_0_2 = len(fld_df[fld_df['min_experience_years'].apply(lambda x: x is not None and pd.notna(x) and x <= 2.0)])
            exp_2_5 = len(fld_df[fld_df['min_experience_years'].apply(lambda x: x is not None and pd.notna(x) and 2.0 < x <= 5.0)])
            exp_5_plus = len(fld_df[fld_df['min_experience_years'].apply(lambda x: x is not None and pd.notna(x) and x > 5.0)])
            exp_none = len(fld_df[fld_df['min_experience_years'].apply(lambda x: x is None or pd.isna(x))])

            summary_rows.append([
                str(fld), str(f_tot), str(b2), str(b3), 
                str(b5), str(b_none), str(exp_0_2), str(exp_2_5), str(exp_5_plus), str(exp_none)
            ])

    summary_rows.append(["", "", "", "", "", "", "", "", "", ""])  # Spacer row

    # --- SECTION 6: Technology Stack Breakdown ---
    summary_rows.append(["--- 6. REQUIRED TECHNOLOGY STACK BREAKDOWN ---", "", "", "", "", ""])
    summary_rows.append(["Technology", "Count", "Percentage", "", "", ""])

    tech_counter = Counter()
    if 'tech_stack' in classified_df.columns:
        for t_list in classified_df['tech_stack']:
            if isinstance(t_list, list):
                tech_counter.update(t_list)

    for tech, cnt in tech_counter.most_common():
        pct = (cnt / total_jobs) * 100
        summary_rows.append([str(tech), str(cnt), f"{pct:.1f}%", "", "", ""])

    return summary_rows