"""Identity through tackles, merged boxes and duplicate boxes. Synthetic numbers only."""

import unittest
from importlib.util import find_spec

if find_spec("cv2"):
    import numpy as np

    from api.association import assign, keep_established
    from api.detection import Tracks


def box(x, y, w, h, team: str | None = "A"):
    return dict(x=x, y=y, w=w, h=h, team=team)


@unittest.skipUnless(find_spec("cv2"), "tracking needs the vision requirements")
class Identity(unittest.TestCase):
    def setUp(self):
        self.tracks = Tracks()

    def frame(self, ms, *people, reverse=False):
        shirt = np.eye(16)[0]
        seen = [dict(p) for p in (people[::-1] if reverse else people)]
        self.tracks.update(seen, ms, [shirt] * len(seen))
        ids = [p["id"] for p in seen]
        return ids[::-1] if reverse else ids

    def follow(self, *, until, box_=None, start=0):
        for ms in range(start, until, 25):
            ids = self.frame(ms, box_ or box(100, 50, 30, 38))
        return ids[0], until - 25

    def test_merged_box_and_stale_sliver_never_take_an_established_identity(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.tracks = Tracks()
                player = box(100, 50, 30, 38)
                self.follow(until=100)
                # One stray sliver beside the player, two seconds before the tackle.
                self.frame(100, player, box(78, 62, 19, 48), reverse=reverse)
                mine, last = self.follow(until=2000, start=125)
                # The detector merges the tackle into one box, then returns both
                # the merged box and a tight box on the player.
                merged = box(98, 50, 49, 62)
                self.assertEqual(self.frame(last + 25, merged), [mine])
                both = self.frame(
                    last + 50, box(92, 50, 34, 39), box(101, 55, 48, 59, None), reverse=reverse
                )
                # The player keeps the tight box. The leftover merged box may get
                # another ID; it must not carry the player's identity away.
                self.assertEqual(both[0], mine)
                for ms in (last + 75, last + 100, last + 175):
                    self.assertEqual(self.frame(ms, box(90, 50, 33, 39)), [mine])

    def test_young_track_cannot_outbid_an_established_one(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.tracks = Tracks()
                mine, last = self.follow(until=400)
                shadow = self.frame(last + 25, box(100, 50, 30, 38), box(112, 50, 30, 38),
                                    reverse=reverse)
                self.assertEqual(shadow[0], mine)
                # The older track fits the full box best, but the lower total
                # cost would leave it the crop.
                ids = self.frame(last + 50, box(96, 50, 30, 48), box(95, 50, 24, 38),
                                 reverse=reverse)
                self.assertEqual(ids, [mine, shadow[1]])

    def test_two_distinct_people_are_still_assigned_together(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.tracks = Tracks()
                mine, last = self.follow(until=400)
                other = self.frame(last + 25, box(100, 50, 30, 38), box(112, 50, 30, 38))[1]
                # These two boxes barely share half a body, so they are two people.
                # Age must not override the best assignment for both.
                ids = self.frame(last + 50, box(106, 50, 30, 38), box(92, 50, 30, 38),
                                 reverse=reverse)
                self.assertEqual(ids, [other, mine])

    def test_priority_never_takes_the_box_of_a_distinct_person(self):
        mine, last = self.follow(until=400)
        other = self.frame(last + 25, box(100, 50, 30, 38), box(108, 50, 30, 38))[1]
        # The taller box fits the older track better but overlaps the other box
        # only halfway, so it belongs to someone else.
        ids = self.frame(last + 50, box(100, 50, 30, 48), box(86, 50, 30, 38))
        self.assertEqual(ids, [other, mine])

    def test_priority_never_crosses_kits(self):
        unread = box(100, 50, 30, 38, None)  # this track's kit was never readable
        mine, last = self.follow(until=400, box_=unread)
        other = self.frame(last + 25, unread, box(112, 50, 30, 38, None))[1]
        # A player in one kit stands in front, hiding most of a player in the other.
        ids = self.frame(last + 50, box(96, 50, 30, 48, "A"), box(95, 50, 24, 38, "B"))
        self.assertEqual(ids, [other, mine])

    def test_teammate_standing_in_front_is_not_a_duplicate_box(self):
        rear, last = self.follow(until=400)
        front = self.frame(last + 25, box(100, 50, 30, 38), box(120, 48, 34, 44))[1]
        self.frame(last + 50, box(100, 50, 30, 38), box(112, 48, 34, 44))
        # Only part of the rear player shows, inside the teammate's box. Their
        # heads are at different heights, unlike a box and a crop of it.
        for ms, x in ((last + 75, 101), (last + 100, 97)):
            ids = self.frame(ms, box(108, 55, 23, 36), box(x, 48, 34, 44))
            self.assertEqual(ids, [rear, front])

    def test_a_miss_restarts_the_wait_before_growth_is_accepted(self):
        mine, last = self.follow(until=400)
        merged = box(95, 45, 46, 58)
        self.assertEqual(self.frame(last + 25, merged), [mine])
        for ms in range(last + 50, last + 225, 25):
            self.frame(ms)
        self.assertEqual(self.frame(last + 225, merged), [mine])
        # Two merged sightings far apart are not lasting growth, so the track keeps
        # its old size and an unread box that tall is still someone else.
        self.assertNotEqual(self.frame(last + 250, box(95, 45, 46, 58, None)), [mine])

    def decide(self, costs, boxes):
        """One real association decision: track 0 is established, track 1 is not.

        The joint optimum gives the established track the second box.
        """
        costs = np.array(costs)
        pairs = assign(costs)
        self.assertEqual(sorted(pairs), [(0, 1), (1, 0)])
        return sorted(keep_established(pairs, costs, [True, False], boxes))

    def test_lower_body_crop_does_not_take_over_from_the_established_track(self):
        # A player's legs detected as a second box: it shares the feet, not the head.
        boxes = [box(90, 322, 28, 67), box(93, 339, 18, 49)]
        self.assertEqual(self.decide([[-0.69, -0.52], [-0.48, -0.12]], boxes), [(0, 0), (1, 1)])

    def test_wider_box_of_the_same_height_is_not_a_fuller_view(self):
        # The wider box took in part of a neighbour. The established track is
        # as well off on the narrow one, so the joint decision stands.
        boxes = [box(699, 258, 33, 54, "B"), box(709, 258, 23, 52, "B")]
        self.assertEqual(self.decide([[-0.79, -0.67], [-0.22, -0.09]], boxes), [(0, 1), (1, 0)])

    def test_crops_around_a_revived_stale_track_leave_the_identity_in_place(self):
        # One stray box starts a track that is never followed. A second later a
        # duplicate crop revives it beside the established player.
        self.frame(0, box(92, 312, 22, 66))
        for ms in range(42, 1008, 42):
            mine = self.frame(ms, box(84, 322, 30, 66))[0]
        for n, boxes in enumerate((
            [box(87, 322, 29, 66), box(86, 322, 18, 46)],
            [box(91, 328, 26, 60), box(87, 321, 20, 46)],
            [box(90, 322, 28, 67), box(93, 339, 18, 49)],
            [box(91, 323, 28, 67)],
        )):
            self.assertEqual(self.frame(1050 + 42 * n, *boxes)[0], mine, boxes)

    def test_sightings_split_by_misses_do_not_establish_a_track(self):
        # Two sightings, two missed frames, again and again.
        for ms in range(0, 600, 25):
            self.frame(ms, *([box(100, 50, 30, 38)] if ms % 100 < 50 else []))
        self.assertLess(max(self.tracks.seen.values()), 80)

    def test_stale_established_track_does_not_take_over_from_the_one_on_the_player(self):
        stale, last = self.follow(until=400, box_=box(100, 50, 30, 48))
        # The old track's player is gone for 150 ms. A newer track picks up
        # someone close by, who then appears as a full box and a crop.
        newer = self.frame(last + 150, box(130, 50, 30, 40))[0]
        self.assertNotEqual(newer, stale)
        both = self.frame(last + 175, box(110, 50, 30, 48), box(112, 50, 24, 36))
        self.assertEqual(both[0], newer)
        for k in range(1, 9):
            self.assertEqual(self.frame(last + 175 + 25 * k, box(110 + 3 * k, 50, 30, 48)), [newer])

    def test_stale_established_track_cannot_take_over_after_one_missed_sample(self):
        stale, last = self.follow(until=400, box_=box(100, 50, 30, 48))
        # A second track starts near the lost player, is missed once, then comes
        # back as a full box and a crop. It fits the full box far better.
        newer = self.frame(last + 150, box(132.9, 50, 30, 44, "B"))[0]
        self.assertNotEqual(newer, stale)
        self.frame(last + 175)
        both = self.frame(
            last + 200,
            box(125.9, 50, 30, 48, None),
            box(127.557, 50, 18.79, 36.733, None),
        )
        self.assertEqual(both[0], newer)
        for k in range(1, 5):
            full = box(125.9 + 2 * k, 50, 30, 48, None)
            self.assertEqual(self.frame(last + 200 + 25 * k, full), [newer])

    def test_established_track_is_never_moved_onto_the_smaller_crop(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.tracks = Tracks()
                mine, last = self.follow(until=400)
                other = self.frame(last + 25, box(100, 50, 30, 38), box(112, 50, 30, 38))[1]
                # A full box and a crop of it. Priority must not hand the crop to
                # the older track: it would then lose the player to the other ID.
                ids = self.frame(last + 50, box(98, 50, 30, 48), box(99, 50, 24, 38),
                                 reverse=reverse)
                self.assertEqual(ids, [mine, other])

    def test_briefly_missed_long_track_is_not_treated_as_young(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.tracks = Tracks()
                first, second = box(100, 50, 30, 38), box(112, 50, 30, 38)
                for ms in range(0, 400, 25):
                    mine = self.frame(ms, first, second)[0]
                for ms in range(400, 550, 25):
                    other = self.frame(ms, second)[0]
                ids = self.frame(550, box(110, 50, 30, 40), box(115, 50, 30, 38),
                                 reverse=reverse)
                self.assertEqual(ids, [mine, other])

    def test_stale_established_track_does_not_outrank_a_tracked_newcomer(self):
        mine, last = self.follow(until=200)
        newcomer = self.frame(last + 200, box(145, 50, 30, 38))[0]
        self.assertNotEqual(newcomer, mine)
        self.assertEqual(self.frame(last + 233, box(128, 50, 30, 38)), [newcomer])

    def test_returning_after_a_brief_occlusion_keeps_the_identity(self):
        mine, last = self.follow(until=400)
        for ms in range(last + 25, last + 300, 25):
            self.frame(ms)
        self.assertEqual(self.frame(last + 300, box(102, 50, 30, 38)), [mine])

    def test_growth_in_height_alone_is_a_player_coming_out_of_cover(self):
        mine, last = self.follow(until=400)
        self.assertEqual(self.frame(last + 25, box(100, 50, 30, 55)), [mine])
        # Accepted as the new size at once, so an unclear shirt still matches.
        self.assertEqual(self.frame(last + 50, box(100, 50, 30, 58, None)), [mine])

    def test_growth_that_lasts_is_accepted_as_the_new_size(self):
        mine, last = self.follow(until=400)
        for ms in range(last + 25, last + 275, 25):
            self.assertEqual(self.frame(ms, box(92, 45, 46, 58)), [mine])
        self.assertEqual(self.frame(last + 275, box(92, 45, 46, 60, None)), [mine])


if __name__ == "__main__":
    unittest.main()
