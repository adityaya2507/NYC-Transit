"""Independent schedule baseline contract. No provider access or planner calls."""
import json
from collections import Counter

from django.test import SimpleTestCase

from scripts.journey_audit import ROOT, comparison, report, sample, scan


def edge(t, u, trip, a, b):
    return (t, u, trip, a, b, "A", "N", u)


class AuditTests(SimpleTestCase):
    def test_stay_aboard_and_minimum_change(self):
        edges = [edge(10, 20, 1, "a", "b"), edge(21, 30, 2, "b", "c"),
                 edge(23, 35, 1, "b", "d"), edge(25, 40, 3, "b", "c")]
        links = {"b": {"b": 5}}
        self.assertEqual(scan(edges, links, "a", "d", 10), [("A", "a", "d", 10, 35, "N")])
        self.assertEqual(scan(edges, links, "a", "c", 10)[-1][4], 40)
        self.assertIsNone(scan(edges, links, "a", "c", 11))

    def test_ferry_is_never_a_verified_reference(self):
        row = self.baseline()[0]
        row["reference"][0][0] = "SIF"
        result = report([row])["summary"]
        self.assertEqual(result["scheduled"], 0)
        self.assertEqual(result["counts"]["competitive"], 0)
        self.assertIsNone(result["median_gap"])

    def test_flagged_top_cannot_count_as_pass(self):
        row = self.baseline()[0]
        row["options"].insert(0, dict(row["options"][0], flags=["check GTFS trip"]))
        result = comparison(row)
        self.assertFalse(result["competitive"])
        self.assertTrue(result["alternative"])

    def baseline(self):
        return [json.loads(line) for line in (ROOT / "docs/journey-audit/baseline.jsonl").read_text().splitlines()]

    def test_seed_and_reference_coverage(self):
        data = json.loads((ROOT / "myapp/data/stations.json").read_text())
        cases = sample({s["id"]: s for s in data["stations"]})
        saved = self.baseline()
        holdout = (ROOT / "docs/journey-audit/holdout.jsonl").read_text().splitlines()
        held = [json.loads(line) for line in holdout]
        for row, case in zip(held, cases[100:], strict=True):
            self.assertEqual({key: row[key] for key in case}, case)
        summary = report(held)["summary"]
        self.assertEqual(summary["scheduled"], 17)
        self.assertEqual(summary["counts"]["competitive"], 11)
        self.assertEqual(len(set((c["start"], c["goal"]) for c in cases)), 125)
        self.assertEqual(Counter(Counter(c["pair"] for c in saved).values()), {4: 25})
        self.assertGreaterEqual(sum(c["hub"] for c in saved), 10)
        self.assertGreaterEqual(sum("T23:" in c["depart"] for c in saved), 10)
        for row, case in zip(saved, cases[:100], strict=True):
            self.assertEqual({key: row[key] for key in case}, case)
            ref = row["reference"]
            self.assertEqual((ref[0][1], ref[-1][2]), (row["start"], row["goal"]))
            self.assertGreaterEqual(ref[0][3], row["when"])
            self.assertTrue(all(a[4] <= b[3] for a, b in zip(ref, ref[1:])))
        self.assertEqual(report(saved)["summary"]["scheduled"], 68)

    def test_release_delta_uses_same_references(self):
        rows = self.baseline()
        path = ROOT / "docs/journey-audit/release-delta.jsonl"
        changes = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len({row["id"] for row in changes}), 49)
        by_id = {row["id"]: row for row in rows}
        for change in changes:
            self.assertEqual(set(change), {"id", "options"})
            row = by_id[change["id"]]
            self.assertNotEqual(row["options"], change["options"])
            row["options"] = change["options"]
        summary = report(rows)["summary"]
        self.assertEqual(summary["scheduled"], 68)
        self.assertEqual(summary["counts"]["competitive"], 23)

    def test_cl48_paired_results(self):
        rows = self.baseline()
        by_id = {row["id"]: row for row in rows}
        path = ROOT / "docs/journey-audit/cl48-delta.jsonl"
        changes = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual([r["id"] for r in changes], [31, 64, 77])
        for change in changes:
            self.assertEqual(set(change), {"id", "options"})
            row = by_id[change["id"]]
            before, after = row["options"][0], change["options"][0]
            self.assertEqual(after["arrival"] - before["arrival"], 30 if row["id"] == 77 else 0)
            if row["id"] == 31:
                self.assertIn("check transfer time", before["flags"])
                self.assertNotIn("check transfer time", after["flags"])
                self.assertIn("verify walking", after["flags"])
            row["options"] = change["options"]
        self.assertEqual(report(rows)["summary"]["counts"]["competitive"], 29)

    def test_cl49_fare_replay_preserves_fastest_and_cheapest_choices(self):
        folder = ROOT / "docs/journey-audit"
        audit = self.baseline()
        held = [json.loads(line) for line in (folder / "holdout.jsonl").read_text().splitlines()]
        rows = {r["id"]: r for r in audit + held}
        for line in (folder / "cl48-delta.jsonl").read_text().splitlines():
            change = json.loads(line)
            rows[change["id"]]["options"] = change["options"]

        changes = [json.loads(line) for line in (folder / "cl49-delta.jsonl").read_text().splitlines()]
        self.assertEqual(len(changes), 16)
        self.assertEqual(len({r["id"] for r in changes}), len(changes))
        cheaper = Counter()
        for change in changes:
            self.assertEqual(set(change), {"id", "options"})
            row = rows[change["id"]]
            before, after = row["options"], change["options"]
            self.assertNotEqual(before, after)
            for metric in ("arrival", "fare"):
                self.assertLessEqual(min(o[metric] for o in after), min(o[metric] for o in before), row["id"])
            if before[0] != after[0]:
                self.assertLess(after[0]["fare"], before[0]["fare"])
                self.assertLess(after[0]["arrival"] - before[0]["arrival"], 300)
                cheaper[row["cohort"]] += 1
            row["options"] = after
        self.assertEqual(cheaper, {"audit": 12, "holdout": 1})
        self.assertEqual(report(audit)["summary"]["counts"]["competitive"], 37)
        self.assertEqual(report(held)["summary"]["counts"]["competitive"], 12)
