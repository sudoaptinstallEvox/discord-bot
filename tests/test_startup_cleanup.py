## By j6hf - test_startup_cleanup.py
## Pas de betises avec mon bot

import tempfile
import unittest
from pathlib import Path

from core.nettoyage import supprimer_pycache


class StartupCleanupTests(unittest.TestCase):
    def test_removes_all_nested_pycache_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            caches = [
                root / "__pycache__",
                root / "core" / "nested" / "__pycache__",
            ]
            for cache in caches:
                cache.mkdir(parents=True)
                (cache / "module.pyc").write_bytes(b"cache")

            self.assertEqual(supprimer_pycache(root), 2)
            self.assertTrue(all(not cache.exists() for cache in caches))
