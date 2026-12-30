# SPDX-License-Identifier: GPL-3.0-or-later
"""Верификация astro/ephemeris.py — гелиоцентрического ядра Solar System.

Три источника сверки:
1. JPL Horizons (DE441): сквозная проверка гелио→гео RA/Dec против тех
   же эталонов, что tests/test_ephemeris.py (2026-02-15, допуск 0.25°).
2. skyfield.mpc.comet_orbit: эталонные позиции кометы (одноразово
   получены из skyfield-1.55, ECLIPJ2000 → J2000-эклиптика, допуск
   1e-6 а.е. — расхождение исходной сверки ~1e-9 а.е.).
3. Аналитические инварианты: r(Tp)=q, периодичность, vis-viva.
"""

import math
import unittest
from datetime import datetime, timezone

from astro import ephemeris as E
from astro import planets as P
from astro.orbits import ecliptic_to_equatorial_deg, equatorial_radec_deg
from astro.time_sideral import julian_date
from tests.test_ephemeris import (
    JD_REF,
    REFERENCE_PLANETS,
    TOLERANCE_PLANET_DEG,
    angular_distance_deg,
)


def _geocentric_radec_via_helio(jd: float, name: str) -> tuple[float, float]:
    """Геоцентрические RA/Dec планеты через гелиоцентрические векторы.

    Повторяет цепочку planet_geocentric_radec_deg, но позиции берёт из
    ephemeris.planet_heliocentric (эклиптика «на дату», а.е.).
    """
    d = P.day_number(jd)
    ex, ey, ez = E.planet_heliocentric(jd, "earth")
    px, py, pz = E.planet_heliocentric(jd, name)
    gx, gy, gz = px - ex, py - ey, pz - ez
    gx, gy = P._rotate_ecliptic_z(
        gx, gy, P.precession_correction_deg(d, 2000.0)
    )
    xe, ye, ze = ecliptic_to_equatorial_deg(
        gx, gy, gz, P.obliquity_deg(d)
    )
    return equatorial_radec_deg(xe, ye, ze)


class TestHelioGeocentricVsJpl(unittest.TestCase):
    def test_planets_match_jpl_reference(self):
        for name, (ra_ref, dec_ref) in REFERENCE_PLANETS.items():
            with self.subTest(planet=name):
                ra, dec = _geocentric_radec_via_helio(JD_REF, name)
                err = angular_distance_deg(ra, dec, ra_ref, dec_ref)
                self.assertLess(
                    err, TOLERANCE_PLANET_DEG,
                    f"{name}: ошибка {err:.4f}° > {TOLERANCE_PLANET_DEG}°",
                )

    def test_earth_heliocentric_distance(self):
        ex, ey, ez = E.planet_heliocentric(JD_REF, "earth")
        r = math.hypot(ex, ey, ez)
        self.assertGreater(r, 0.98)
        self.assertLess(r, 1.02)

    def test_unknown_body_raises(self):
        with self.assertRaises(KeyError):
            E.planet_heliocentric(JD_REF, "pluto")

    def test_planet_velocity_vis_viva(self):
        """v² ≈ k²(2/r − 1/a) для Земли (a = 1 а.е. у Шлитера)."""
        jd = JD_REF
        x, y, z = E.planet_heliocentric(jd, "earth")
        vx, vy, vz = E.planet_heliocentric_velocity(jd, "earth")
        r = math.hypot(x, y, z)
        v2 = vx * vx + vy * vy + vz * vz
        k2 = E.K_GAUSS ** 2
        expected = k2 * (2.0 / r - 1.0 / 1.0)
        self.assertLess(abs(v2 - expected) / expected, 1e-4)


# ==================== КОМЕТЫ ====================

#: (e, q, i°, Ω°, ω°, Tp_JD) — «Галлея-подобная» Periodic-орбита.
HALLEY_ELEMS = dict(e=0.96714, q=0.585978, i_deg=162.26,
                    node_deg=58.42, peri_deg=111.33, tp_jd=2446470.5)

#: Гиперболическая орбита (e > 1).
HYPERB_ELEMS = dict(e=1.2, q=1.0, i_deg=162.26, node_deg=58.42,
                    peri_deg=111.33, tp_jd=2459977.5)

#: Эталонные позиции из skyfield.mpc.comet_orbit (ECLIPJ2000 →
#: J2000-эклиптика), а.е.: (Tp-смещение, [x, y, z]).
SKYFIELD_REFERENCE = {
    "halley": [
        (-365.0, (0.153829098735, 4.848800505249, -0.770411660597)),
        (0.0, (0.331273549109, -0.453835880955, 0.166316100550)),
        (1500.0, (-10.099006071150, 6.551597639850, -3.849938761982)),
    ],
    "hyperb": [
        (-365.0, (2.173335973789, 5.020887307564, -0.248856506457)),
        (0.0, (0.565334447896, -0.774493037204, 0.283826526850)),
        (1500.0, (-16.407691132251, 2.477916772905, -4.886796394988)),
    ],
}


