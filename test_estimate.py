"""Validation tests. No network."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

import db
from estimate import parse_estimate, validate
from server import check_profile


GOOD = {
    "low": 18,
    "high": 24,
    "midpoint": 21,
    "confidence": "medium",
    "cues": ["Visible waist definition"],
    "limitations": ["Shirt hides the lower abdomen"],
}


class ParseTests(unittest.TestCase):
    def test_plain_json(self):
        self.assertIsNone(validate(parse_estimate(
            '{"low":18,"high":24,"midpoint":21,"confidence":"medium",'
            '"cues":["waist"],"limitations":["shirt"]}'
        )))

    def test_fenced_json(self):
        text = "```json\n" + str(GOOD).replace("'", '"') + "\n```"
        # GOOD uses no single quotes inside strings
        self.assertIsNone(validate(parse_estimate(text)))

    def test_narrow_range_rejected(self):
        data = dict(GOOD, low=20, high=21, midpoint=20.5)
        self.assertIn("2 points", validate(data))

    def test_out_of_bounds(self):
        self.assertIsNotNone(validate(dict(GOOD, high=70)))

    def test_garbage(self):
        self.assertIsNone(parse_estimate("I think about 20%"))


class ProfileTests(unittest.TestCase):
    def test_requires_photos(self):
        with self.assertRaises(ValueError):
            check_profile({
                "sex": "female",
                "age": 35,
                "height_in": 66,
                "weight_lb": 150,
                "front": "",
                "side": "",
            })


class DbTests(unittest.TestCase):
    def test_round_trip(self):
        path = Path(tempfile.mkdtemp()) / "t.db"
        conn = db.connect(path)
        row = db.insert(conn, {
            **GOOD,
            "sex": "male",
            "age": 40,
            "height_in": 70,
            "weight_lb": 180,
            "note": "test",
        })
        self.assertEqual(row["low"], 18)
        self.assertEqual(len(db.list_all(conn)), 1)
        conn.close()
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        again = db.list_all(conn)
        self.assertEqual(again[0]["note"], "test")
        self.assertTrue(db.delete(conn, again[0]["id"]))
        self.assertEqual(db.list_all(conn), [])
        conn.close()


if __name__ == "__main__":
    unittest.main()
