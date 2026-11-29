"""Manual GitHub Actions health check. Never print secrets or exception details."""
import logging
import os
import sys
from contextlib import closing

import daily_digest


def main():
    names = ("DATABASE_URL", "MAILERCLOUD_API_KEY", "EMAIL_FROM", "EMAIL_TO")
    missing = [key for key in names if not os.environ.get(key)]
    if missing:
        raise ValueError("Missing required configuration")
    with closing(daily_digest.database()) as db:
        if db.execute("SELECT 1").fetchone()[0] != 1:
            raise RuntimeError("Database check failed")
        result = db.execute("SELECT relrowsecurity FROM pg_class WHERE oid = 'public.deliveries'::regclass").fetchone()
        if not result or not result[0]:
            raise RuntimeError("Row-level security check failed")
    print("Database connection and row-level security: OK")
    config = {key: os.environ[key] for key in names if key != "DATABASE_URL"}
    config["EMAIL_PROVIDER"] = "mailercloud"
    paper = {"title": "Connection test", "url": "https://arxiv.org/abs/2509.19012", "published": "test", "abstract": "This is a delivery test, not a research summary."}
    daily_digest.send_mail(config, paper, "Your Physical AI research email connection is working. This is a test message.")
    print("Mailercloud accepted the test email. Check your inbox for delivery.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        logging.error("Connection test failed (%s). Check configuration and service logs without sharing credentials.", type(error).__name__)
        sys.exit(1)
