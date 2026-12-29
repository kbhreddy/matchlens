"""Synthetic continuity gate checks. ID 1 anchors nonempty source frames."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from tracking_gate import evaluate, main


def frame(ms, *ids, **changes):
    players = [
        dict(id=i, x=10 * j, y=2, w=8, h=20, score=0.8, pitch=None, shirt=None)
        for j, i in enumerate(ids)
    ]
    row = dict(
        ms=ms, pts=ms * 90, players=players, visible=list(ids), estimates=[], cut=False, gap=False
    )
    return row | changes


def passage(misses, filled=0):
    rows = [frame(0, 1, 2), frame(33, 1, 2)]
    for i in range(misses):
        gap = frame(len(rows) * 33, 1)
        if i < filled:
            gap.update(visible=[1, 2], estimates=[2])
        rows.append(gap)
        for _ in range(2):
            rows.append(frame(len(rows) * 33, 1, 2))
    return rows


class TrackingGateTests(unittest.TestCase):
    def gate(self, before, after, *options, status=1):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "before", Path(folder) / "after"
            a.write_text(json.dumps(dict(frames=before)))
            b.write_text(json.dumps(dict(frames=after)))
            out, err = io.StringIO(), io.StringIO()
            digest = sha256(a.read_bytes()).hexdigest()
            with (
                patch("tracking_gate.BASELINE_SHA256", digest),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                result = main(["--baseline", str(a), str(b), *options])
            self.assertEqual(result, status, out.getvalue() + err.getvalue())
            if status != 2 or out.getvalue():
                report = json.loads(out.getvalue())
                self.assertEqual(report["gate_passed"], status == 0)
                self.assertEqual(bool(report["failures"]), status != 0)
                return report
            return {}

    def test_clean_continuity_has_zero_interruptions(self):
        report = evaluate([frame(i * 33, 1, 2) for i in range(10)])
        self.assertEqual(report["frames"], 10)
        self.assertEqual(report["raw"], report["visible"])
        self.assertEqual(report["raw"]["tracks"], 2)
        self.assertEqual(report["raw"]["gaps"], 0)
        self.assertEqual(report["raw"]["short"], 0)
        self.assertEqual(report["raw"]["flashes"], 0)

    def test_times_from_first_missing_and_distinguishes_flashes_from_one_frame_gaps(self):
        rows = [
            frame(t, 1, 2) if t in (0, 66, 100, 233, 9000, 9134) else frame(t, 1)
            for t in (0, 33, 66, 100, 133, 166, 200, 233, 9000, 9033, 9134)
        ]
        result = evaluate(rows)["raw"]
        self.assertEqual(result["gaps"], 3)
        self.assertEqual(result["short"], 2)  # 33, 100 and 101 ms
        self.assertEqual(result["opening"], 2)
        self.assertEqual(result["one_missing"], 2)
        self.assertEqual(result["flashes"], 2)  # isolated at 0 and 9134

    def test_resets_on_cut_gap_or_empty_source_but_not_empty_display(self):
        for middle in (frame(33, 1, cut=True), frame(33, 1, gap=True), frame(33)):
            self.assertEqual(
                evaluate([frame(0, 1, 2), middle, frame(66, 1, 2)])["visible"]["gaps"], 0
            )
        rows = [frame(0, 1), frame(33, 1, visible=[]), frame(66, 1)]
        self.assertEqual(evaluate(rows)["visible"]["short"], 1)
        self.assertEqual(evaluate(rows)["filtered"], 1)

    def test_raw_includes_recovered_and_visible_includes_only_declared_estimates(self):
        rows = passage(2, 1)
        rows[5] = frame(165, 1, 2)
        rows[5]["players"][1].update(recovered=True, score=0.22)
        invalid = self.gate(passage(2), rows, status=2)
        self.assertEqual(invalid["recovery_delta"], {"added": 1, "removed": 0})
        with self.assertRaises(ValueError):
            evaluate(rows, passage(2))
        reverse = self.gate(rows, passage(2), status=2)
        self.assertEqual(reverse["recovery_delta"], {"added": 0, "removed": 1})
        baseline = passage(2)
        baseline[5] = deepcopy(rows[5])
        result = self.gate(baseline, rows, status=0)["after"]
        self.assertEqual(result["recovered"], 1)
        self.assertEqual(result["estimates"], 1)
        self.assertEqual(result["raw"]["short"], 1)
        self.assertEqual(result["visible"]["short"], 0)

    def test_estimates_require_prompt_return_without_reset(self):
        for change in (dict(ms=230), dict(cut=True), dict(gap=True)):
            rows = passage(1, 1)
            rows[3].update(change)
            with self.assertRaises(ValueError):
                evaluate(rows[:4])

    def test_must_beat_current_and_historical_short_target_without_rounding(self):
        options = ("--historical-short", "456", "--min-reduction", "0.95")
        good = self.gate(passage(24), passage(24, 2), *options, status=0)
        self.assertEqual(good["reduction"], 0.9518)
        self.gate(passage(24), passage(24, 1), *options)
        self.gate(passage(1), passage(1), *options)
        self.gate(passage(2), passage(2, 1), "--max-short", "0", "--max-interruptions", "0")
        self.gate(passage(2), passage(2, 1), "--min-reduction", "1")
        self.gate(passage(1), passage(1, 1), "--min-reduction", "nan", status=2)

    def test_each_revision_requires_its_own_pinned_digest(self):
        opts = ("--baseline-revision", "1d9c360")
        self.gate(passage(1), passage(1, 1), *opts, status=2)
        with patch(
            "tracking_gate.BASELINE_6B5",
            sha256(json.dumps(dict(frames=passage(1))).encode()).hexdigest(),
        ):
            self.gate(passage(1), passage(1, 1), *opts, status=0)

    def test_a_revision_may_pin_one_baseline_per_clip(self):
        opts = ("--baseline-revision", "b1e6583")
        self.gate(passage(1), passage(1, 1), *opts, status=2)
        digest = sha256(json.dumps(dict(frames=passage(1))).encode()).hexdigest()
        with patch("tracking_gate.BASELINE_6B6", {"0" * 64: 456, digest: 1}):
            report = self.gate(passage(1), passage(1, 1), *opts, status=0)
        self.assertEqual(report["reference"], 1)

    def test_a_clip_is_not_judged_against_another_clips_history(self):
        # Two fewer of 24 short returns would read as 95.2% of the other clip's 456.
        before, after = passage(24), passage(24, 2)
        digest = sha256(json.dumps(dict(frames=before)).encode()).hexdigest()
        with patch("tracking_gate.BASELINE_6B6", {digest: 24}):
            report = self.gate(before, after, "--baseline-revision", "b1e6583")
        self.assertIn("below required reduction", report["failures"])

    def test_verified_cut_cannot_earn_an_improvement_by_erasing_a_return(self):
        before, after = passage(1), passage(1)
        after[3]["cut"] = True
        digest = sha256(json.dumps(dict(frames=before)).encode()).hexdigest()
        with patch("tracking_gate.VERIFIED_CUTS", {digest: (3,)}):
            self.gate(before, after, status=2)  # strict by default
            result = self.gate(before, after, "--verified-cuts")
        self.assertEqual(result["verified_cuts"], [{"frame": 3, "ms": 99, "added": True}])
        for layer in ("raw", "visible", "original"):
            self.assertEqual(result["before"][layer]["short"], 0)
            self.assertEqual(result["before"][layer], result["after"][layer])
        self.assertIn("no short-gap improvement", result["failures"])

    def test_reviewed_boundaries_are_exact_and_cannot_be_supplied_by_candidate(self):
        before, after = passage(3), passage(3, 1)
        before[9]["cut"] = after[9]["cut"] = after[6]["cut"] = True
        digest = sha256(json.dumps(dict(frames=before)).encode()).hexdigest()
        option = "--verified-cuts"
        self.gate(before, before, option, status=2)  # no review for this digest
        with patch("tracking_gate.VERIFIED_CUTS", {digest: (6, 9)}):
            result = self.gate(before, after, option, status=0)
            self.assertEqual(result["before"]["visible"]["short"], 1)
            self.assertEqual(result["after"]["visible"]["short"], 0)
            for index in (3, 6, 9):
                altered = deepcopy(after)
                altered[index]["cut"] = not altered[index]["cut"]
                self.gate(before, altered, option, status=2)
            for change in (dict(ms=199), dict(pts=1), dict(gap=True), dict(cut=1)):
                altered = deepcopy(after)
                altered[6].update(change)
                self.gate(before, altered, option, status=2)
            crossed = passage(3, 2)
            crossed[6]["cut"] = crossed[9]["cut"] = True
            self.gate(before, crossed, option, status=2)
            # An ID split exactly on a verified cut still needs independent labels.
            for row in after[6:]:
                row["players"][0]["id"] = row["visible"][0] = 3
            self.assertEqual(self.gate(before, after, option)["splits"], 1)

    def test_verified_boundary_cannot_delete_a_reset_or_bridge_baseline_estimates(self):
        for before in (passage(1), passage(1, 1)):
            before[1]["cut"] = True
            digest = sha256(json.dumps(dict(frames=before)).encode()).hexdigest()
            after = passage(1)
            after[3]["cut"] = True
            with patch("tracking_gate.VERIFIED_CUTS", {digest: (3,)}):
                self.gate(before, after, "--verified-cuts", status=2)
            if before[2]["estimates"]:
                after[1]["cut"] = True
                with patch("tracking_gate.VERIFIED_CUTS", {digest: (1, 3)}):
                    self.gate(before, after, "--verified-cuts", status=2)

    def test_cannot_substitute_a_baseline_or_relax_the_target(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "substitute"
            path.write_text(json.dumps(dict(frames=passage(1))))
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["--baseline", str(path), str(path)]), 2)
            self.assertIn("digest", err.getvalue())
        for option in (("--historical-short", "10000"), ("--min-reduction", "0")):
            self.gate(passage(24), passage(24, 1), *option, status=2)
        self.gate(passage(24), passage(24, 1))

    def test_unlabelled_identity_joins_and_exchanges_cannot_earn_credit(self):
        before, after = passage(1), passage(1, 1)
        for row in after[-2:]:
            row["players"][0]["id"], row["players"][1]["id"] = 2, 1
        report = self.gate(before, after)
        self.assertEqual(report["joins"], 2)
        for row in before[-2:]:
            row["players"][1]["id"] = 3
            row["visible"] = [1, 3]
        self.assertEqual(self.gate(before, passage(1, 1))["joins"], 1)

    def test_rejects_empty_unsorted_duplicate_untracked_or_invented_ids(self):
        for rows in (
            [],
            [frame(0)],
            [frame(0, 1, visible=[])],
            [frame(0, 1), frame(0, 1)],
            [frame(0, 1), frame(1, 1, pts=0)],
            [frame(0, 1, 1)],
            [frame(0, 1, visible=[1, 1])],
            [frame(0, 1, visible=[1, 2])],
            [frame(0, 1, estimates=[1])],
            [frame(0, 1, visible=[1, 2], estimates=[2])],
            [frame(0, 1, visible=[1, 2], estimates=[2, 2])],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                evaluate(rows)
        for bad in (None, False, True, 0, -1, "1", 1.0):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                evaluate([frame(0, bad)])

    def test_cannot_improve_by_splitting_ids_or_hiding_measured_appearances(self):
        split, hidden = passage(1), passage(1)
        for row in split[-2:]:
            row["players"][1]["id"] = 3
            row["visible"] = [1, 3]
        for row in hidden[-2:]:
            row["visible"] = [1]
        self.gate(passage(1), split)
        self.gate(passage(1), hidden)

    def test_reports_newly_hidden_boxes_even_when_another_box_becomes_visible(self):
        before, after = passage(1), passage(1, 1)
        before[0]["visible"] = [1]
        after[-1]["visible"] = [1]
        result = self.gate(before, after)
        self.assertEqual(result["newly_hidden"], 1)
        self.assertEqual(result["after"]["measured_visible"], 8)

    def test_id_renumbering_allowed_but_timeline_and_measurements_must_match(self):
        before, after = passage(1), passage(1, 1)
        for row in after:
            row["players"][0]["id"] = 8
            row["visible"][0] = 8
        self.gate(before, after, status=0)
        for change in (dict(ms=1), dict(pts=1), dict(cut=True), dict(gap=True)):
            self.gate(before, [after[0] | change, *after[1:]], status=2)
        self.gate(before, after[:-1], status=2)
        for change in (
            dict(x=1),
            dict(score=0.1),
            dict(pitch=[0, 0]),
            dict(recovered=True),
            dict(estimated=True),
        ):
            changed = deepcopy(after)
            changed[0]["players"][0].update(change)
            self.gate(before, changed, status=2)
        self.gate(before, [frame(0, 1), *after[1:]], status=2)

    def test_suppressed_duplicate_still_fails_and_reports_full_timelines(self):
        rows = passage(1)
        rows[1] = frame(33, 1, 2, 3)
        result = self.gate(rows, passage(1), status=2)
        self.assertEqual(result["measurement_delta"], {"added": 0, "removed": 1})
        self.assertEqual(result["newly_hidden"], 1)
        self.assertEqual(result["after"]["visible"]["short"], 1)
        self.assertFalse(result["gate_passed"])


if __name__ == "__main__":
    unittest.main()
