# SPDX-License-Identifier: GPL-3.0-or-later
"""Проверка раскладки сферы astro/layout.py (этап 3a, без bpy)."""

import math
import unittest

from astro.layout import (
    M_BRIGHT,
    M_FAINT,
    R_MAX,
    R_MIN,
    R_UNIFORM,
    WEIGHT_BOOST,
    celestial_to_position,
    sample_arc_dots,
    star_dot_radius,
    subdivide_arc,
)


def _angle_deg(p: tuple[float, float, float], q: tuple[float, float, float]) -> float:
    """Угол между векторами в градусах (для тестов разбиения дуг)."""
    n1 = math.sqrt(sum(c * c for c in p))
    n2 = math.sqrt(sum(c * c for c in q))
    dot = sum(a * b / (n1 * n2) for a, b in zip(p, q))
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


class TestCelestialToPosition(unittest.TestCase):
    def test_zenith(self):
        # Объект в зените: H = 0 и Dec = широта → alt = 90°.
        lat = 55.7558
        pos = celestial_to_position(100.0, lat, 100.0, lat, 100.0)
        self.assertAlmostEqual(pos[0], 0.0, delta=1e-9)
        self.assertAlmostEqual(pos[1], 0.0, delta=1e-9)
        self.assertAlmostEqual(pos[2], 100.0, delta=1e-9)

    def test_west_at_equator(self):
        # Экватор, H = +90° (запад от меридиана): alt = 0, az = 270°
        # → x = восток = −R.
        pos = celestial_to_position(0.0, 0.0, 90.0, 0.0, 100.0)
        self.assertAlmostEqual(pos[0], -100.0, delta=1e-6)
        self.assertAlmostEqual(pos[1], 0.0, delta=1e-6)
        self.assertAlmostEqual(pos[2], 0.0, delta=1e-6)

    def test_meridian_at_lat45(self):
        # lat = 45°, H = 0, Dec = 0: alt = 45°, az = 180° (юг)
        # → ENU: (0, −cos45, sin45)·R.
        pos = celestial_to_position(200.0, 0.0, 200.0, 45.0, 100.0)
        c = math.cos(math.radians(45.0)) * 100.0
        self.assertAlmostEqual(pos[0], 0.0, delta=1e-6)
        self.assertAlmostEqual(pos[1], -c, delta=1e-6)
        self.assertAlmostEqual(pos[2], c, delta=1e-6)

    def test_below_horizon(self):
        # lat = 0°, H = 180°, Dec = −80°: alt = −10° → z < 0.
        pos = celestial_to_position(0.0, -80.0, 180.0, 0.0, 100.0)
        self.assertLess(pos[2], 0.0)

    def test_all_on_sphere(self):
        # Любая позиция лежит на сфере радиуса R.
        cases = (
            (10.0, 30.0, 100.0, 55.0),
            (200.0, -63.0, 40.0, -33.0),
            (359.9, 89.0, 123.4, 0.0),
        )
        for ra, dec, lst, lat in cases:
            pos = celestial_to_position(ra, dec, lst, lat, 100.0)
            norm = math.sqrt(sum(c * c for c in pos))
            self.assertAlmostEqual(norm, 100.0, delta=1e-6)


class TestStarDotRadius(unittest.TestCase):
    def test_magnitude_endpoints(self):
        self.assertAlmostEqual(star_dot_radius("MAGNITUDE", M_BRIGHT), R_MAX, delta=1e-9)
        self.assertAlmostEqual(star_dot_radius("MAGNITUDE", M_FAINT), R_MIN, delta=1e-9)

    def test_magnitude_monotonic_and_clamped(self):
        bright = star_dot_radius("MAGNITUDE", 0.0)
        faint = star_dot_radius("MAGNITUDE", 5.0)
        self.assertGreater(bright, faint)
        # зажим вне диапазона
        self.assertAlmostEqual(star_dot_radius("MAGNITUDE", -10.0), R_MAX, delta=1e-9)
        self.assertAlmostEqual(star_dot_radius("MAGNITUDE", 20.0), R_MIN, delta=1e-9)

    def test_uniform(self):
        for vmag in (-1.0, 2.0, 6.0):
            self.assertAlmostEqual(star_dot_radius("UNIFORM", vmag), R_UNIFORM, delta=1e-9)

    def test_uniform_plus(self):
        self.assertAlmostEqual(
            star_dot_radius("UNIFORM_PLUS", weight=0.0), R_UNIFORM, delta=1e-9
        )
        self.assertAlmostEqual(
            star_dot_radius("UNIFORM_PLUS", weight=1.0),
            R_UNIFORM + WEIGHT_BOOST,
            delta=1e-9,
        )
        # weight зажимается в [0, 1]
        self.assertAlmostEqual(
            star_dot_radius("UNIFORM_PLUS", weight=5.0),
            R_UNIFORM + WEIGHT_BOOST,
            delta=1e-9,
        )

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            star_dot_radius(" nonsense")


