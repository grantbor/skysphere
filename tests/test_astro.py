# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты астро-ядра. Запуск из корня репозитория:

    python3 -m unittest discover -s tests -v

Тесты не требуют Blender и сторонних зависимостей.
"""

import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from astro import time_sideral as ts
from astro import coords as co


class TestJulianDate(unittest.TestCase):
    def test_j2000_noon(self):
        dt = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.assertAlmostEqual(ts.julian_date(dt), 2451545.0, places=6)

    def test_j2000_midnight(self):
        dt = datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.assertAlmostEqual(ts.julian_date(dt), 2451544.5, places=6)

    def test_naive_treated_as_utc(self):
        naive = datetime(2000, 1, 1, 12, 0, 0)
        aware = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.assertAlmostEqual(ts.julian_date(naive), ts.julian_date(aware), places=9)

    def test_fractional_day(self):
        dt = datetime(2000, 1, 1, 18, 0, 0, tzinfo=timezone.utc)  # +6h = 0.25 суток
        self.assertAlmostEqual(ts.julian_date(dt), 2451545.25, places=6)


class TestSiderealTime(unittest.TestCase):
    def test_gmst_at_j2000(self):
        # Эталон МАК 1982: GMST(JD 2451545.0) = 280.46061837°
        self.assertAlmostEqual(ts.gmst_degrees(2451545.0), 280.46061837, places=4)

    def test_gmst_daily_rate(self):
        # Прирост GMST за сутки ≈ 0.985647° (звёздные, а не солнечные сутки)
        delta = (ts.gmst_degrees(2451546.0) - ts.gmst_degrees(2451545.0)) % 360.0
        self.assertAlmostEqual(delta, 0.98564736, places=3)

    def test_lst_equals_gmst_at_greenwich(self):
        jd = 2451545.25
        self.assertAlmostEqual(ts.lst_degrees(jd, 0.0), ts.gmst_degrees(jd), places=9)

    def test_lst_east_longitude_adds(self):
        jd = 2451545.25
        lon = 37.6173  # Москва, восточная долгота
        expected = (ts.gmst_degrees(jd) + lon) % 360.0
        self.assertAlmostEqual(ts.lst_degrees(jd, lon), expected, places=9)

    def test_lst_west_longitude(self):
        jd = 2451545.25
        lon = -74.0060  # Нью-Йорк
        self.assertAlmostEqual(
            ts.lst_degrees(jd, lon),
            (ts.gmst_degrees(jd) - 74.0060) % 360.0,
            places=9,
        )


class TestCoordinates(unittest.TestCase):
    def test_meridian_south(self):
        # Звезда на южном меридиане: H=0, dec=30, lat=55.75 -> alt=64.25, az=180
        az, alt = co.altaz_from_ha_deg(0.0, 30.0, 55.75)
        self.assertAlmostEqual(alt, 64.25, places=6)
        self.assertAlmostEqual(az, 180.0, places=6)

    def test_polaris_near_north(self):
        # Полярная (dec≈89.26) на меридиане при широте Москвы: alt≈lat, az≈0
        az, alt = co.altaz_from_ha_deg(0.0, 89.264, 55.75)
        self.assertAlmostEqual(alt, 90.0 - abs(55.75 - 89.264), places=6)
        self.assertTrue(az < 1.0 or az > 359.0, f"az={az} должен быть у севера")

    def test_star_setting_west(self):
        # H=90°, dec=0, lat=0 -> точка заката на западе: alt=0, az=270
        az, alt = co.altaz_from_ha_deg(90.0, 0.0, 0.0)
        self.assertAlmostEqual(alt, 0.0, places=6)
        self.assertAlmostEqual(az, 270.0, places=6)

    def test_star_rising_east(self):
        # H=-90° (=270°) -> точка восхода на востоке
        az, alt = co.altaz_from_ha_deg(270.0, 0.0, 0.0)
        self.assertAlmostEqual(alt, 0.0, places=6)
        self.assertAlmostEqual(az, 90.0, places=6)

    def test_zenith_star(self):
        # Звезда в зените: dec = lat, H=0 -> alt=90
        az, alt = co.altaz_from_ha_deg(0.0, 55.75, 55.75)
        self.assertAlmostEqual(alt, 90.0, places=6)

    def test_parallactic_angle_on_meridian(self):
        # На меридиане параллактический угол 0 или 180
        q = co.parallactic_angle_deg(0.0, 30.0, 55.75)
        self.assertTrue(abs(q) < 1e-6 or abs(q - 180.0) < 1e-6, f"q={q}")

    def test_vector_roundtrip(self):
        for az, alt in [(0.0, 45.0), (90.0, 0.0), (180.0, -30.0), (270.0, 80.0), (359.9, 12.3)]:
            v = co.altaz_to_unit_vector(az, alt)
            az2, alt2 = co.unit_vector_to_altaz(v)
            self.assertAlmostEqual(az2 % 360.0, az % 360.0, places=6)
            self.assertAlmostEqual(alt2, alt, places=6)

    def test_hour_angle_wraps(self):
        self.assertAlmostEqual(co.hour_angle_deg(10.0, 350.0), 20.0, places=9)
        self.assertAlmostEqual(co.hour_angle_deg(350.0, 10.0), 340.0, places=9)


class TestMoonPhaseIndex(unittest.TestCase):
    def test_landmarks(self):
        from astro import moon
        self.assertEqual(moon.phase_sprite_index(0.0), 0)    # новолуние
        self.assertEqual(moon.phase_sprite_index(180.0), 14)  # полнолуние

    def test_bounds(self):
        from astro import moon
        self.assertEqual(moon.phase_sprite_index(-45.0), moon.phase_sprite_index(315.0))
        self.assertEqual(moon.phase_sprite_index(360.0), 0)
        self.assertEqual(moon.phase_sprite_index(359.9), 0)  # wrap: 28 -> 0
        self.assertIn(moon.phase_sprite_index(90.0), range(0, 28))

    def test_monotonic_within_cycle(self):
        from astro import moon
        # Индексы монотонны на всём цикле (с wrap на 0)
        idx = [moon.phase_sprite_index(p) for p in range(0, 360, 5)]
        self.assertEqual(len(set(idx)), 28)  # все 28 индексов встречаются
        self.assertEqual(max(idx), 27)
        self.assertEqual(min(idx), 0)


class TestParseUTC(unittest.TestCase):
    def test_full_iso(self):
        dt = ts.parse_utc("2000-01-01 00:00:00")
        self.assertEqual(dt, datetime(2000, 1, 1, tzinfo=timezone.utc))

    def test_shorter_formats(self):
        self.assertEqual(
            ts.parse_utc("2026-12-29 12:30"),
            datetime(2026, 12, 29, 12, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(
            ts.parse_utc("2026-12-29"),
            datetime(2026, 12, 29, tzinfo=timezone.utc),
        )

    def test_invalid(self):
        with self.assertRaises(ValueError):
            ts.parse_utc("not a date")
        with self.assertRaises(ValueError):
            ts.parse_utc("")


if __name__ == "__main__":
    unittest.main()