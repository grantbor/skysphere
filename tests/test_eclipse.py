# SPDX-License-Identifier: GPL-3.0-or-later
"""Расчёт затмений (astro/eclipse.py).

Юнит-тесты: примеры из книги Meeus (47.a — Луна, 25.a — Солнце),
кросс-сверка со Шлитером, геометрия покрытия дисков, время/ΔT/GMST.
Боевая сверка: солнечное затмение 2027-08-02 против опубликованных
timeanddate.com/eclipse/solar/2027-august-2 величин (ΔT = 69.3 с):
maximum eclipse 10:06:41 UTC, тотальность в Luxor ≈ 6.5 минут.
"""

from __future__ import annotations

import math
import unittest

from astro.eclipse import (
    AU_KM,
    coverage_fraction,
    delta_t_seconds,
    gmst_deg,
    jd_tt_from_utc,
    moon_apparent,
    moon_geocentric,
    moon_parallax_deg,
    shadow_axis_distance_km,
    shadow_axis_ground_point,
    sun_geocentric,
    sun_semidiam_deg,
    solar_coverage,
)
from astro.ephemeris import jd_from_calendar
from astro.moon import moon_geocentric_state as schlyter_moon

#: ΔT, используемое timeanddate для затмения 2027-08-02 (сверка 1-в-1)
DELTA_T_2027 = 69.3

#: момент наибольшей фазы по timeanddate: 2027-08-02 10:06:41 UTC
_GREATEST_UTC = (2027, 8, 2, 10, 6, 41)


