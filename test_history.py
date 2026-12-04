import tempfile
import unittest
from pathlib import Path

from history import get_summary, record


class TestObservationWindows(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "observations.sqlite"

    def row(self, kind="on-demand", state="positive", profit=.02):
        return {"gpu": "RTX 5090", "id": "12", "coin": "PRL", "kind": kind,
                "state": state, "profit_hour": profit}

    def poll(self, t, rows, source=None, groups=None, policy="default"):
        if groups is None:
            groups = {("RTX 5090", k): {"observed_at": t if source is None else source,
                                        "complete": False} for k in ("on-demand", "interruptible")}
        return record(self.db, t, 60, rows, groups, [], policy)

    def test_persistence_duplicate_provider_sample_and_repricing(self):
        first = self.row()
        self.poll(1000, [first])
        self.assertEqual((first["seconds"], first["samples"]), (0, 1))
        second = self.row(profit=.05)
        self.poll(1060, [second])
        self.assertEqual((second["seconds"], second["samples"]), (60, 2))
        repeated = self.row()
        self.poll(1120, [repeated], source=1060)
        self.assertEqual((repeated["seconds"], repeated["samples"]), (60, 2))
        negative = self.row(state="negative", profit=-.005)
        snapshot = self.poll(1180, [negative])
        self.assertEqual(get_summary(self.db), snapshot)
        window = snapshot["windows"][0]
        self.assertEqual(
            (window["start"], window["last"], window["end"], window["seconds"],
             window["samples"], window["reason"], window["peak_profit"]),
            (1000, 1060, 1180, 60, 2, "no_longer_profitable", .05),
        )
        self.assertEqual(snapshot["polls"], 4)
        self.assertEqual(self.poll(1180, [negative]), snapshot)

    def test_grouped_absence_and_source_failure_do_not_affect_another_kind(self):
        self.poll(1000, [self.row(), self.row("interruptible")])
        surviving = self.row("interruptible")
        summary = self.poll(1060, [surviving])
        self.assertEqual(surviving["seconds"], 60)
        closed = next(w for w in summary["windows"] if w["end"] is not None)
        self.assertEqual((closed["kind"], closed["reason"]), ("on-demand", "left_results_unconfirmed"))
        summary = self.poll(1120, [], groups={})
        self.assertEqual(summary["windows"][0]["reason"], "rental_source_unavailable")
        recovered = self.row("interruptible")
        self.poll(1180, [recovered])
        self.assertEqual((recovered["since"], recovered["samples"]), (1180, 1))

    def test_missed_poll_changed_policy_and_stale_quote_split_windows(self):
        self.poll(1000, [self.row()])
        after_sleep = self.row()
        summary = self.poll(1200, [after_sleep])
        self.assertEqual(after_sleep["samples"], 1)
        self.assertEqual(summary["windows"][1]["reason"], "polling_gap")
        after_change = self.row()
        summary = self.poll(1260, [after_change], policy="new assumptions")
        self.assertEqual(after_change["since"], 1260)
        self.assertEqual(summary["windows"][1]["reason"], "economics_policy_changed")
        stale = self.row()
        summary = self.poll(1320, [stale], source=1180, policy="new assumptions")
        self.assertEqual(stale["state"], "unknown")
        self.assertEqual(summary["windows"][0]["reason"], "stale_or_future_rental_quote")

    def test_unknown_market_does_not_record_loss_or_gain(self):
        self.poll(1000, [self.row()])
        unknown = self.row(state="unknown", profit=None)
        summary = self.poll(1060, [unknown])
        self.assertEqual(summary["windows"][0]["reason"], "economics_unavailable")
        self.assertEqual(summary["windows"][0]["seconds"], 0)
        fresh = self.row()
        self.poll(1120, [fresh])
        self.assertEqual(fresh["since"], 1120)

    def test_poll_replay_out_of_order_and_read_only_status(self):
        self.assertEqual(get_summary(self.db)["polls"], 0)
        self.assertFalse(self.db.exists())
        snapshot = self.poll(1000, [self.row()])
        with self.assertRaises(ValueError):
            self.poll(990, [self.row()])
        self.assertEqual(get_summary(self.db), snapshot)

    def test_summary_limit_preserves_totals_and_annotations(self):
        rows = [dict(self.row(), id=str(i)) for i in range(503)]
        summary = self.poll(1000, rows)
        self.assertEqual(len(summary["windows"]), 500)
        self.assertEqual((summary["window_count"], summary["open_count"]), (503, 503))
        self.assertTrue(all(row["samples"] == 1 for row in rows))
        rows[0].update(state="negative", profit_hour=-.01)
        summary = self.poll(1060, rows)
        self.assertEqual((summary["open_count"], summary["closed_count"]), (502, 1))
        self.assertTrue(all(window["end"] is None for window in summary["windows"]))
        self.assertTrue(all(row["samples"] == 2 for row in rows[1:]))


if __name__ == "__main__":
    unittest.main()
