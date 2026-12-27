"""CL-18 (BUG-23): changing trains takes as long as the MTA says it does at that station."""
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from . import router
from . import transit as tr
from .management.commands.build_transfers import build

SEVENTY_SECOND_123 = "313"  # express and local across the platform
PENN_ACE, W4, HUDSON_YARDS = "164", "167", "471"
HERALD_NQRW, HERALD_BDFM = "12", "227"
CORTLANDT, PARK_PL = "21", "331"
LEX_63, FIFTY_NINTH_456, LEX_59_NRW = "223", "400", "7"  # the MTA's free out-of-system transfers
LIVONIA, JUNIUS = "135", "349"
MINUTE = 60


def row(a, b, seconds, kind="2"):
    return {"from_stop_id": a, "to_stop_id": b, "transfer_type": kind, "min_transfer_time": str(seconds)}


class ChangeTimeTests(SimpleTestCase):
    def test_across_the_platform_only_counts_going_the_same_way(self):
        self.assertEqual(tr.change_seconds(SEVENTY_SECOND_123, same_direction=True), 1 * MINUTE)
        self.assertEqual(tr.change_seconds(SEVENTY_SECOND_123, same_direction=False), 3 * MINUTE)

    def test_stations_with_a_long_way_between_platforms(self):
        for same_direction in (True, False):
            self.assertEqual(tr.change_seconds(PENN_ACE, same_direction), 5 * MINUTE)
            self.assertEqual(tr.change_seconds(W4, same_direction), 3 * MINUTE)  # two levels: the slower one counts

    def test_places_the_mta_does_not_list(self):
        self.assertEqual(tr.change_seconds(HUDSON_YARDS), 3 * MINUTE)  # a subway station
        self.assertEqual(tr.change_seconds("bus:400001"), 2 * MINUTE)

    def test_walks_inside_a_station_take_the_mtas_time_or_the_walk_if_longer(self):
        links = tr._graph()[2]
        minutes = lambda a, b: next(m for other, m, _ in links[a] if other == b)
        self.assertEqual(minutes(HERALD_NQRW, HERALD_BDFM), 3)  # was 1.0
        self.assertEqual(minutes(CORTLANDT, PARK_PL), 7)
        self.assertEqual(tr.passage_minutes(HERALD_NQRW, HERALD_BDFM, 9.5), 9.5)
        self.assertEqual(tr.passage_minutes("1", "2", 4.2), 4.2)  # not a pair the MTA lists

    def test_the_mtas_time_counts_on_a_street_walk_too(self):
        # BUG-70 (CX-26 case 31): Lexington Av/63 St to 59 St (4/5/6) is a free transfer along the street. The
        # MTA lists 5 minutes for it; the walk alone was 4.4, so M -> 5 changes were planned with 270 s.
        links = tr._graph()[2]
        walk = lambda a, b: next((m, inside) for other, m, inside in links[a] if other == b)
        for a, b in ((LEX_63, FIFTY_NINTH_456), (FIFTY_NINTH_456, LEX_63), (LEX_63, LEX_59_NRW), (LIVONIA, JUNIUS)):
            minutes, inside = walk(a, b)
            self.assertFalse(inside)  # still a walk on the street, not a passage
            self.assertEqual(minutes, 5, (a, b))


class RouterTests(SimpleTestCase):
    def arrive(self, second_direction="N", **options):
        first = router.Route("1", "N", ["A", "B"], [0, 600], [0])
        second = router.Route("2", second_direction, ["B", "C"], [0, 600], [660, 780, 900])
        change = lambda sid, same: 60 if same else 180
        found = router.raptor([first, second], router.index_routes([first, second]), {}, [("A", 0)], {"C": 0}, 0,
                              router.Options(change=change, **options))
        return found[-1]["arrive"]

    def test_the_wait_depends_on_the_way_you_change(self):
        self.assertEqual(self.arrive("N"), 660 + 600)  # one minute, across the platform
        self.assertEqual(self.arrive("S"), 780 + 600)  # three minutes, over the bridge

    def test_extra_time_for_elevators_on_walks_between_platforms(self):
        first = router.Route("1", "N", ["A", "B"], [0, 600], [0])
        second = router.Route("2", "N", ["X", "C"], [0, 600], [780, 900])
        walks = {"B": [("X", 3, True)]}
        arrive = lambda extra: router.raptor([first, second], router.index_routes([first, second]), walks, [("A", 0)], {"C": 0}, 0,
                                             router.Options(passage_extra=extra))[-1]["arrive"]
        self.assertEqual((arrive(0), arrive(120)), (780 + 600, 900 + 600))


class BuildTests(SimpleTestCase):
    def test_the_longest_time_counts_when_a_station_has_several_platform_ids(self):
        data = build([row("A32", "A32", 0), row("A32", "D20", 180), row("D20", "D20", 0)])
        self.assertEqual(data["same"], {W4: 180})

    def test_other_transfer_types_and_unknown_stops_are_ignored(self):
        self.assertEqual(build([row("A32", "A32", 90, kind="3"), row("ZZZ", "A32", 90)])["same"], {})

    def test_a_broken_download_never_replaces_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / "transfers.txt", Path(folder) / "out.json"
            for text in ("", "from_stop_id,to_stop_id,transfer_type,min_transfer_time\nA32,A32,2,0\n", "<html>Not found</html>\n<p>\n"):
                source.write_text(text)
                with self.assertRaises(CommandError):
                    call_command("build_transfers", transfers=str(source), out=str(out))
                self.assertFalse(out.exists())
