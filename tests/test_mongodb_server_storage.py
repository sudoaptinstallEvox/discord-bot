## By j6hf - test_mongodb_server_storage.py
## Pas de betises avec mon bot

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace
from unittest.mock import patch

from core import fichiers_serveur as storage
from core import server_store
from core import tickets_persistants


class FakeCollection:
    def __init__(self):
        self.documents = {}

    def find(self, query=None, projection=None):
        query = query or {}
        records = [
            document.copy()
            for document in self.documents.values()
            if all(document.get(key) == value for key, value in query.items())
        ]
        if projection:
            included = {key for key, value in projection.items() if value}
            records = [
                {key: value for key, value in record.items()
                 if key in included or key == "_id"}
                for record in records
            ]
        return records

    def bulk_write(self, operations, ordered=True):
        for operation in operations:
            query = operation._filter
            document_id = query["_id"]
            if type(operation).__name__ == "ReplaceOne":
                self.documents[document_id] = operation._doc
            else:
                self.documents.pop(document_id, None)

    def update_one(self, query, update, upsert=False):
        document_id = query["_id"]
        record = self.documents.setdefault(document_id, {"_id": document_id})
        record.update(update["$set"])

    def delete_one(self, query):
        self.documents.pop(query["_id"], None)

    def delete_many(self, query):
        keys = [
            key for key, value in self.documents.items()
            if all(value.get(field) == expected for field, expected in query.items())
        ]
        for key in keys:
            del self.documents[key]
        return SimpleNamespace(deleted_count=len(keys))


class FakeDatabase:
    def __init__(self):
        self.collections = {}

    def __getitem__(self, name):
        return self.collections.setdefault(name, FakeCollection())


