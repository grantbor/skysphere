# SPDX-License-Identifier: GPL-3.0-or-later
"""Верификация Солнца: геоцентрическое состояние и угловой диаметр.

Эталон RA/Dec — тот же запрос JPL Horizons (DE441, геоцентр, ICRF,
astrometric), что и в test_ephemeris.py: 2026-02-15 00:00 UT.
"""

import math
import unittest
from datetime import datetime, timezone

from astro import layers, planets
from astro.time_sideral import julian_date

JD_REF = julian_date(datetime(2026, 2, 15, 0, 0, 0, tzinfo=timezone.utc))

#: (RA°, Dec°) из JPL Horizons на 2026-02-15 00:00 UT
REFERENCE_SUN = (328.1918, -12.8704)
TOLERANCE_SUN_DEG = 0.10


def angular_distance_deg(ra1, dec1, ra2, dec2):
    """Угловое расстояние между двумя точками неба (градусы)."""
    r1, d1 = math.radians(ra1), math.radians(dec1)
    r2, d2 = math.radians(ra2), math.radians(dec2)
    dot = (
        math.sin(d1) * math.sin(d2)
        + math.cos(d1) * math.cos(d2) * math.cos(r1 - r2)
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


class TestSunState(unittest.TestCase):
    def test_matches_jpl_reference(self):
        ra, dec = planets.sun_geocentric_radec_deg(JD_REF, epoch=2000.0)
        dist = angular_distance_deg(ra, dec, *REFERENCE_SUN)
        self.assertLess(
            dist, TOLERANCE_SUN_DEG,
            f"Солнце: отклонение {dist:.3f}° "
            f"(RA={ra:.4f}, Dec={dec:.4f})",
        )

    def test_state_consistent_with_radec_api(self):
        state = planets.sun_geocentric_state(JD_REF)
        ra, dec = planets.sun_geocentric_radec_deg(JD_REF)
        self.assertAlmostEqual(state["ra_deg"], ra)
        self.assertAlmostEqual(state["dec_deg"], dec)

    def test_distance_within_earth_orbit(self):
        # перигелий 0.983 а.е., афелий 1.017 а.е.
        for n in range(0, 366, 30):
            state = planets.sun_geocentric_state(JD_REF + n)
            self.assertGreaterEqual(
                state["distance_au"], 0.983, f"день +{n}"
            )
            self.assertLessEqual(state["distance_au"], 1.017, f"день +{n}")


class TestSunAngularDiameter(unittest.TestCase):
    def test_one_au(self):
        ang = layers.sun_angular_diameter_deg(1.0)
        self.assertAlmostEqual(ang, 0.533, delta=0.002)

    def test_perihelion_aphelion_range(self):
        near = layers.sun_angular_diameter_deg(0.983)
        far = layers.sun_angular_diameter_deg(1.017)
        self.assertGreater(near, far)
        self.assertLessEqual(near, 0.545)
        self.assertGreaterEqual(far, 0.520)

    def test_reflects_current_distance(self):
        state = planets.sun_geocentric_state(JD_REF)
        ang = layers.sun_angular_diameter_deg(state["distance_au"])
        self.assertGreaterEqual(ang, 0.52)
        self.assertLessEqual(ang, 0.55)

    def test_nonpositive_distance_raises(self):
        for bad in (0.0, -1.0):
            with self.assertRaises(ValueError):
                layers.sun_angular_diameter_deg(bad)


if __name__ == "__main__":
    unittest.main()