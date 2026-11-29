import unittest
from unittest.mock import MagicMock, patch

from pipelines.ingestion import NewsFetcher
from storage.chroma_store import ChromaStore


class PublicationDateTests(unittest.TestCase):
    def test_rss_and_atom_dates_are_normalized(self):
        self.assertEqual(NewsFetcher._published_date({"published": "Mon, 01 Jan 2024 12:00:00 GMT"}), "2024-01-01T12:00:00+00:00")
        self.assertEqual(NewsFetcher._published_date({"published": "2024-01-01T13:00:00+01:00"}), "2024-01-01T12:00:00+00:00")

    def test_missing_or_invalid_date_is_unknown(self):
        self.assertEqual(NewsFetcher._published_date({}), "")
        self.assertEqual(NewsFetcher._published_date({"published": "invalid"}), "")


class StorageTests(unittest.TestCase):
    @patch("storage.chroma_store.chromadb.PersistentClient")
    def test_storage_failure_is_not_silently_discarded(self, client):
        client.side_effect = OSError("disk unavailable")
        with self.assertRaises(RuntimeError):
            ChromaStore()

    def test_repeated_document_uses_upsert(self):
        store = ChromaStore.__new__(ChromaStore)
        store.collection = MagicMock()
        document = {"text": "text", "metadata": {"url": "https://example.org", "chunk_index": 0}}
        store.add_documents([document], [[0.1, 0.2]])
        store.collection.upsert.assert_called_once()
        with self.assertRaises(ValueError):
            store.add_documents([document], [])


if __name__ == "__main__":
    unittest.main()
