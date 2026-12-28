"""Small offline checks. Run with python -m unittest historical_test."""

import unittest
from datetime import datetime
from historical import analyze


class HistoryTest(unittest.TestCase):
    def test_exclusions(self):
        def row(invoice="1", qty=2, customer="fixture"):
            return (invoice, "SKU", None, qty, datetime(2010, 12, 2), 3, customer, "UK")

        result = analyze(
            [
                (0, row()),
                (1, row()),
                (1, row("C1")),
                (1, row(qty=-1)),
                (1, row(customer=None)),
            ]
        )
        self.assertEqual(result["invoices"], 1)
        self.assertEqual(
            result["counts"],
            dict(
                rows=5,
                accepted_rows=1,
                overlap_rows=1,
                cancellation_rows=1,
                nonpositive_rows=1,
                missing_key_rows=1,
            ),
        )
        self.assertNotIn("fixture", str(result))
        self.assertIsNone(result["ann"])
