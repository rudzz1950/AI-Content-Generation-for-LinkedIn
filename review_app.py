"""Local, single-user review workspace for arXiv research briefs."""
import difflib
from contextlib import closing
import html
import json
import os
import re
import sqlite3
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("REVIEW_DB_PATH", ROOT / "data" / "review.sqlite3"))
ARXIV_ID = re.compile(r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$", re.I)
ATOM = "{http://www.w3.org/2005/Atom}"


def paper_id(value):
    value = value.strip()
    if value.startswith(("https://", "http://")):
        url = urllib.parse.urlparse(value)
        if url.scheme != "https" or url.hostname not in ("arxiv.org", "www.arxiv.org") or url.query or url.fragment:
            raise ValueError("Use an HTTPS arxiv.org URL or an arXiv ID")
        match = re.fullmatch(r"/(?:abs|html)/(.+)", url.path)
        if not match:
            raise ValueError("Use an arXiv /abs/ or /html/ URL")
        value = match.group(1)
    if not ARXIV_ID.fullmatch(value):
        raise ValueError("Invalid arXiv identifier")
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_paper(value):
    ident = paper_id(value)
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"id_list": ident})
    request = urllib.request.Request(url, headers={"User-Agent": "PhysicalAIReview/0.1 (research draft tool)"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("arXiv response is too large")
    root = ET.fromstring(data)
    entry = root.find(ATOM + "entry")
    if entry is None or entry.findtext(ATOM + "title", "").strip().lower() == "error":
        raise ValueError("Paper not found on arXiv")
    title = " ".join(entry.findtext(ATOM + "title", "").split())
    abstract = " ".join(entry.findtext(ATOM + "summary", "").split())
    source = entry.findtext(ATOM + "id", "")
    returned_id = paper_id(source.replace("http://arxiv.org/", "https://arxiv.org/", 1))
    if returned_id.lower().split("v")[0] != ident.lower().split("v")[0] or not abstract:
        raise ValueError("arXiv returned an unexpected or incomplete paper")
    return {"id": returned_id, "title": title, "abstract": abstract,
            "url": "https://arxiv.org/abs/" + returned_id,
            "published": entry.findtext(ATOM + "published", ""),
            "authors": [a.findtext(ATOM + "name", "") for a in entry.findall(ATOM + "author")]}


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS drafts (
        id INTEGER PRIMARY KEY, paper_json TEXT NOT NULL, original TEXT NOT NULL,
        current TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS revisions (
        id INTEGER PRIMARY KEY, draft_id INTEGER NOT NULL, content TEXT NOT NULL,
        status TEXT NOT NULL, created_at TEXT NOT NULL,
        FOREIGN KEY(draft_id) REFERENCES drafts(id))""")
    db.commit()
    return db


def now():
    return datetime.now(timezone.utc).isoformat()


def create_draft(paper):
    # This is an editable outline, not a verified AI-generated summary.
    draft = (f"New research: {paper['title']}\n\n"
             "What the researchers explored:\n[Explain the method in your own words.]\n\n"
             "Why it matters for Physical AI:\n[Add your perspective.]\n\n"
             "Limitations and open questions:\n[Check the full paper before making claims.]\n\n"
             f"Paper: {paper['url']}")
    with closing(connect()) as db, db:
        cursor = db.execute("INSERT INTO drafts (paper_json, original, current, status, created_at) VALUES (?, ?, ?, ?, ?)",
                            (json.dumps(paper), draft, draft, "needs_review", now()))
        return cursor.lastrowid


def save_revision(draft_id, content, status):
    if status not in ("needs_review", "approved", "rejected") or not content.strip() or len(content) > 20000:
        raise ValueError("Invalid draft or status")
    with closing(connect()) as db, db:
        result = db.execute("UPDATE drafts SET current=?, status=? WHERE id=?", (content, status, draft_id))
        if result.rowcount != 1:
            raise ValueError("Draft not found")
        db.execute("INSERT INTO revisions (draft_id, content, status, created_at) VALUES (?, ?, ?, ?)",
                   (draft_id, content, status, now()))


def esc(value):
    return html.escape(str(value), quote=True)


class Handler(BaseHTTPRequestHandler):
    def page(self, body, status=200):
        payload = ("<!doctype html><html><head><meta charset='utf-8'><title>Physical AI Review</title>"
                   "<style>body{font:16px system-ui;max-width:1000px;margin:3rem auto;padding:0 1rem;color:#17202a}"
                   "textarea{width:100%;min-height:22rem}input{width:75%}pre{white-space:pre-wrap}"
                   ".columns{display:grid;grid-template-columns:1fr 1fr;gap:2rem}button{padding:.6rem;margin:.4rem}</style>"
                   "</head><body><h1>Physical AI Review</h1>" + body + "</body></html>").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/":
            with closing(connect()) as db, db:
                rows = db.execute("SELECT id, paper_json, status FROM drafts ORDER BY id DESC LIMIT 100").fetchall()
            items = "".join(f"<li><a href='/draft/{r['id']}'>{esc(json.loads(r['paper_json'])['title'])}</a> — {esc(r['status'])}</li>" for r in rows)
            return self.page("<p>Enter an arXiv abstract URL or ID. The initial draft is an editable outline; the abstract is evidence, not verification of your claims.</p>"
                "<form method='post' action='/create'><input name='url' required placeholder='https://arxiv.org/abs/...' maxlength='200'><button>Create review</button></form><ul>" + items + "</ul>")
        match = re.fullmatch(r"/draft/(\d+)", self.path)
        if not match:
            return self.page("Not found", 404)
        with closing(connect()) as db, db:
            row = db.execute("SELECT * FROM drafts WHERE id=?", (int(match.group(1)),)).fetchone()
        if not row:
            return self.page("Not found", 404)
        paper = json.loads(row["paper_json"])
        diff = "".join(difflib.unified_diff(row["original"].splitlines(True), row["current"].splitlines(True), fromfile="original", tofile="current"))
        self.page(f"<p><a href='/'>All drafts</a> · Status: {esc(row['status'])}</p><h2>{esc(paper['title'])}</h2>"
            f"<div class='columns'><section><h3>Draft</h3><form method='post' action='/draft/{row['id']}'>"
            f"<textarea name='content' required maxlength='20000'>{esc(row['current'])}</textarea><br>"
            "<button name='status' value='needs_review'>Save</button><button name='status' value='approved'>Approve</button>"
            "<button name='status' value='rejected'>Reject</button></form></section>"
            f"<section><h3>Source evidence: abstract</h3><p>{esc(paper['abstract'])}</p>"
            f"<p>Published: {esc(paper['published'])}<br>Authors: {esc(', '.join(paper['authors']))}<br>"
            f"<a href='{esc(paper['url'])}'>Read the paper</a></p><p>Abstract only: verify methods, results and limitations in the full paper.</p></section></div>"
            f"<h3>Changes from original</h3><pre>{esc(diff) or 'No edits yet.'}</pre>")

    def do_POST(self):
        # Require a same-origin browser request; the service is bound to loopback only.
        origin = self.headers.get("Origin", "")
        if origin != f"http://{self.headers.get('Host', '')}" or self.headers.get("Host", "") not in ("127.0.0.1:8765", "localhost:8765"):
            return self.page("Invalid request origin", 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 100_000:
                raise ValueError("Invalid request size")
            fields = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
            if self.path == "/create":
                ident = create_draft(fetch_paper(fields.get("url", [""])[0]))
            else:
                match = re.fullmatch(r"/draft/(\d+)", self.path)
                if not match:
                    return self.page("Not found", 404)
                ident = int(match.group(1))
                save_revision(ident, fields.get("content", [""])[0], fields.get("status", [""])[0])
            self.send_response(303)
            self.send_header("Location", f"/draft/{ident}")
            self.end_headers()
        except (ValueError, OSError, ET.ParseError) as exc:
            self.page("<p>Request failed: " + esc(exc) + "</p><a href='/'>Go back</a>", 400)


if __name__ == "__main__":
    connect().close()
    print("Review workspace: http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