class MongoServerStorageTests(unittest.TestCase):
    def setUp(self):
        self.data = FakeCollection()
        self.status = FakeCollection()
        self.patches = [
            patch.dict(os.environ, {"MONGODB_URI": "mongodb://test.invalid"}),
            patch.object(storage, "_MONGO_CACHE", {}),
            patch.object(storage, "_MONGO_COLLECTION", self.data),
            patch.object(storage, "_MONGO_STATUS_COLLECTION", self.status),
            patch.object(storage, "_MONGO_INACTIFS", set()),
        ]
        for context in self.patches:
            context.start()
            self.addCleanup(context.stop)

    def test_server_data_uses_mongo_without_importing_local_json(self):
        with patch.object(storage, "_guild_dirs", side_effect=AssertionError("local read")):
            self.assertIsNone(storage.read_dataset("config.json"))

        with patch.object(storage, "_write") as local_write:
            self.assertTrue(storage.write_dataset(
                "config.json",
                {"123": {"welcome": "salut"}, "456": {"welcome": "bonjour"}},
            ))
        local_write.assert_not_called()
        self.assertEqual(self.data.documents["config.json:123"]["data"], {"welcome": "salut"})
        self.assertEqual(
            storage.read_dataset("config.json"),
            {"123": {"welcome": "salut"}, "456": {"welcome": "bonjour"}},
        )

        storage.write_dataset("config.json", {})
        self.assertEqual(self.data.documents, {})

    def test_mongodb_connection_uses_configured_database_name(self):
        database = FakeDatabase()
        clients = []

        class FakeMongoClient:
            def __init__(self, uri, **options):
                self.uri = uri
                self.options = options
                self.admin = SimpleNamespace(command=lambda command: {"ok": 1})
                self.closed = False
                clients.append(self)

            def __getitem__(self, name):
                self.database_name = name
                return database

            def close(self):
                self.closed = True

        fake_pymongo = ModuleType("pymongo")
        fake_pymongo.MongoClient = FakeMongoClient
        with (
            patch.dict(sys.modules, {"pymongo": fake_pymongo}),
            patch.dict(os.environ, {
                "MONGODB_URI": "mongodb://private-user:private-password@db.example/",
                "MONGODB_DATABASE": "monbot_test",
            }),
            patch.object(storage, "_MONGO_CLIENT", None),
            patch.object(storage, "_MONGO_DATABASE", None),
            patch.object(storage, "_MONGO_COLLECTION", None),
            patch.object(storage, "_MONGO_STATUS_COLLECTION", None),
            patch.object(storage, "_MONGO_CACHE", None),
            patch.object(storage, "_MONGO_INACTIFS", None),
        ):
            storage._ensure_mongodb()

        self.assertEqual(clients[0].database_name, "monbot_test")
        self.assertIn("server_datasets_v2", database.collections)
        self.assertIn("server_status_v2", database.collections)
        self.assertNotIn("private-password", repr(clients[0].options))

    def test_mongodb_failure_reports_safe_error_code_without_credentials(self):
        class FakeOperationFailure(Exception):
            code = 8000
            details = {
                "code": 8000,
                "codeName": "AtlasError",
                "errmsg": "Authentication failed",
            }

        def fail_ping(command):
            raise FakeOperationFailure("private-password must not be logged")

        class FakeMongoClient:
            def __init__(self, uri, **options):
                self.admin = SimpleNamespace(command=fail_ping)
                self.closed = False

            def close(self):
                self.closed = True

        fake_pymongo = ModuleType("pymongo")
        fake_pymongo.MongoClient = FakeMongoClient
        with (
            patch.dict(sys.modules, {"pymongo": fake_pymongo}),
            patch.dict(os.environ, {
                "MONGODB_URI": "mongodb://private-user:private-password@db.example/",
                "MONGODB_DATABASE": "monbot_test",
            }),
            patch.object(storage, "_MONGO_CLIENT", None),
            patch.object(storage, "_MONGO_DATABASE", None),
            patch.object(storage, "_MONGO_COLLECTION", None),
            patch.object(storage, "_MONGO_STATUS_COLLECTION", None),
            patch.object(storage, "_MONGO_CACHE", None),
            patch.object(storage, "_MONGO_INACTIFS", None),
        ):
            with self.assertLogs("mybot.persistence", level="ERROR") as captured:
                with self.assertRaisesRegex(
                    RuntimeError,
                    "code=8000, name=AtlasError, message=Authentication failed",
                ):
                    storage._ensure_mongodb()

        output = "\n".join(captured.output)
        self.assertIn("AtlasError", output)
        self.assertIn("Authentication failed", output)
        self.assertNotIn("private-password", output)

    def test_owner_and_premium_data_never_enters_mongodb(self):
        from core import premium_store

        data = {
            "personnes": {"789": {"date": 123, "serveurs": {"123": {"actif": True, "par": "789", "date": 0}}}},
            "activite": {"123": {"2026-01-01": {"actifs": ["789"]}}},
        }
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "premium.sqlite3"
            with patch.object(premium_store, "DB_PATH", db_path):
                premium_store._INITIALISED.clear()
                self.assertTrue(storage.write_dataset("premium_data.json", data))
                self.assertTrue(db_path.is_file())
            self.assertEqual(self.data.documents, {})

    def test_premium_compatibility_path_points_to_db_file(self):
        from core.chemins import ROOT, data_path

        self.assertEqual(
            data_path("premium_data.json"),
            ROOT / "save" / "global_v2" / "state" / "premium_data.json",
        )

    def test_premium_read_uses_global_premium_database(self):
        data = {"personnes": {"789": {"date": 123, "serveurs": {"123": {"actif": True, "par": "789", "date": 0}}}}}
        from core import premium_store

        with patch.object(premium_store, "load_all", return_value={
            "personnes": data["personnes"],
            "activite": {},
        }):
            loaded = storage.read_dataset("premium_data.json")
        self.assertEqual(loaded["personnes"], data["personnes"])
        self.assertIn("serveurs", loaded)

    def test_owner_data_is_local_while_mongodb_is_enabled(self):
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "server_store.sqlite3"
            with patch.object(server_store, "DB_PATH", db_path):
                self.assertTrue(storage.write_dataset("owner_data.json", {"owner_id": 321}))
            self.assertEqual(self.data.documents, {})

    def test_removed_server_documents_are_retained_until_reactivated_and_purged(self):
        storage.write_dataset("config.json", {"123": {"welcome": "salut"}})
        storage.marquer_serveur_inactif(123)
        storage.write_dataset("config.json", {})
        self.assertIn("config.json:123", self.data.documents)

        storage.marquer_serveur_actif(123)
        storage.write_dataset("config.json", {})
        self.assertNotIn("config.json:123", self.data.documents)

    def test_open_ticket_snapshots_use_mongodb(self):
        session_id = "a" * 32
        tickets = {
            "456": {
                "guild_id": 123,
                "session_id": session_id,
                "state": "open",
            }
        }
        with patch.object(tickets_persistants, "_mongodb_collection", return_value=self.data), \
                patch.object(tickets_persistants, "_snapshot_path", side_effect=AssertionError("local write")):
            tickets_persistants.synchroniser_tickets_ouverts(tickets)

        restored = {}
        channel = SimpleNamespace(guild=SimpleNamespace(id=123))
        with patch.object(tickets_persistants, "_mongodb_collection", return_value=self.data):
            self.assertEqual(
                tickets_persistants.restaurer_tickets_ouverts(
                    restored, lambda channel_id: channel if channel_id == 456 else None
                ),
                1,
            )
            tickets_persistants.supprimer_instantane_ticket(tickets["456"])

        self.assertEqual(restored["456"]["state"], "open")
        self.assertEqual(self.data.documents, {})

    def test_open_ticket_snapshot_size_limit_is_kept_with_mongodb(self):
        ticket = {
            "guild_id": 123,
            "session_id": "b" * 32,
            "payload": "x" * tickets_persistants._MAX_SNAPSHOT_BYTES,
        }
        with patch.object(tickets_persistants, "_mongodb_collection", return_value=self.data):
            with self.assertRaisesRegex(ValueError, "trop volumineux"):
                tickets_persistants.synchroniser_tickets_ouverts({"456": ticket})
        self.assertEqual(self.data.documents, {})


if __name__ == "__main__":
    unittest.main()