class TestSampleArcDots(unittest.TestCase):
    def test_quarter_arc(self):
        v1 = (1.0, 0.0, 0.0)
        v2 = (0.0, 1.0, 0.0)
        points = sample_arc_dots(v1, v2, 100.0, 10.0)
        # длина дуги = 100·π/2 ≈ 157.08 → n = round(15.7) = 16 → 17 точек
        self.assertEqual(len(points), 17)
        self.assertAlmostEqual(points[0][0], 100.0, delta=1e-9)
        self.assertAlmostEqual(points[0][1], 0.0, delta=1e-9)
        self.assertAlmostEqual(points[-1][0], 0.0, delta=1e-6)
        self.assertAlmostEqual(points[-1][1], 100.0, delta=1e-6)
        # середина дуги (t = 0.5) — под 45°
        mid = points[8]
        self.assertAlmostEqual(mid[0], mid[1], delta=1e-6)
        self.assertAlmostEqual(mid[2], 0.0, delta=1e-9)
        # все точки на сфере
        for p in points:
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in p)), 100.0, delta=1e-6)

    def test_spacing_scales_count(self):
        v1 = (1.0, 0.0, 0.0)
        v2 = (0.0, 1.0, 0.0)
        coarse = sample_arc_dots(v1, v2, 100.0, 40.0)
        fine = sample_arc_dots(v1, v2, 100.0, 10.0)
        self.assertLess(len(coarse), len(fine))

    def test_identical_vectors(self):
        v = (0.0, 0.0, 1.0)
        points = sample_arc_dots(v, v, 100.0, 10.0)
        self.assertEqual(len(points), 1)
        self.assertAlmostEqual(points[0][2], 100.0, delta=1e-9)

    def test_non_unit_input_normalized(self):
        points = sample_arc_dots((2.0, 0.0, 0.0), (0.0, 3.0, 0.0), 100.0, 10.0)
        self.assertAlmostEqual(points[0][0], 100.0, delta=1e-6)
        self.assertAlmostEqual(points[-1][1], 100.0, delta=1e-6)

    def test_invalid_spacing(self):
        with self.assertRaises(ValueError):
            sample_arc_dots((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 100.0, 0.0)

    def test_antipodal_rejected(self):
        with self.assertRaises(ValueError):
            sample_arc_dots((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), 100.0, 10.0)


class TestSubdivideArc(unittest.TestCase):
    """astro.layout.subdivide_arc: разбивка дуг по большим кругам."""

    def test_90deg_arc_step_2deg(self):
        v1 = (100.0, 0.0, 0.0)
        v2 = (0.0, 100.0, 0.0)
        points = subdivide_arc(v1, v2, 100.0, 2.0)
        # 90° / 2° = 45 сегментов → 46 точек
        self.assertEqual(len(points), 46)
        self.assertAlmostEqual(points[0][0], 100.0, delta=1e-6)
        self.assertAlmostEqual(points[0][1], 0.0, delta=1e-6)
        self.assertAlmostEqual(points[-1][1], 100.0, delta=1e-6)
        total = 0.0
        for p, q in zip(points, points[1:]):
            step = _angle_deg(p, q)
            self.assertLessEqual(step, 2.0 + 1e-6)
            total += step
        self.assertAlmostEqual(total, 90.0, delta=1e-6)
        for p in points:
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in p)), 100.0,
                                   delta=1e-6)

    def test_finer_step_more_points(self):
        v1 = (100.0, 0.0, 0.0)
        v2 = (0.0, 100.0, 0.0)
        coarse = subdivide_arc(v1, v2, 100.0, 4.0)
        fine = subdivide_arc(v1, v2, 100.0, 1.0)
        self.assertLess(len(coarse), len(fine))

    def test_step_larger_than_arc_gives_endpoints_only(self):
        # 10° дуга, шаг 30° → n = round(1/3) = 0 → max(1, 0) = 1 сегмент
        v1 = (100.0, 0.0, 0.0)
        dec10 = math.radians(10.0)
        v2 = (100.0 * math.cos(dec10), 100.0 * math.sin(dec10), 0.0)
        points = subdivide_arc(v1, v2, 100.0, 30.0)
        self.assertEqual(len(points), 2)
        self.assertAlmostEqual(points[0][0], 100.0, delta=1e-6)

    def test_identical_vectors(self):
        v = (0.0, 0.0, 100.0)
        points = subdivide_arc(v, v, 100.0, 2.0)
        self.assertEqual(len(points), 1)
        self.assertAlmostEqual(points[0][2], 100.0, delta=1e-9)

    def test_invalid_step(self):
        with self.assertRaises(ValueError):
            subdivide_arc((100.0, 0.0, 0.0), (0.0, 100.0, 0.0), 100.0, 0.0)

    def test_antipodal_rejected(self):
        with self.assertRaises(ValueError):
            subdivide_arc((100.0, 0.0, 0.0), (-100.0, 0.0, 0.0), 100.0, 2.0)


if __name__ == "__main__":
    unittest.main()