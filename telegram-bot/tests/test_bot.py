# -*- coding: utf-8 -*-
"""Проверка логики, которую легко сломать: валидация и хранилище."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

# чтобы bot.py при импорте не создавал базу в рабочей папке
_TMP = tempfile.mkdtemp()
os.environ.setdefault("DB_PATH", str(Path(_TMP) / "import.db"))

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db import Storage  # noqa: E402


class ValidationTest(unittest.TestCase):
    def test_name(self):
        from bot import clean_name

        self.assertEqual(clean_name("  Иван   Петров "), "Иван Петров")
        self.assertIsNone(clean_name("И"))
        self.assertIsNone(clean_name("Иван 2"))
        self.assertIsNone(clean_name(""))

    def test_phone(self):
        from bot import clean_phone

        self.assertEqual(clean_phone("8 (999) 123-45-67"), "+7 999 123-45-67")
        self.assertEqual(clean_phone("+79991234567"), "+7 999 123-45-67")
        self.assertEqual(clean_phone("+442071838750"), "+442071838750")
        self.assertIsNone(clean_phone("123"))
        self.assertIsNone(clean_phone("позвоните мне"))


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.storage = Storage(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.storage.close()
        self.tmp.cleanup()

    def test_add_and_recent(self):
        first = self.storage.add(1, "ivan", "Иван", "+7 999 123-45-67", "Нужен парсер")
        second = self.storage.add(2, None, "Пётр", "+7 999 000-11-22", "")

        self.assertNotEqual(first, second)
        self.assertEqual(self.storage.count(), 2)

        rows = self.storage.recent(10)
        self.assertEqual(rows[0].id, second)  # свежие сверху
        self.assertEqual(rows[1].name, "Иван")
        self.assertEqual(rows[1].comment, "Нужен парсер")


if __name__ == "__main__":
    unittest.main()
