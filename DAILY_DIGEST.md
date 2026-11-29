# Scheduled Physical AI research email

`daily_digest.py` is a one-shot job intended to be invoked by a server scheduler. It searches recent arXiv records, picks the most recently submitted matching paper not already recorded, asks an OpenAI model to draft a LinkedIn post using its abstract, and emails the draft and source abstract for human review. It does not post to LinkedIn, read full papers, independently verify claims, rank papers by importance, or scrape news. arXiv search matches are not guaranteed to be Physical AI or genuinely novel. Review the full paper and draft before publication.

Use Python 3.11+ and a persistent working directory. Configure environment variables securely in the server's secret manager: `OPENAI_API_KEY`, `SMTP_HOST`, `SMTP_PORT` (default 587), `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, and `EMAIL_TO`. Optional: `OPENAI_MODEL` (default `gpt-4o-mini`) and `DIGEST_DB_PATH` (default `data/digest.sqlite3`). SMTP uses STARTTLS. Do not commit secrets.

For a Linux server whose cron supports `CRON_TZ`, schedule at 9:00 a.m. India time:

```cron
CRON_TZ=Asia/Kolkata
0 9 * * * cd /absolute/path/to/project && /absolute/path/to/python daily_digest.py
```

Provide the environment through the scheduler's secure configuration; cron may not inherit your shell environment. Use a persistent database volume and ensure only one scheduler instance executes this job. Failures exit nonzero and should be monitored by the hosting service. If SMTP fails after sending, the delivery is marked `delivery_unknown` and won't automatically retry; inspect the mail account and database before manually resolving it. A normal day with no new matching paper sends no email. The model/API and SMTP service may incur costs.
