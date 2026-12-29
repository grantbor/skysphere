# SPDX-License-Identifier: GPL-3.0-or-later
"""Верификация эфемерид против JPL Horizons (DE441).

Эталонные значения получены запросом к
https://ssd.jpl.nasa.gov/api/horizons.api (наблюдатель: геоцентр,
система координат ICRF = J2000, astrometric, QUANTITIES=1),
дата 2026-02-15 00:00 UT.

Координаты Шлитера — «на дату»; для сверки с фиксированным J2000
все вызовы передают epoch=2000.0 (прецессионная поправка, раздел 8
методики). В боевом коде аддона epoch не передаётся: для перевода
в Az/Alt нужны координаты на дату.

Допуски учитывают: погрешность методики Шлитера (~1-2'), разницу
UT/TT (~69 s; для Луны это до ~0.35° по орбите) и поправку на световое
время в эталоне. Значения подобраны так, чтобы поймать ошибку в
коэффициентах, но не «пилить» точность методики.
"""

import math
import unittest
from datetime import datetime, timezone

from astro import moon, planets
from astro.time_sideral import julian_date

JD_REF = julian_date(datetime(2026, 2, 15, 0, 0, 0, tzinfo=timezone.utc))

#: (RA°, Dec°) из JPL Horizons на 2026-02-15 00:00 UT
REFERENCE_PLANETS = {
    "mercury": (344.2222, -6.6705),
    "venus": (337.7260, -10.9077),
    "mars": (320.1444, -16.6593),
    "jupiter": (107.0293, 22.8423),
    "saturn": (0.6227, -2.0708),
    "uranus": (54.9040, 19.3391),
    "neptune": (0.7050, -1.1224),
}
REFERENCE_SUN = (328.1918, -12.8704)
REFERENCE_MOON = (299.1039, -24.3581)

TOLERANCE_PLANET_DEG = 0.25
TOLERANCE_SUN_DEG = 0.10
TOLERANCE_MOON_DEG = 0.35


def angular_distance_deg(ra1, dec1, ra2, dec2):
    """Угловое расстояние между двумя точками неба (градусы)."""
    r1, d1 = math.radians(ra1), math.radians(dec1)
    r2, d2 = math.radians(ra2), math.radians(dec2)
    dot = (
        math.sin(d1) * math.sin(d2)
        + math.cos(d1) * math.cos(d2) * math.cos(r1 - r2)
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


class TestPlanetsAgainstJpl(unittest.TestCase):
    def test_planet_positions(self):
        for name, (ra_ref, dec_ref) in REFERENCE_PLANETS.items():
            with self.subTest(planet=name):
                ra, dec = planets.planet_geocentric_radec_deg(
                    JD_REF, name, epoch=2000.0
                )
                dist = angular_distance_deg(ra, dec, ra_ref, dec_ref)
                self.assertLess(
                    dist, TOLERANCE_PLANET_DEG,
                    f"{name}: отклонение {dist:.3f}° от JPL "
                    f"(получено RA={ra:.4f}, Dec={dec:.4f})",
                )

    def test_sun_position(self):
        ra, dec = planets.sun_geocentric_radec_deg(JD_REF, epoch=2000.0)
        dist = angular_distance_deg(ra, dec, *REFERENCE_SUN)
        self.assertLess(dist, TOLERANCE_SUN_DEG, f"Солнце: {dist:.3f}°")

    def test_all_planets_covered(self):
        result = planets.planet_positions_radec_deg(JD_REF)
        self.assertEqual(set(result), set(planets.PLANETS))


class TestMoonAgainstJpl(unittest.TestCase):
    def test_moon_position(self):
        state = moon.moon_geocentric_state(JD_REF, epoch=2000.0)
        dist = angular_distance_deg(
            state["ra_deg"], state["dec_deg"], *REFERENCE_MOON
        )
        self.assertLess(
            dist, TOLERANCE_MOON_DEG,
            f"Луна: отклонение {dist:.3f}° "
            f"(RA={state['ra_deg']:.4f}, Dec={state['dec_deg']:.4f})",
        )

    def test_illumination_bounds(self):
        k = moon.illuminated_fraction(JD_REF)
        self.assertGreaterEqual(k, 0.0)
        self.assertLessEqual(k, 1.0)

    def test_new_and_full_moon_in_cycle(self):
        # За 61 сутки должны встречиться и новолуние, и полнолуние;
        # интервал между ними — примерно полсидерического месяца.
        ks = [moon.illuminated_fraction(JD_REF + n) for n in range(61)]
        i_new = min(range(61), key=lambda n: ks[n])
        self.assertLess(ks[i_new], 0.03, "новолуние не найдено")
        full_after = [n for n in range(i_new, 61) if ks[n] > 0.97]
        self.assertTrue(full_after, "полнолуние после новолуния не найдено")
        delta = full_after[0] - i_new
        self.assertTrue(
            12 <= delta <= 17,
            f"интервал новолуние->полнолуние {delta} сут вне 12..17",
        )

    def test_phase_angle_range_and_sprite(self):
        phase = moon.moon_phase_angle_deg(JD_REF)
        self.assertGreaterEqual(phase, 0.0)
        self.assertLess(phase, 360.0)
        idx = moon.phase_sprite_index(phase)
        self.assertIn(idx, range(28))


class TestDayNumber(unittest.TestCase):
    """Контрольный пример из туториала Шлитера (раздел 4)."""

    def test_tutorial_example(self):
        # 1990-04-19 0h UT: JD 2448000.5, d = JD - 2451543.5 = -3543
        jd = julian_date(datetime(1990, 4, 19, 0, 0, 0, tzinfo=timezone.utc))
        self.assertAlmostEqual(planets.day_number(jd), -3543.0, places=6)


if __name__ == "__main__":
    unittest.main()