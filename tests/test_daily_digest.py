import os
import tempfile
import unittest
import sys
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import daily_digest


class DigestTests(unittest.TestCase):
    def test_mailercloud_payload_and_response(self):
        from unittest.mock import MagicMock
        import json
        config = {"EMAIL_PROVIDER": "mailercloud", "MAILERCLOUD_API_KEY": "test-key", "EMAIL_FROM": "from@example.com", "EMAIL_TO": "to@example.com"}
        paper = {"title": "Robot", "abstract": "Research", "url": "https://arxiv.org/abs/2509.19012", "published": "2025"}
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"status":"SUCCESS","statusCode":1000}'
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(daily_digest.urllib.request, "build_opener", return_value=opener):
            daily_digest.send_mail(config, paper, "Draft")
        request = opener.open.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(body["email"]["recipients"]["to"][0]["email"], "to@example.com")
        self.assertEqual(request.get_header("Authorization"), "test-key")
        self.assertIn("DRAFT FOR HUMAN REVIEW", body["email"]["text"])

    def test_postgres_connection_requires_tls_verification(self):
        from unittest.mock import MagicMock
        connection = MagicMock()
        driver = SimpleNamespace(connect=MagicMock(return_value=connection))
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://example/db"}), patch.dict(sys.modules, {"psycopg": driver}):
            self.assertIs(daily_digest.database(), connection)
        driver.connect.assert_called_once_with("postgresql://example/db", sslmode="verify-full", connect_timeout=10)
        self.assertTrue(any("ENABLE ROW LEVEL SECURITY" in c.args[0] for c in connection.execute.call_args_list))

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
