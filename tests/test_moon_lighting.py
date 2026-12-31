# SPDX-License-Identifier: GPL-3.0-or-later
"""Освещение Луны: SunDir в локальной системе Луны (фикс бага соединения).

Баг grant (2026-12-31): направление на Солнце считалось хордой
sun_pos − moon_pos между точками на сфере; в соединении (RA/Dec Луны
и Солнца совпадают) вектор → 0, нормализация усиливала шум float'ов →
flip освещения при «встрече» Луны и Солнца на орбите. Исправление:
прямой геоцентрический вектор на Солнце (astro/moon.py).
"""

import math
import unittest

from astro.moon import (
    moon_geocentric_state,
    moon_orientation_basis,
    sun_direction_object_frame,
)
from astro.planets import sun_geocentric_radec_deg
from astro.time_sideral import julian_date, parse_utc


def _elongation_deg(jd: float) -> float:
    """Угловое расстояние Луна–Солнце (градусы)."""
    moon = moon_geocentric_state(jd)
    sun_ra, sun_dec = sun_geocentric_radec_deg(jd)

    def vec(ra, dec):
        ra_r, dec_r = math.radians(ra), math.radians(dec)
        return (
            math.cos(dec_r) * math.cos(ra_r),
            math.cos(dec_r) * math.sin(ra_r),
            math.sin(dec_r),
        )

    vm, vs = vec(moon["ra_deg"], moon["dec_deg"]), vec(sun_ra, sun_dec)
    dot = sum(a * b for a, b in zip(vm, vs))
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def _find_phase_jd(target_elongation: float, start_jd: float) -> float:
    """Найти jd в месячном окне, где элонгация closest к заданной."""
    best_jd, best_err = start_jd, 1e9
    for n in range(-300, 301):  # ±30 суток с шагом 0.2 сут
        jd = start_jd + n * 0.2
        err = abs(_elongation_deg(jd) - target_elongation)
        if err < best_err:
            best_jd, best_err = jd, err
    # уточнение
    for _ in range(40):
        step = 0.2 / (2 ** _)
        for cand in (best_jd - step, best_jd + step):
            err = abs(_elongation_deg(cand) - target_elongation)
            if err < best_err:
                best_jd, best_err = cand, err
    return best_jd


JD_START = julian_date(parse_utc("2026-02-15 00:00:00"))
LAT = 55.0
LST = 123.0


class TestSunDirectionObjectFrame(unittest.TestCase):
    def _sundir_at(self, jd):
        state = moon_geocentric_state(jd)
        basis = moon_orientation_basis(
            state["ra_deg"], state["dec_deg"], LST, LAT, jd
        )
        return sun_direction_object_frame(jd, LST, LAT, basis)

    def test_full_moon_sun_behind_observer(self):
        # Полная Луна: Солнце за спиной наблюдателя → SunDir ≈ +X
        jd = _find_phase_jd(180.0, JD_START)
        sundir = self._sundir_at(jd)
        self.assertGreater(sundir[0], 0.99)

    def test_new_moon_dark_side(self):
        # Новолуние: Солнце за Луной → SunDir ≈ −X (тёмная сторона)
        jd = _find_phase_jd(0.0, JD_START)
        sundir = self._sundir_at(jd)
        self.assertLess(sundir[0], -0.99)

    def test_quarter_terminator_in_disc_plane(self):
        # Квадратура: терминатор ⊥ взгляду → |SunDir_x| мал, вектор в
        # плоскости диска (|SunDir| ≈ 1)
        jd = _find_phase_jd(90.0, JD_START)
        sundir = self._sundir_at(jd)
        norm = math.sqrt(sum(c * c for c in sundir))
        self.assertAlmostEqual(norm, 1.0, places=6)
        self.assertLess(abs(sundir[0]), 0.05)

    def test_no_flip_at_conjunction(self):
        # Главное: в соединении направление определено и непрерывно
        # (старая хорда давала здесь шум/flip)
        jd_new = _find_phase_jd(0.0, JD_START)
        dirs = []
        for offset in (-0.02, -0.001, 0.0, 0.001, 0.02):
            d = self._sundir_at(jd_new + offset)
            for c in d:
                self.assertFalse(math.isnan(c))
            norm = math.sqrt(sum(c * c for c in d))
            self.assertAlmostEqual(norm, 1.0, places=6)
            dirs.append(d)
        # Соседние направления почти совпадают (нет скачка)
        for d0, d1 in zip(dirs, dirs[1:]):
            dot = sum(a * b for a, b in zip(d0, d1))
            self.assertGreater(dot, 0.999)
        # И все — тёмная сторона (SunDir ≈ −X)
        for d in dirs:
            self.assertLess(d[0], -0.99)

    def test_unit_length_always(self):
        # Единичная длина в любой момент месячного окна
        for n in range(-30, 31):
            sundir = self._sundir_at(JD_START + n)
            norm = math.sqrt(sum(c * c for c in sundir))
            self.assertAlmostEqual(norm, 1.0, places=6)


if __name__ == "__main__":
    unittest.main()