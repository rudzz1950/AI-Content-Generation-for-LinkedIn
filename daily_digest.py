"""One scheduled Physical AI research-to-email run (no LinkedIn posting)."""
import json
import html
from contextlib import closing
import logging
import os
import smtplib
import sqlite3
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from review_app import ATOM, NoRedirect, paper_id

LOG = logging.getLogger("daily_digest")
QUERY = '(cat:cs.RO OR cat:cs.AI OR cat:cs.CV) AND ("robot" OR "embodied" OR "manipulation" OR "vision-language-action")'
DB = Path(os.environ.get("DIGEST_DB_PATH", "data/digest.sqlite3"))


def settings():
    provider = os.environ.get("EMAIL_PROVIDER", "smtp").lower()
    if provider not in ("smtp", "mailercloud"):
        raise ValueError("EMAIL_PROVIDER must be smtp or mailercloud")
    required = ("OPENAI_API_KEY", "EMAIL_FROM", "EMAIL_TO") + (("MAILERCLOUD_API_KEY",) if provider == "mailercloud" else ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ValueError("Missing configuration: " + ", ".join(missing))
    return {**{key: os.environ[key] for key in required}, "EMAIL_PROVIDER": provider}


def fetch_candidates():
    query = urllib.parse.urlencode({"search_query": QUERY, "start": 0, "max_results": 50,
                                   "sortBy": "submittedDate", "sortOrder": "descending"})
    req = urllib.request.Request("https://export.arxiv.org/api/query?" + query,
                                 headers={"User-Agent": "PhysicalAIResearchDigest/0.1"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as response:
        content = response.read(2_000_001)
    if len(content) > 2_000_000:
        raise ValueError("arXiv response too large")
    cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    papers = []
    for entry in ET.fromstring(content).findall(ATOM + "entry"):
        try:
            source = entry.findtext(ATOM + "id", "").replace("http://arxiv.org/", "https://arxiv.org/", 1)
            ident = paper_id(source)
            published = entry.findtext(ATOM + "published", "")
            timestamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
            title = " ".join(entry.findtext(ATOM + "title", "").split())
            abstract = " ".join(entry.findtext(ATOM + "summary", "").split())
            if timestamp >= cutoff and title and abstract:
                papers.append({"id": ident, "title": title, "abstract": abstract,
                               "published": published, "url": "https://arxiv.org/abs/" + ident})
        except (ValueError, TypeError):
            continue
    return papers


def database():
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        import psycopg
        # Supabase connections must verify the server certificate.
        conn = psycopg.connect(database_url, sslmode="verify-full", connect_timeout=10)
        conn.execute("CREATE TABLE IF NOT EXISTS public.deliveries (paper_id TEXT PRIMARY KEY, status TEXT NOT NULL, draft TEXT NOT NULL, created_at TEXT NOT NULL)")
        conn.execute("ALTER TABLE public.deliveries ENABLE ROW LEVEL SECURITY")
        conn.commit()
        return conn
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=5)
    conn.execute("CREATE TABLE IF NOT EXISTS deliveries (paper_id TEXT PRIMARY KEY, status TEXT NOT NULL, draft TEXT NOT NULL, created_at TEXT NOT NULL)")
    conn.commit()
    return conn


def generate(paper, key):
    prompt = ("Write a concise educational LinkedIn draft about the supplied Physical AI research abstract. "
              "Use only the supplied abstract. Do not invent results, numbers, personal experience, or deployment claims. "
              "Explicitly state this is a preprint and the draft is based on the abstract only. Include the paper URL. "
              "Mention that details and limitations require checking the full paper. Return only the draft.\n\n"
              + json.dumps(paper, ensure_ascii=False))
    body = json.dumps({"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                       "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=90) as response:
        data = json.load(response)
    result = data["choices"][0]["message"]["content"]
    if not isinstance(result, str) or not result.strip():
        raise ValueError("Model returned an empty draft")
    return result.strip()


def send_mail(config, paper, draft):
    msg = EmailMessage()
    msg["From"], msg["To"] = config["EMAIL_FROM"], config["EMAIL_TO"]
    msg["Subject"] = "Physical AI draft: " + paper["title"][:160]
    msg.set_content("DRAFT FOR HUMAN REVIEW — not independently verified.\n"
                    "This is based on the abstract only; check the full paper before publishing.\n\n"
                    + draft + "\n\nSource: " + paper["url"] + "\nPublished: " + paper["published"]
                    + "\n\nOriginal abstract:\n" + paper["abstract"])
    if config.get("EMAIL_PROVIDER", "smtp") == "mailercloud":
        text = msg.get_content()
        payload = {"email": {"from": config["EMAIL_FROM"], "subject": str(msg["Subject"]),
                   "text": text, "html": "<html><body><pre style=\"white-space:pre-wrap\">" + html.escape(text) + "</pre></body></html>",
                   "recipients": {"to": [{"email": config["EMAIL_TO"]}]}},
                   "metadata": {"campaignType": "transactional", "messageId": str(uuid.uuid4())}, "version": "1.0"}
        request = urllib.request.Request("https://email-api.mailercloud.com/email", data=json.dumps(payload).encode("utf-8"),
                  headers={"Authorization": config["MAILERCLOUD_API_KEY"], "Content-Type": "application/json"})
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            result = json.load(response)
        if result.get("status") != "SUCCESS":
            raise RuntimeError("Mailercloud did not accept the email")
        return
    with smtplib.SMTP(config["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587")), timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(config["SMTP_USER"], config["SMTP_PASSWORD"])
        smtp.send_message(msg)


def main():
    config = settings()
    papers = fetch_candidates()
    with closing(database()) as db, db:
        placeholder = "%s" if os.environ.get("DATABASE_URL") else "?"
        seen = {row[0] for row in db.execute("SELECT paper_id FROM deliveries")}
        paper = next((p for p in papers if p["id"].split("v")[0] not in seen), None)
        if not paper:
            LOG.info("No new matching papers found")
            return
        draft = generate(paper, config["OPENAI_API_KEY"])
        key = paper["id"].split("v")[0]
        # Claim before sending: avoids automatic duplicate emails after an ambiguous SMTP failure.
        db.execute(f"INSERT INTO deliveries VALUES ({', '.join([placeholder] * 4)})", (key, "sending", draft, datetime.now(timezone.utc).isoformat()))
        db.commit()
        try:
            send_mail(config, paper, draft)
        except Exception:
            db.execute(f"UPDATE deliveries SET status='delivery_unknown' WHERE paper_id={placeholder}", (key,))
            db.commit()
            raise
        db.execute(f"UPDATE deliveries SET status='sent' WHERE paper_id={placeholder}", (key,))
        db.commit()
        LOG.info("Delivered draft for %s", key)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        main()
    except Exception:
        LOG.exception("Daily digest failed")
        sys.exit(1)
