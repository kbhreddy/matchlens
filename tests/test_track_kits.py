"""Offline kit votes use only the measurements of one stitched track in a shot."""

import unittest
from copy import deepcopy

from api.track_kits import vote_kits

SWATCH = "#ddcc44"
UNKNOWN = {"team": None, "color": None, "role": "unknown"}


def player(track=1, team=None, **overrides):
    return dict(id=track, team=team, score=0.9, x=480, y=200, w=30, h=60, pitch=None) | overrides


def sequence(teams, step=40) -> list[dict]:
    return [
        dict(ms=i * step, cut=False, gap=False, players=[player(team=team)])
        for i, team in enumerate(teams)
    ]


def votes(frames, width=1000, height=600) -> list[dict]:
    vote_kits(frames, width, height)
    return [f["players"][0]["consensus"] for f in frames if f["players"]]


class TrackKits(unittest.TestCase):
    def test_fills_unknowns_without_rewriting_measurements_or_voting_from_recoveries(self):
        frames = sequence(["A", "A", None, "A", "A", None, "A"])
        for i in (2, 3, 4):
            frames[i]["players"].append(player(2, "B", recovered=True))
        original = deepcopy(frames)
        result = votes(frames)
        self.assertEqual(result, [dict(team="A", color=None, role="player")] * len(frames))
        for f in frames:
            del f["players"][0]["consensus"]
        self.assertEqual(frames, original)

    def test_confidence_overrules_a_weak_outlier_but_not_a_conflicting_run(self):
        frames = sequence(["B", "B", "B", "A", "A", "B", "B", "B"])
        self.assertEqual(votes(frames), [UNKNOWN] * len(frames))
        for i in (3, 4):
            frames[i]["players"][0]["score"] = 0.3
        self.assertTrue(all(c["team"] == "B" for c in votes(frames)))

    def test_reset_and_sparse_evidence(self):
        for boundary in ("cut", "gap"):
            frames = sequence(["A"] * 6 + ["B"] * 6 + [None] * 6)
            frames[6][boundary] = frames[12][boundary] = True
            self.assertEqual([c["team"] for c in votes(frames)], ["A"] * 6 + ["B"] * 6 + [None] * 6)
        frames = sequence([None] * 15 + ["A"] + [None] * 15)
        self.assertEqual(votes(frames), [UNKNOWN] * len(frames))

    def test_sparse_single_reading_never_votes_by_itself(self):
        self.assertEqual(votes(sequence([None, "A", None], step=140)), [UNKNOWN] * 3)

    def test_stitched_fragments_share_votes_but_missing_time_adds_no_support(self):
        frames = sequence(["A"] * 6 + [None] * 16 + [None] * 3)
        for f in frames[6:-3]:
            f["players"].clear()
        self.assertEqual([c["team"] for c in votes(frames)], ["A"] * 9)
        self.assertFalse(any(f["players"] for f in frames[6:-3]))
        frames = sequence(["A", "A", "A"], step=700)
        self.assertEqual(votes(frames), [UNKNOWN] * 3)

    def test_swatch_without_independent_role_evidence_stays_unknown(self):
        frames = sequence([None] * 24)
        for f in frames[4:]:
            f["players"][0]["color"] = SWATCH
        self.assertEqual(votes(frames), [dict(team=None, color=SWATCH, role="unknown")] * 24)

    def test_formation_and_goal_area_support_are_scale_and_rate_independent(self):
        for factor, step in ((1, 40), (2, 20), (3, 17)):
            frames = sequence([None] * (1200 // step), step)
            for f in frames:
                f["players"][0]["color"] = SWATCH
                for i, (x, y) in enumerate(((240, 120), (760, 150), (400, 370))):
                    for j, team in enumerate(("A", "B")):
                        f["players"].append(player(2 + 2 * i + j, team, x=x + j * 40, y=y))
                for p in f["players"]:
                    for key in ("x", "y", "w", "h"):
                        p[key] *= factor
            result = votes(frames, 1000 * factor, 600 * factor)
            self.assertTrue(all(c["role"] == "official" for c in result))
            for f in frames:
                f["players"][0].update(x=50 * factor, pitch=[4.5, 34])
            result = votes(frames, 1000 * factor, 600 * factor)
            self.assertTrue(all(c["role"] == "goalkeeper" for c in result))

    def test_sustained_same_shirt_on_both_sides_of_a_shadow(self):
        samples = ["B"] * 6 + [None] * 16 + ["B"] * 6
        self.assertTrue(all(c["team"] == "B" for c in votes(sequence(samples))))
        mixed = samples[:-6] + ["A"] * 6
        self.assertEqual(votes(sequence(mixed)), [UNKNOWN] * len(mixed))

    def test_concurrent_swatch_is_evidence_distinct_from_opposing_team(self):
        frames = sequence(["B"] * 20)
        for frame in frames[4:]:
            frame["players"][0]["color"] = SWATCH
        self.assertTrue(all(c["color"] == SWATCH for c in votes(frames)))
        for frame in frames[4:]:
            frame["players"][0]["team"] = None
        self.assertEqual(votes(frames), [UNKNOWN] * 20)

    def test_long_majority_cannot_repaint_a_sustained_opposing_shirt(self):
        for dt in (20, 40):
            frames = sequence(["B"] * (600 // dt) + [None] * 5 + ["A"] * (6000 // dt), dt)
            self.assertTrue(all(v == UNKNOWN for v in votes(frames)))

    def test_split_starts_at_first_supported_reading_and_preserves_weak_boxes(self):
        from api.track_kits import split_tracklets

        rows = sequence(["A"] * 7 + [None] + ["B"] * 7 + ["A"] * 7)
        rows[7]["players"][0].update(recovered=True, score=0.14)
        rows[-1]["players"].append(player(2, "A"))
        original = deepcopy(rows)
        split_tracklets(rows)
        self.assertEqual([f["players"][0]["id"] for f in rows], [1] * 8 + [3] * 7 + [4] * 7)
        for old, row in zip(original, rows, strict=True):
            for p, q in zip(old["players"], row["players"], strict=True):
                expected = dict(p, id=q["id"])
                if p["id"] != q["id"]:
                    expected["association_id"] = p["id"]
                self.assertEqual(q, expected)
        vote_kits(rows, 1000, 600)
        self.assertNotIn("consensus", rows[7]["players"][0])
        self.assertEqual(rows[8]["players"][0]["consensus"]["team"], "B")

    def test_split_threshold_is_inclusive_and_applies_to_distinct_swatches(self):
        from api.track_kits import split_tracklets

        for step, count in ((20, 6), (50, 3)):
            for score in (0.899, 0.9):
                with self.subTest(step=step, score=score):
                    rows = sequence(["A"] * 12 + [None] * count, step)
                    for f in rows[12:]:
                        f["players"][0].update(score=score, color=SWATCH)
                    split_tracklets(rows)
                    self.assertEqual(rows[-1]["players"][0]["id"], 2 if score == 0.9 else 1)

    def test_swatch_majority_cannot_repaint_sustained_team_or_other_swatch(self):
        from api.track_kits import split_tracklets

        for other in (None, "#5577bb"):
            rows = sequence([None] * 60)
            for i, f in enumerate(rows):
                if i < 54 or other:
                    f["players"][0]["color"] = SWATCH if i < 54 else other
                else:
                    f["players"][0]["team"] = "A"
            self.assertEqual(votes(deepcopy(rows)), [UNKNOWN] * 60)
            split_tracklets(rows)
            self.assertEqual(rows[54]["players"][0]["id"], 2)

    def test_isolated_readings_cannot_accumulate_across_missing_time(self):
        from api.track_kits import split_tracklets

        rows = sequence(["A"] * 6 + ["B"] * 3)
        rows[-1]["ms"] += 500
        split_tracklets(rows)
        self.assertEqual({f["players"][0]["id"] for f in rows}, {1})

    def test_same_team_alternate_does_not_create_repeated_fragments(self):
        from api.track_kits import split_tracklets

        rows = sequence(["B"] * 36)
        for row in rows[6:30]:
            row["players"][0]["color"] = SWATCH
        split_tracklets(rows)
        self.assertEqual({f["players"][0]["id"] for f in rows}, {1})

    def test_lab_vote_never_rewrites_association_evidence_or_counts_recoveries(self):
        from api.track_kits import split_tracklets

        rows = sequence(["A"] * 20)
        for f in rows:
            f["players"][0]["lab_team"] = "B"
        for f in rows[8:12]:
            f["players"][0].update(recovered=True, lab_team="A")
        split_tracklets(rows)
        self.assertTrue(all(f["players"][0]["team"] == "A" for f in rows))
        self.assertEqual({f["players"][0]["id"] for f in rows}, {1})
        vote_kits(rows, 1000, 600)
        for f in rows:
            p = f["players"][0]
            if p.get("recovered"):
                self.assertNotIn("consensus", p)
            else:
                self.assertEqual(p["consensus"]["team"], "B")
