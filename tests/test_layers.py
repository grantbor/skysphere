# SPDX-License-Identifier: GPL-3.0-or-later
"""Проверка слоёв неба: эклиптика и горизонт (astro/layers.py, без bpy)."""

import math
import unittest

from astro.layers import (
    ECLIPTIC_OBLIQUITY_DEG,
    ecliptic_to_equatorial,
    sample_ecliptic,
    sample_horizon,
)


class TestEclipticToEquatorial(unittest.TestCase):
    def test_cardinal_points(self):
        # λ = 0 — точка весеннего равноденствия
        ra, dec = ecliptic_to_equatorial(0.0)
        self.assertAlmostEqual(ra, 0.0, places=9)
        self.assertAlmostEqual(dec, 0.0, places=9)
        # λ = 90 — летнее солнцестояние: RA 90°, Dec = +ε
        ra, dec = ecliptic_to_equatorial(90.0)
        self.assertAlmostEqual(ra, 90.0, places=9)
        self.assertAlmostEqual(dec, ECLIPTIC_OBLIQUITY_DEG, places=9)
        # λ = 180 — осеннее равноденствие
        ra, dec = ecliptic_to_equatorial(180.0)
        self.assertAlmostEqual(ra, 180.0, places=9)
        self.assertAlmostEqual(dec, 0.0, places=9)
        # λ = 270 — зимнее солнцестояние
        ra, dec = ecliptic_to_equatorial(270.0)
        self.assertAlmostEqual(ra, 270.0, places=9)
        self.assertAlmostEqual(dec, -ECLIPTIC_OBLIQUITY_DEG, places=9)

    def test_wrapping(self):
        for lam in (360.0, 450.0, -90.0):
            ra, dec = ecliptic_to_equatorial(lam)
            ra0, dec0 = ecliptic_to_equatorial(lam % 360.0)
            self.assertAlmostEqual(ra, ra0, places=9)
            self.assertAlmostEqual(dec, dec0, places=9)

    def test_on_ecliptic_circle(self):
        # все точки эклиптики равноудалены от полюса эклиптики:
        # эклиптическая широта β = 0 ⇔ sin δ cos α ... проверим через
        # уравнение большого круга: tan δ = tan ε · sin RA
        for lam in range(0, 360, 7):
            ra, dec = ecliptic_to_equatorial(float(lam))
            lhs = math.tan(math.radians(dec))
            rhs = math.tan(math.radians(ECLIPTIC_OBLIQUITY_DEG)) * math.sin(
                math.radians(ra))
            self.assertAlmostEqual(lhs, rhs, places=6,
                                   msg=f"λ = {lam}")


class TestSampleEcliptic(unittest.TestCase):
    def test_points_on_sphere_and_count(self):
        points = sample_ecliptic(180.0, 55.0, 100.0, 2.0)
        self.assertEqual(len(points), 180)
        for p in points:
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in p)), 100.0,
                                   delta=1e-6)

    def test_no_consecutive_duplicates(self):
        points = sample_ecliptic(42.0, 30.0, 50.0, 3.0)
        self.assertEqual(len(points), 120)
        for p, q in zip(points, points[1:]):
            self.assertGreater(math.dist(p, q), 1e-6)

    def test_invalid_step(self):
        with self.assertRaises(ValueError):
            sample_ecliptic(0.0, 0.0, 100.0, 0.0)


class TestSampleHorizon(unittest.TestCase):
    def test_circle_in_xy_plane(self):
        points = sample_horizon(100.0, 2.0)
        self.assertEqual(len(points), 180)
        for p in points:
            self.assertAlmostEqual(p[2], 0.0, delta=1e-9)
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in p)), 100.0,
                                   delta=1e-6)

    def test_east_is_x(self):
        # азимут 0 (первая точка) — север: +Y; восток (az 90) — +X
        points = sample_horizon(100.0, 90.0)  # n = 4: az 0/90/180/270
        self.assertAlmostEqual(points[0][1], 100.0, delta=1e-6)  # север +Y
        self.assertAlmostEqual(points[1][0], 100.0, delta=1e-6)  # восток +X
        self.assertAlmostEqual(points[2][1], -100.0, delta=1e-6)  # юг −Y
        self.assertAlmostEqual(points[3][0], -100.0, delta=1e-6)  # запад −X

    def test_invalid_step(self):
        with self.assertRaises(ValueError):
            sample_horizon(100.0, -1.0)


if __name__ == "__main__":
    unittest.main()