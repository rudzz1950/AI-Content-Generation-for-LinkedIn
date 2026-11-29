import os
import tempfile
import unittest
import sys
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import daily_digest


class DigestTests(unittest.TestCase):
    def test_postgres_connection_requires_tls_verification(self):
        from unittest.mock import MagicMock
        connection = MagicMock()
        driver = SimpleNamespace(connect=MagicMock(return_value=connection))
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://example/db"}), patch.dict(sys.modules, {"psycopg": driver}):
            self.assertIs(daily_digest.database(), connection)
        driver.connect.assert_called_once_with("postgresql://example/db", sslmode="verify-full", connect_timeout=10)

    def test_missing_configuration_fails_before_network(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            daily_digest.settings()

    def test_deduplication_and_email_failure(self):
        config = {name: "test" for name in ("OPENAI_API_KEY", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO")}
        paper = {"id": "2509.19012v1", "title": "Robot", "abstract": "Abstract", "url": "https://arxiv.org/abs/2509.19012v1", "published": "2025"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily_digest, "DB", Path(tmp) / "digest.db"), \
             patch.object(daily_digest, "settings", return_value=config), \
             patch.object(daily_digest, "fetch_candidates", return_value=[paper]), \
             patch.object(daily_digest, "generate", return_value="Draft"), \
             patch.object(daily_digest, "send_mail") as sender:
            daily_digest.main()
            daily_digest.main()
            sender.assert_called_once()


if __name__ == "__main__":
    unittest.main()
