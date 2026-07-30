"""
Reads recipient addresses from emails.txt (one per line) and emails the generated
PDF report(s) to all of them, using Gmail SMTP with an App Password
(GMAIL_ADDRESS / GMAIL_APP_PASSWORD secrets).
"""

import os
import smtplib
import logging
import json
from email.message import EmailMessage
from dotenv import load_dotenv
from config import EMAIL_SUBJECT_PREFIX
from datetime import datetime, timedelta

log = logging.getLogger("email_sender")

load_dotenv()

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

def send_reports(pdf_paths: dict[str, str]):
    """
    pdf_paths: {country_label: path_to_pdf}
    Sends ONE email with all country PDFs attached to every recipient in emails.txt.
    """
    recipients = json.loads(os.environ["RECIPIENT_EMAILS"])
    if not recipients:
        return
    if not pdf_paths:
        log.warning("No PDF reports to send")
        return

    sender = os.environ["GMAIL_ADDRESS"]
    password = os.environ["GMAIL_APP_PASSWORD"]

    yesterday = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")

    msg = EmailMessage()
    msg["Subject"] = f"{EMAIL_SUBJECT_PREFIX} - {yesterday}"
    msg["From"] = sender
   # msg["To"] = sender  # Actual recipients set via Bcc
    msg["Bcc"] = ", ".join(recipients)

    countries_list = ", ".join(pdf_paths.keys())
    msg.set_content(
        f"Bonjour,\n\nVoici le rapport d'analyse du marché de l'emploi IT du {yesterday} "
        f"pour: {countries_list}.\n\nLes rapports d'analyse détaillés sont en pièce jointe (PDF).\n\n"
        f"-- Envoi automatique"
    )

    for country_label, path in pdf_paths.items():
        if os.path.exists(path):
            with open(path, "rb") as f:
                msg.add_attachment(
                    f.read(),
                    maintype="application",
                    subtype="pdf",
                    filename=f"analysis_report_{country_label.replace(' ', '_')}_{yesterday}.pdf",
                )

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
        server.login(sender, password)
        server.send_message(msg)

    log.info(f"Sent report email to {len(recipients)} recipient(s) with {len(pdf_paths)} attached PDF(s).")