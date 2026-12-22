"""Tests for fetch_data.py and profile.py on made-up roads. Run: python -m unittest engine.test_profile"""
import math
import unittest

import numpy as np

from engine import fetch_data as f
from engine import profile as p

CFG = {"point_spacing_m": 10, "despike_window_m": 90, "smoothing_window_m": 300,
       "grade_half_window_m": 50, "radius_half_chord_m": 30}
X0, Y0 = 720000, 992000  # near Thenmala, UTM 43N


def road(xy, structures=()):
    lon, lat = f.TO_UTM.transform(*(np.asarray(xy, dtype=float) + (X0, Y0)).T, direction="INVERSE")
    return {"properties": {"structures": list(structures)},
            "geometry": {"coordinates": np.column_stack([lon, lat]).tolist()}}


def profile(xy, height_at_x=lambda x: 0 * x, structures=()):
    heights = lambda lon, lat: height_at_x(f.TO_UTM.transform(lon, lat)[0] - X0)
    return p.build_profile(road(xy, structures), CFG, heights)


def piece(*xy, structures=()):
    return np.array(road(xy)["geometry"]["coordinates"]), list(structures)


def lonlat(x, y):
    return f.TO_UTM.transform(x + X0, y + Y0, direction="INVERSE")


class ProfileTest(unittest.TestCase):
    def test_straight_flat_road(self):
        points = profile([(0, 0), (1005, 0)])
        self.assertEqual([q["chainage_m"] for q in points], [10 * i for i in range(101)])
        for q in points:
            self.assertEqual((q["curve_radius_m"], q["curve_dir"], q["grade_pct"]), (9999, "straight", 0))

    def test_circle_radius_and_direction(self):
        angles = np.linspace(0, 4, 400)
        left = [(100 * math.cos(a), 100 * math.sin(a)) for a in angles]
        for line, direction in ((left, "left"), (left[::-1], "right")):
            for q in profile(line):
                self.assertAlmostEqual(q["curve_radius_m"], 100, delta=5)
                self.assertEqual(q["curve_dir"], direction)

    def test_steady_slope_up_to_the_ends(self):
        for q in profile([(0, 0), (2000, 0)], lambda x: 0.05 * x):
            self.assertAlmostEqual(q["grade_pct"], 5, delta=0.1)
            self.assertLess(q["elev_quality"], 0.1)

    def test_cleaning_keeps_a_crest_and_removes_noise_and_spikes(self):
        def bumpy(x):
            crest = 20 * np.exp(-((x - 2000) / 300) ** 2)
            spike = np.where(abs(x - 500) < 15, 12, 0)  # one tall tree or building, about one terrain pixel
            # Independent error every 30 m, like the terrain pixels
            return crest + spike + np.interp(x, np.arange(0, 4001, 30), np.random.default_rng(1).normal(0, 1.2, 134))
        points = profile([(0, 0), (4000, 0)], bumpy)
        heights = np.array([q["elev_m"] for q in points])
        self.assertAlmostEqual(heights[190:211].max(), 20, delta=2.5)
        self.assertLess(abs(heights[:120]).max(), 2.5)  # the 12 m spike is gone

    def test_bridge_becomes_a_straight_slope(self):
        valley = lambda x: np.where(abs(x - 1000) < 90, -30, 0)
        points = profile([(0, 0), (900, 0), (1100, 0), (2000, 0)], valley,
                         [{"kind": "bridge", "from_vertex": 1, "to_vertex": 2}])
        self.assertEqual({q["structure"] for q in points}, {"", "bridge"})
        self.assertLess(max(abs(q["elev_m"]) for q in points), 0.01)


class RoadTest(unittest.TestCase):
    def test_pieces_join_in_order_without_side_stubs(self):
        pieces = [piece((200, 0), (100, 0)), piece((0, 0), (100, 0)), piece((100, 0), (100, 80)),
                  piece((200, 0), (300, 0), structures=[("bridge", 0.25, 0.5)])]
        path, kinds = f.join_pieces(pieces, lonlat(0, 0), lonlat(300, 0))
        x = [round(f.TO_UTM.transform(*q)[0] - X0) for q in path]
        self.assertEqual(x, [0, 100, 200, 225, 250, 300])
        self.assertEqual(kinds, [None, None, None, "bridge", None])

    def test_short_gap_is_bridged_and_long_gap_stops(self):
        first = piece((0, 0), (100, 0))
        _, kinds = f.join_pieces([first, piece((130, 0), (300, 0))], lonlat(0, 0), lonlat(300, 0))
        self.assertEqual(kinds, [None, "gap", None])
        with self.assertRaisesRegex(SystemExit, "gap longer than 50 m"):
            f.join_pieces([first, piece((160, 0), (300, 0))], lonlat(0, 0), lonlat(300, 0))

    def test_start_far_from_the_road_stops(self):
        with self.assertRaisesRegex(SystemExit, "start point is 500 m"):
            f.join_pieces([piece((0, 0), (100, 0))], lonlat(0, 500), lonlat(100, 0))

    def test_road_number_spellings(self):
        def row(ref, network="IN:NH"): return {"routes": [{"network": network, "ref": ref}]}
        for ref in ("744", "NH744", "NH 744", "NH-744"):
            self.assertTrue(f.is_route(row(ref), 744))
        for other in (row("1744"), row(None), row("744", "IN:SH:KL"), {"routes": None}):
            self.assertFalse(f.is_route(other, 744))

    def test_height_cells_cross_tile_edges(self):
        # A tile holds pixels from its west edge up to one pixel before its east edge, and the same from north to south.
        lon, lat = np.array([77 - 0.25 / 3600]), np.array([9 + 0.25 / 3600])
        total, tiles = 0, set()
        for tile_lon, tile_lat, row, col, weight in f.dem_cells(lon, lat):
            self.assertTrue(0 <= row[0] < 3600 and 0 <= col[0] < 3600)
            tiles.add((int(tile_lon[0]), int(tile_lat[0])))
            pixel_lon, pixel_lat = tile_lon + col / 3600, tile_lat + 1 - row / 3600
            total += weight * np.array([pixel_lon[0], pixel_lat[0], 1])
        self.assertEqual(tiles, {(76, 8), (76, 9), (77, 8), (77, 9)})
        np.testing.assert_allclose(total, [lon[0], lat[0], 1])


if __name__ == "__main__":
    unittest.main()
