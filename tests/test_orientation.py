# SPDX-License-Identifier: GPL-3.0-or-later
"""Ориентация объектов: базис «взгляд + верх» и базис Луны (чистая математика).

Рефактор grant 2026-12: свой базис вместо Damped Track-констрейгента.
"""

import math
import unittest

from astro.coords import altaz_to_unit_vector, hour_angle_deg, altaz_from_ha_deg
from astro.moon import (
    moon_geocentric_state,
    moon_north_pole_radec_deg,
    moon_orientation_basis,
)
from astro.orientation import (
    basis_is_orthonormal,
    look_basis,
    project_into_basis,
)

JD_REF = 2460000.5  # 2023-01-01 00:00 TT


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _angle_deg(a, b):
    na = math.sqrt(_dot(a, a))
    nb = math.sqrt(_dot(b, b))
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b) / (na * nb)))))


class TestLookBasis(unittest.TestCase):
    def test_axis_alignment(self):
        x, y, z = look_basis((1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
        self.assertAlmostEqual(x[0], 1.0, places=9)
        self.assertAlmostEqual(_dot(z, (0.0, 0.0, 1.0)), 1.0, places=9)
        self.assertAlmostEqual(_dot(y, (0.0, 1.0, 0.0)), 1.0, places=9)

    def test_up_not_perpendicular_is_projected(self):
        # up = (1,1,1) при взгляде вдоль +X: проекция (0,1,1)/√2
        x, y, z = look_basis((1.0, 0.0, 0.0), (1.0, 1.0, 1.0))
        expected = (0.0, 1.0 / math.sqrt(2.0), 1.0 / math.sqrt(2.0))
        self.assertLess(_angle_deg(z, expected), 1e-6)
        self.assertLess(_dot(z, x), 1e-9)

    def test_degenerate_up_parallel_to_direction(self):
        # Вырождение (up ∥ взгляд): базис всё равно ортонормирован,
        # ẑ ⊥ x̂ — без деления на ноль
        x, y, z = look_basis((0.0, 0.0, 1.0), (0.0, 0.0, 1.0))
        self.assertTrue(basis_is_orthonormal((x, y, z)))
        self.assertLess(abs(_dot(z, x)), 1e-9)

    def test_orthonormality_various(self):
        cases = [
            ((0.3, -0.7, 0.64), (0.0, 1.0, 0.2)),
            ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
            ((-0.2, 0.9, -0.38), (1.0, 0.0, 0.0)),
        ]
        for direction, up in cases:
            basis = look_basis(direction, up)
            self.assertTrue(basis_is_orthonormal(basis), f"{direction}, {up}")
            # +X совпадает с направлением
            self.assertLess(_angle_deg(basis[0], direction), 1e-6)

    def test_broken_basis_rejected(self):
        self.assertFalse(basis_is_orthonormal(((2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))))
        self.assertFalse(basis_is_orthonormal(((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, -1.0, 0.0))))


class TestProjectIntoBasis(unittest.TestCase):
    def test_identity_basis(self):
        basis = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        self.assertAlmostEqual(project_into_basis(basis, (0.3, -0.5, 0.8))[0], 0.3, places=9)
        self.assertAlmostEqual(project_into_basis(basis, (0.3, -0.5, 0.8))[2], 0.8, places=9)

    def test_norm_preserved(self):
        basis = look_basis((0.3, -0.7, 0.64), (0.0, 1.0, 0.2))
        v = (0.4, 0.3, -0.86)  # почти единичный
        p = project_into_basis(basis, v)
        self.assertAlmostEqual(math.sqrt(_dot(p, p)), math.sqrt(_dot(v, v)), places=9)


class TestMoonNorthPole(unittest.TestCase):
    def test_pole_near_ecliptic_pole(self):
        # Нормаль орбиты Луны отклонена от полюса эклиптики на наклонение
        # орбиты (5.145°) — модель без собственного наклонения оси
        ra, dec = moon_north_pole_radec_deg(JD_REF)
        ecliptic_pole = (270.0, 66.5608)  # J2000
        # Угловое расстояние в градусах (приближённо через dec-разность
        # и RA-разность с cos(dec)-множителем)
        dra = (ra - ecliptic_pole[0]) * math.cos(math.radians(dec))
        ddec = dec - ecliptic_pole[1]
        dist = math.hypot(dra, ddec)
        self.assertAlmostEqual(dist, 5.145, delta=0.3)

    def test_node_precession_half_period(self):
        # Узел прецессирует за 18.6 лет (6793 сут): за полпериода
        # полюс смещается примерно на удвоенное наклонение (~10°)
        ra1, dec1 = moon_north_pole_radec_deg(JD_REF)
        ra2, dec2 = moon_north_pole_radec_deg(JD_REF + 3396.5)
        shift = math.hypot(
            (ra1 - ra2) * math.cos(math.radians(dec1)), dec1 - dec2
        )
        self.assertGreater(shift, 3.0)

    def test_pole_stable_over_month(self):
        # За месяц (орбитальный период) полюс почти неподвижен
        ra1, dec1 = moon_north_pole_radec_deg(JD_REF)
        ra2, dec2 = moon_north_pole_radec_deg(JD_REF + 27.3)
        shift = math.hypot(
            (ra1 - ra2) * math.cos(math.radians(dec1)), dec1 - dec2
        )
        self.assertLess(shift, 1.0)


class TestMoonOrientationBasis(unittest.TestCase):
    def _check(self, jd, lst, lat):
        state = moon_geocentric_state(jd)
        basis = moon_orientation_basis(
            state["ra_deg"], state["dec_deg"], lst, lat, jd
        )
        x, y, z = basis
        self.assertTrue(basis_is_orthonormal(basis))
        # +X — из Луны в центр мира: антипараллелен направлению на Луну
        ha = hour_angle_deg(lst, state["ra_deg"])
        az, alt = altaz_from_ha_deg(ha, state["dec_deg"], lat)
        to_moon = altaz_to_unit_vector(az, alt)
        self.assertLess(_dot(x, to_moon), -0.999999)
        # +Z — на северный полюс Луны (почти ⊥ взгляду → проекция точна)
        ra_pole, dec_pole = moon_north_pole_radec_deg(jd)
        ha_p = hour_angle_deg(lst, ra_pole)
        az_p, alt_p = altaz_from_ha_deg(ha_p, dec_pole, lat)
        up_pole = altaz_to_unit_vector(az_p, alt_p)
        self.assertLess(_angle_deg(z, up_pole), 5.0)

    def test_various_points_and_times(self):
        self._check(JD_REF, 100.0, 55.0)
        self._check(JD_REF + 0.5, 250.0, -33.0)
        self._check(JD_REF + 14.0, 30.0, 0.0)
        self._check(JD_REF + 365.25, 180.0, 65.0)


if __name__ == "__main__":
    unittest.main()