def _orbit(elems: dict) -> E.CometOrbit:
    return E.CometOrbit(**elems)


class TestCometInvariants(unittest.TestCase):
    def test_perihelion_distance_elliptic(self):
        o = _orbit(HALLEY_ELEMS)
        x, y, z = E.comet_heliocentric(o, o.tp_jd)
        self.assertAlmostEqual(math.hypot(x, y, z), o.q, places=10)

    def test_perihelion_distance_hyperbolic(self):
        o = _orbit(HYPERB_ELEMS)
        x, y, z = E.comet_heliocentric(o, o.tp_jd)
        self.assertAlmostEqual(math.hypot(x, y, z), o.q, places=10)

    def test_elliptic_periodicity(self):
        o = _orbit(HALLEY_ELEMS)
        p = E.comet_heliocentric(o, o.tp_jd)
        q = E.comet_heliocentric(o, o.tp_jd + o.period_days)
        self.assertLess(math.dist(p, q), 1e-9)

    def test_hyperbolic_no_period(self):
        o = _orbit(HYPERB_ELEMS)
        self.assertIsNone(o.period_days)
        r1 = math.hypot(*E.comet_heliocentric(o, o.tp_jd + 100.0))
        r2 = math.hypot(*E.comet_heliocentric(o, o.tp_jd + 3000.0))
        self.assertGreater(r2, r1)

    def test_vis_viva_elliptic(self):
        o = _orbit(HALLEY_ELEMS)
        jd = o.tp_jd + 400.0
        p = E.comet_heliocentric(o, jd)
        v = E.comet_heliocentric_velocity(o, jd)
        r = math.hypot(*p)
        v2 = sum(c * c for c in v)
        expected = E.K_GAUSS ** 2 * (2.0 / r - 1.0 / o.a)
        self.assertLess(abs(v2 - expected) / expected, 1e-5)

    def test_vis_viva_hyperbolic(self):
        o = _orbit(HYPERB_ELEMS)
        jd = o.tp_jd + 400.0
        p = E.comet_heliocentric(o, jd)
        v = E.comet_heliocentric_velocity(o, jd)
        r = math.hypot(*p)
        v2 = sum(c * c for c in v)
        expected = E.K_GAUSS ** 2 * (2.0 / r - 1.0 / o.a)  # a < 0
        self.assertLess(abs(v2 - expected) / expected, 1e-5)

    def test_parabolic_raises(self):
        o = E.CometOrbit(e=1.0, q=1.0, i_deg=0, node_deg=0, peri_deg=0,
                         tp_jd=2450000.0)
        with self.assertRaises(ValueError):
            E.comet_heliocentric(o, o.tp_jd + 10.0)


class TestCometAgainstSkyfield(unittest.TestCase):
    """Эталоны skyfield.mpc.comet_orbit (см. SKYFIELD_REFERENCE)."""

    def test_elliptic_positions(self):
        o = _orbit(HALLEY_ELEMS)
        for dt, (rx, ry, rz) in SKYFIELD_REFERENCE["halley"]:
            with self.subTest(dt=dt):
                pos = E.comet_heliocentric(o, o.tp_jd + dt)
                self.assertLess(math.dist(pos, (rx, ry, rz)), 1e-6)

    def test_hyperbolic_positions(self):
        o = _orbit(HYPERB_ELEMS)
        for dt, (rx, ry, rz) in SKYFIELD_REFERENCE["hyperb"]:
            with self.subTest(dt=dt):
                pos = E.comet_heliocentric(o, o.tp_jd + dt)
                self.assertLess(math.dist(pos, (rx, ry, rz)), 1e-6)


class TestMpcDates(unittest.TestCase):
    def test_jd_from_calendar_j2000(self):
        self.assertAlmostEqual(
            E.jd_from_calendar(2000, 1, 1.5), 2451545.0, places=9
        )

    def test_mpc_date_halley(self):
        # 1986 Feb 9.0 TT — тот же instant, что Tp у skyfield-эталона
        self.assertAlmostEqual(
            E.mpc_date_to_jd("Perihelion 1986 Feb 9.0 TT"), 2446470.5, places=9
        )

    def test_mpc_date_sept(self):
        self.assertAlmostEqual(
            E.mpc_date_to_jd("2024 Sept. 9.5"),
            E.jd_from_calendar(2024, 9, 9.5),
            places=9,
        )

    def test_bad_date_raises(self):
        with self.assertRaises(ValueError):
            E.mpc_date_to_jd("not a date")


if __name__ == "__main__":
    unittest.main()