# SPDX-License-Identifier: GPL-3.0-or-later
"""Генератор карт (astro/maps.py): проекция, поле покрытия, marching squares,
сборка контуров. Реальная проверка — поле затмения 2027-08-02 10:06:41 UTC.
"""

from __future__ import annotations

import math
import unittest

from astro.eclipse import jd_tt_from_utc, solar_coverage
from astro.maps import (
    assemble_loops,
    contour_levels,
    coverage_grid,
    equirect_uv,
    find_greatest_eclipse,
    grid_value,
    marching_squares,
    maximum_coverage_grid,
    uv_to_equirect,
)

DELTA_T_2027 = 69.3


def _angular_sep_deg(lat1, lon1, lat2, lon2):
    """Угловое расстояние между точками сферы (для синтетики)."""
    lat1, lon1, lat2, lon2 = (math.radians(v) for v in (lat1, lon1, lat2, lon2))
    dot = (
        math.sin(lat1) * math.sin(lat2)
        + math.cos(lat1) * math.cos(lat2) * math.cos(lon1 - lon2)
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def _synthetic_grid(center=(30.0, 40.0), r_max=20.0, step=5.0):
    """Синтетическое поле: линейный спад от центра до r_max, вне — 0."""
    nlat = int(round(180.0 / step)) + 1
    nlon = int(round(360.0 / step)) + 1
    values = []
    for i in range(nlat):
        lat = 90.0 - i * step
        for j in range(nlon):
            lon = -180.0 + j * step
            sep = _angular_sep_deg(lat, lon, *center)
            phi = max(0.0, 1.0 - sep / r_max)
            values.append(phi)
    return {"values": values, "nlat": nlat, "nlon": nlon, "step_deg": step}


class TestProjection(unittest.TestCase):
    def test_roundtrip(self):
        for lat, lon in ((0.0, 0.0), (25.687, 32.6396), (-55.0, 82.93), (90.0, -180.0)):
            u, v = equirect_uv(lat, lon)
            lat2, lon2 = uv_to_equirect(u, v)
            self.assertAlmostEqual(lat2, lat, places=9)
            self.assertAlmostEqual(lon2, lon, places=9)

    def test_edges(self):
        u, v = equirect_uv(90.0, -180.0)
        self.assertEqual((u, v), (0.0, 0.0))
        u, v = equirect_uv(-90.0, 180.0)
        self.assertEqual((u, v), (1.0, 1.0))


class TestMarchingSquaresSynthetic(unittest.TestCase):
    def test_flat_field_no_contours(self):
        grid = _synthetic_grid()
        grid["values"] = [1.0] * (grid["nlat"] * grid["nlon"])
        self.assertEqual(marching_squares(grid, 0.5), [])
        grid["values"] = [0.0] * (grid["nlat"] * grid["nlon"])
        # уровень 0.0: строгое > — контура нет (весь фон «снаружи»)
        self.assertEqual(marching_squares(grid, 0.0), [])

    def test_circle_contour_closed(self):
        grid = _synthetic_grid()
        segs = marching_squares(grid, 0.5)
        self.assertTrue(segs)
        loops = assemble_loops(segs)
        closed = [lp for lp in loops if lp["closed"]]
        self.assertEqual(len(closed), 1, f"ожидалась одна петля, получено {loops}")
        # контур ≈ окружность sep = r_max·(1−0.5) = 10° от центра
        for lat, lon in closed[0]["points"]:
            sep = _angular_sep_deg(lat, lon, 30.0, 40.0)
            self.assertLess(abs(sep - 10.0), 8.0,
                            f"точка ({lat}, {lon}) слишком далеко от окруности")

    def test_plateau_level_one(self):
        # настоящее плато φ=1 (диск sep ≤ r_max/2): контур уровня 1.0
        # огибает плато по окружности sep ≈ 12.5°
        step = 5.0
        nlat = int(round(180.0 / step)) + 1
        nlon = int(round(360.0 / step)) + 1
        values = []
        for i in range(nlat):
            lat = 90.0 - i * step
            for j in range(nlon):
                lon = -180.0 + j * step
                sep = _angular_sep_deg(lat, lon, 30.0, 40.0)
                values.append(max(0.0, min(1.0, 1.5 - sep / 25.0)))
        grid = {"values": values, "nlat": nlat, "nlon": nlon, "step_deg": step}
        segs = marching_squares(grid, 1.0)
        self.assertTrue(segs)
        loops = assemble_loops(segs)
        closed = [lp for lp in loops if lp["closed"]]
        self.assertTrue(closed)
        for lat, lon in closed[0]["points"]:
            sep = _angular_sep_deg(lat, lon, 30.0, 40.0)
            self.assertLess(abs(sep - 12.5), 8.0,
                            f"точка ({lat}, {lon}) далеко от кромки плато")


class TestCoverageLevels(unittest.TestCase):
    def test_default_levels(self):
        levels = contour_levels()
        self.assertEqual(len(levels), 11)
        self.assertEqual(levels[0], 1.0)
        self.assertEqual(levels[-1], 0.0)


class TestRealEclipse2027(unittest.TestCase):
    """Поле реального затмения 2027-08-02 10:06:41 UTC (ΔT=69.3)."""

    @classmethod
    def setUpClass(cls):
        cls.jd = jd_tt_from_utc(2027, 8, 2, 10, 6, 41, delta_t=DELTA_T_2027)
        cls.grid = coverage_grid(cls.jd, step_deg=1.0, delta_t=DELTA_T_2027)

    def test_known_points(self):
        # Люкс — внутри тотальности (ближайший узел (26, 33))
        self.assertGreaterEqual(grid_value(self.grid, 25.687, 32.6396), 0.95)
        # Новосибирск — вне затмения
        self.assertEqual(grid_value(self.grid, 55.0, 82.93), 0.0)

    def test_consistency_with_solar_coverage(self):
        for lat, lon in ((26.0, 33.0), (0.0, 20.0), (-30.0, 100.0), (60.0, -10.0)):
            ref = solar_coverage(self.jd, lat, lon, delta_t=DELTA_T_2027)["coverage"]
            got = grid_value(self.grid, lat, lon)
            self.assertAlmostEqual(got, ref, places=9)

    def test_contours_exist_and_closed(self):
        for level in (1.0, 0.9, 0.5, 0.0):
            segs = marching_squares(self.grid, level)
            self.assertTrue(segs, f"нет сегментов для уровня {level}")
            loops = assemble_loops(segs)
            closed = [lp for lp in loops if lp["closed"]]
            self.assertTrue(closed, f"нет замкнутых петель для уровня {level}")
        # петля тотальности мала и в Северной Африке
        segs = marching_squares(self.grid, 1.0)
        loops = [lp for lp in assemble_loops(segs) if lp["closed"]]
        lats = [p[0] for lp in loops for p in lp["points"]]
        lons = [p[1] for lp in loops for p in lp["points"]]
        self.assertGreater(min(lats), 10.0)
        self.assertLess(max(lats), 45.0)
        self.assertGreater(min(lons), 5.0)
        self.assertLess(max(lons), 50.0)


class TestGreatestEclipseAndMaxField(unittest.TestCase):
    """Момент наибольшей фазы и поле максимального покрытия (режим «лента»)."""

    @classmethod
    def setUpClass(cls):
        cls.jd = jd_tt_from_utc(2027, 8, 2, 10, 6, 41, delta_t=DELTA_T_2027)

    def test_find_greatest_eclipse(self):
        t_max, dist = find_greatest_eclipse(self.jd, delta_t=DELTA_T_2027)
        drift_sec = (t_max - self.jd) * 86400.0
        self.assertLess(abs(drift_sec), 120.0,
                        f"наибольшая фаза смещена на {drift_sec:.0f} с")
        # ось тени должна проходить сквозь Землю (тотальность)
        self.assertLess(dist, 6378.137)

    def test_maximum_coverage_grid(self):
        # сетка 2° — быстро; время события ~5 ч → ~60 кадров
        grid = maximum_coverage_grid(self.jd, step_deg=2.0,
                                     delta_t=DELTA_T_2027)
        self.assertGreater(grid["n_times"], 10)
        # Люкс: максимум = тотальность
        self.assertGreaterEqual(grid_value(grid, 25.687, 32.6396), 0.999)
        # Новосибирск: вне затмения
        self.assertEqual(grid_value(grid, 55.0, 82.93), 0.0)
        # поле максимального ≥ моментного в любой проверенной точке
        moment = coverage_grid(grid["jd_tt"], step_deg=2.0,
                               delta_t=DELTA_T_2027)
        for lat, lon in ((26.0, 32.0), (30.0, 20.0), (0.0, 30.0),
                         (-20.0, 60.0), (50.0, 10.0)):
            self.assertGreaterEqual(
                grid_value(grid, lat, lon) + 1e-12,
                grid_value(moment, lat, lon),
                f"max < moment на ({lat}, {lon})",
            )

    def test_numpy_pure_consistency(self):
        # векторный и чистый пути должны совпадать (сетка 4°, окно 10 мин)
        kw = dict(step_deg=4.0, delta_t=DELTA_T_2027, time_step_min=10.0)
        g_np = maximum_coverage_grid(self.jd, use_numpy=True, **kw)
        g_py = maximum_coverage_grid(self.jd, use_numpy=False, **kw)
        self.assertEqual(g_np["n_times"], g_py["n_times"])
        self.assertEqual(g_np["nlat"], g_py["nlat"])
        for i in range(0, len(g_np["values"]), 997):
            self.assertAlmostEqual(
                g_np["values"][i], g_py["values"][i], delta=1e-12,
                msg=f"расхождение на индексе {i}",
            )


if __name__ == "__main__":
    unittest.main()