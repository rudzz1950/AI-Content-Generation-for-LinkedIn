# Local research review workspace

Run `python review_app.py` and open http://127.0.0.1:8765. Enter an arXiv abstract or HTML URL, or an identifier, edit the outline, and save a review decision. Drafts and revisions are saved in `data/review.sqlite3`; set `REVIEW_DB_PATH` to use another location.

This prototype fetches arXiv metadata and the abstract only. The draft is a template, not an AI-generated summary. It does not extract full papers, verify claims, map claims to passages, publish posts, or provide authentication. Approval records your decision; it does not certify factual accuracy. Check the full paper before publishing. Run only on a trusted local computer; the service binds to loopback and is not designed for remote or multi-user access.

Run offline tests with `python -m unittest discover -s tests -v` after installing project dependencies.