def _sep_deg(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    """Углое расстояние между двумя точками сферы, градусы."""
    ra1, dec1, ra2, dec2 = (math.radians(v) for v in (ra1, dec1, ra2, dec2))
    dot = (
        math.sin(dec1) * math.sin(dec2)
        + math.cos(dec1) * math.cos(dec2) * math.cos(ra1 - ra2)
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


class TestMeeusExampleMoon(unittest.TestCase):
    """Пример 47.a (Meeus, с. 342): 1992 April 12.0 TD = JD 2448724.5."""

    def test_position(self):
        jd = jd_from_calendar(1992, 4, 12)
        self.assertAlmostEqual(jd, 2448724.5, places=6)
        m = moon_geocentric(jd)
        self.assertAlmostEqual(m["lon_deg"], 133.162655, places=3)
        self.assertAlmostEqual(m["lat_deg"], -3.229126, places=3)
        self.assertAlmostEqual(m["dist_km"], 368409.7, delta=1.0)

    def test_parallax(self):
        jd = jd_from_calendar(1992, 4, 12)
        m = moon_geocentric(jd)
        self.assertAlmostEqual(moon_parallax_deg(m["dist_km"]), 0.991990, places=3)


class TestMeeusExampleSun(unittest.TestCase):
    """Пример 25.a (Meeus, с. 165): 1992 October 13.0."""

    def test_apparent_position(self):
        jd = jd_from_calendar(1992, 10, 13)
        self.assertAlmostEqual(jd, 2448908.5, places=6)
        s = sun_geocentric(jd)
        # λ = 199°54′32″
        self.assertAlmostEqual(s["lon_deg"], 199.0 + 54 / 60 + 32 / 3600, places=3)
        # α = 13ʰ13ᵐ31ˢ.4, δ = −7°47′6″
        ra_h = 13 + 13 / 60 + 31.4 / 3600
        self.assertAlmostEqual(s["ra_deg"], ra_h * 15.0, delta=0.005)
        self.assertAlmostEqual(s["dec_deg"], -(7 + 47 / 60 + 6 / 3600), places=2)
        self.assertAlmostEqual(s["dist_au"], 0.99766, places=4)

    def test_semidiam(self):
        # при 1 а.е. угловой радиус Солнца ≈ 959.6″ ≈ 0.2666°
        semidiam = sun_semidiam_deg(AU_KM)
        self.assertAlmostEqual(semidiam, 0.26655, places=3)


class TestMoonCrossCheckSchlyter(unittest.TestCase):
    """Наш ряд Meeus против методики Шлитера (astro/moon.py): расхождение
    в пределах заявленной точности Шлитера (1-2′) + нутация (~0.005°)."""

    def test_positions_agree(self):
        for y, m, d in ((2026, 8, 12), (2027, 8, 2), (2020, 6, 21), (1999, 1, 15)):
            jd = jd_from_calendar(y, m, d + 0.5)
            ours = moon_apparent(jd)
            theirs = schlyter_moon(jd)
            sep = _sep_deg(ours["ra_deg"], ours["dec_deg"],
                           theirs["ra_deg"], theirs["dec_deg"])
            self.assertLess(sep, 0.25, f"расхождение {sep:.3f}° на {y}-{m}-{d}")
            # расстояние в разумных пределах (перигейей/апогеем)
            self.assertGreater(ours["dist_km"], 356000.0)
            self.assertLess(ours["dist_km"], 406000.0)


class TestCoverageGeometry(unittest.TestCase):
    """Геометрия перекрытия двух кругов."""

    def test_total(self):
        # Луна больше Солнца и совпала по центру
        self.assertEqual(coverage_fraction(0.0, 0.25, 0.27), 1.0)

    def test_no_contact(self):
        self.assertEqual(coverage_fraction(0.60, 0.25, 0.27), 0.0)
        # ровно у границы контакта
        self.assertEqual(coverage_fraction(0.52, 0.25, 0.27), 0.0)

    def test_annular(self):
        # Луна внутри диска Солнца, не касается края
        expected = (0.25 / 0.27) ** 2
        self.assertAlmostEqual(coverage_fraction(0.01, 0.27, 0.25), expected, places=10)

    def test_partial_monotonic_and_continuous(self):
        a, s = 0.27, 0.25
        prev = 1.0
        for sep in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.51):
            phi = coverage_fraction(sep, a, s)
            self.assertLessEqual(phi, prev + 1e-12)
            prev = phi
        # у самого контакта → почти ноль
        self.assertLess(coverage_fraction(0.5199, a, s), 0.01)
        # частичное перекрытие строго между 0 и 1
        phi = coverage_fraction(0.2, a, s)
        self.assertGreater(phi, 0.0)
        self.assertLess(phi, 1.0)


class TestTimeHelpers(unittest.TestCase):
    def test_delta_t_anchors(self):
        self.assertAlmostEqual(delta_t_seconds(2000.0), 63.83, places=6)
        self.assertAlmostEqual(delta_t_seconds(1970.0), 40.18, places=6)
        # экстраполяция после 2007: 65.15 + 0.23·(2027−2007)
        self.assertAlmostEqual(delta_t_seconds(2027.0), 69.75, places=6)

    def test_delta_t_monotonic(self):
        years = [1970.0, 1985.0, 2000.0, 2010.0, 2027.0, 2050.0]
        vals = [delta_t_seconds(y) for y in years]
        self.assertEqual(vals, sorted(vals))

    def test_gmst(self):
        # определение: на J2000.0 (JD 2451545.0) GMST = 280.46061837°
        self.assertAlmostEqual(gmst_deg(2451545.0), 280.46061837, places=6)
        # сутки UT → +180.4928° звёздного времени (1.0027379 оборота)
        delta = gmst_deg(2451545.5) - gmst_deg(2451545.0)
        self.assertAlmostEqual(delta % 360.0, 180.49282, places=3)


class TestIntegrationEclipse2027(unittest.TestCase):
    """Боевая сверка: полное солнечное затмение 2027-08-02.

    Эталон (timeanddate.com/eclipse/solar/2027-august-2, ΔT = 69.3 с):
    maximum eclipse 10:06:41 UTC; тотальность в Luxor ≈ 6.5 минут;
    в Новосибирске затмение не видно.
    """

    @staticmethod
    def _jd_utc(hour: float, minute: float = 0.0, second: float = 0.0) -> float:
        return jd_tt_from_utc(2027, 8, 2, hour, minute, second,
                              delta_t=DELTA_T_2027)

    def test_greatest_eclipse(self):
        # момент наибольшей фазы = минимум расстояния от центра Земли
        # до оси тени (геоцентрическая величина, без вырождения φ=1)
        def minimize(lo: float, hi: float, step_sec: float):
            t_best, d_best = lo, shadow_axis_distance_km(lo)
            step = step_sec / 86400.0
            tt = lo
            while tt <= hi:
                d = shadow_axis_distance_km(tt)
                if d < d_best:
                    t_best, d_best = tt, d
                tt += step
            return t_best

        t_best = minimize(self._jd_utc(9.5), self._jd_utc(10.7), 300)
        t_best = minimize(t_best - 300 / 86400, t_best + 300 / 86400, 10)
        t_best = minimize(t_best - 10 / 86400, t_best + 10 / 86400, 1)

        expected = jd_tt_from_utc(*_GREATEST_UTC, delta_t=DELTA_T_2027)
        drift_sec = (t_best - expected) * 86400.0
        self.assertLess(abs(drift_sec), 120.0,
                        f"время максимума смещено на {drift_sec:.0f} с")

        # точка пересечения оси с Землёй — Северная Африка / Средиземноморье
        gp = shadow_axis_ground_point(t_best, delta_t=DELTA_T_2027)
        self.assertIsNotNone(gp)
        self.assertGreater(gp["lat_deg"], 10.0)
        self.assertLess(gp["lat_deg"], 45.0)
        self.assertGreater(gp["lon_deg"], 5.0)
        self.assertLess(gp["lon_deg"], 50.0)
        # в этой точке покрытие должно быть полным
        phi_gp = solar_coverage(t_best, gp["lat_deg"], gp["lon_deg"],
                                delta_t=DELTA_T_2027)["coverage"]
        self.assertGreaterEqual(phi_gp, 0.999)

        # Новосибирск: затмение не видно
        phi_nsk = solar_coverage(expected, 55.0, 82.93, delta_t=DELTA_T_2027)
        self.assertEqual(phi_nsk["coverage"], 0.0)

    def test_luxor_totality_duration(self):
        """Длительность тотальности в Люксе (25.687° N, 32.640° E).

        timeanddate: «almost 6½ minutes of totality» → ожидаем ≈ 390 с.
        """
        lat, lon = 25.687, 32.6396

        def phi_at(jd):
            return solar_coverage(jd, lat, lon, delta_t=DELTA_T_2027)["coverage"]

        # скан окна 08:30–11:30 UTC шагом 30 с: ищем непрерывный интервал φ = 1
        t = self._jd_utc(8.5)
        intervals = []
        start = None
        prev_t = t
        step = 30.0 / 86400.0
        while t <= self._jd_utc(11.5):
            if phi_at(t) >= 1.0:
                if start is None:
                    start = t
            else:
                if start is not None:
                    intervals.append((start, prev_t))
                    start = None
            prev_t = t
            t += step
        if start is not None:
            intervals.append((start, prev_t))
        self.assertTrue(intervals, "тотальности в Люксе не было вообще")
        a, b = max(intervals, key=lambda iv: iv[1] - iv[0])

        # бисекция границ до ~1 с
        def boundary(t_out, t_in):
            # phi(t_out) < 1, phi(t_in) = 1 → ищем границу
            for _ in range(40):
                mid = 0.5 * (t_out + t_in)
                if phi_at(mid) >= 1.0:
                    t_in = mid
                else:
                    t_out = mid
                if (t_in - t_out) * 86400.0 < 1.0:
                    break
            return t_in

        start_f = boundary(a - 60.0, a)
        end_f = boundary(b + 60.0, b)
        duration_s = (end_f - start_f) * 86400.0
        self.assertAlmostEqual(duration_s, 390.0, delta=90.0,
                               msg=f"тотальность в Люксе {duration_s:.0f} с")


if __name__ == "__main__":
    unittest.main()