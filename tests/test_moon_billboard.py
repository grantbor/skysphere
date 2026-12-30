# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты раскладки Луны-billboard (этап 3e): чистая математика.

bpy-слой (gen/moon.py) юнит-тестами не покрывается — проверяется
вручную в Blender.
"""

from __future__ import annotations

import math
import os
import unittest

from astro.layers import (
    billboard_basis,
    chord_length_m,
    moon_angular_diameter_deg,
)
from astro.moon import phase_sprite_filename, phase_sprite_index

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MOON_DIR = os.path.join(_REPO_ROOT, "data", "moon")


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(a):
    return math.sqrt(_dot(a, a))


class TestMoonAngularSize(unittest.TestCase):
    def test_typical_distance(self):
        # d ≈ 60 R⊕ → ~1.9° (реальный средний угловой диаметр Луны)
        ang = moon_angular_diameter_deg(60.0)
        self.assertAlmostEqual(ang, 1.910, delta=0.01)

    def test_perigee_apogee_range(self):
        self.assertGreater(moon_angular_diameter_deg(55.0), 2.0)
        self.assertLess(moon_angular_diameter_deg(64.0), 1.8)

    def test_invalid_distance(self):
        with self.assertRaises(ValueError):
            moon_angular_diameter_deg(1.0)
        with self.assertRaises(ValueError):
            moon_angular_diameter_deg(0.5)

    def test_chord_length(self):
        # 180° на сфере R — диаметр 2R
        self.assertAlmostEqual(chord_length_m(100.0, 180.0), 200.0)
        # малый угол: хорда ≈ дуга
        self.assertAlmostEqual(chord_length_m(100.0, 1.91), 100.0 * math.radians(1.91), delta=0.01)


class TestBillboardBasis(unittest.TestCase):
    def test_zenith_moon_sun_east(self):
        # Луна в зените, Солнце на востоке (+X): ось x смотрит на восток.
        x, y, z = billboard_basis((0.0, 0.0, 100.0), (1.0, 0.0, 0.0))
        self.assertAlmostEqual(x[0], 1.0, places=9)
        self.assertAlmostEqual(x[1], 0.0, places=9)
        self.assertAlmostEqual(x[2], 0.0, places=9)
        # z — в центр сферы (вниз)
        self.assertAlmostEqual(z, (0.0, 0.0, -1.0), places=9)
        # y = z × x = (0,-1,0)
        self.assertAlmostEqual(y, (0.0, -1.0, 0.0), places=9)

    def test_orthonormal_right_handed(self):
        cases = [
            ((0.0, 0.0, 100.0), (1.0, 0.3, 0.2)),
            ((100.0, 0.0, 0.0), (0.0, 1.0, 0.5)),
            ((30.0, 40.0, 50.0), (-1.0, -0.5, 0.8)),
            ((0.0, -100.0, 10.0), (0.0, 0.0, -1.0)),  # Солнце «под ногами»
        ]
        for pos, sun in cases:
            with self.subTest(pos=pos, sun=sun):
                x, y, z = billboard_basis(pos, sun)
                for v in (x, y, z):
                    self.assertAlmostEqual(_norm(v), 1.0, places=9)
                self.assertAlmostEqual(_dot(x, y), 0.0, places=9)
                self.assertAlmostEqual(_dot(x, z), 0.0, places=9)
                self.assertAlmostEqual(_dot(y, z), 0.0, places=9)
                # правомерность: x × y = z
                self.assertAlmostEqual(_cross(x, y)[0], z[0], places=9)
                self.assertAlmostEqual(_cross(x, y)[1], z[1], places=9)
                self.assertAlmostEqual(_cross(x, y)[2], z[2], places=9)

    def test_normal_points_to_center(self):
        pos = (60.0, -80.0, 0.0)
        x, y, z = billboard_basis(pos, (0.0, 0.0, 1.0))
        n = tuple(c / _norm(pos) for c in pos)
        self.assertAlmostEqual(z, tuple(-c for c in n), places=9)

    def test_waxing_lit_side_faces_sun(self):
        # Растущая фаза: +X спрайта (свет) — в сторону Солнца.
        pos = (0.0, 50.0, 86.6)  # Луна высоко на севере
        sun = (10.0, 0.0, 20.0)
        x, y, z = billboard_basis(pos, sun, waning=False)
        # проекция Солнца в касательную плоскость совпадает с x
        s = tuple(c / _norm(sun) for c in sun)
        n = tuple(c / _norm(pos) for c in pos)
        tangent = tuple(a - _dot(s, n) * b for a, b in zip(s, n))
        tn = _norm(tangent)
        tangent = tuple(c / tn for c in tangent)
        self.assertGreater(_dot(x, tangent), 0.999)

    def test_waning_lit_side_faces_sun(self):
        # Убывающая фаза: +X спрайта развёрнут ОТ Солнца, т.е. свет (−X)
        # смотрит на Солнце.
        pos = (0.0, 50.0, 86.6)
        sun = (10.0, 0.0, 20.0)
        x1, _, _ = billboard_basis(pos, sun, waning=False)
        x2, _, _ = billboard_basis(pos, sun, waning=True)
        # оси x противоположны (не вырожденные случаи)
        self.assertLess(_dot(x1, x2), -0.999)

    def test_degenerate_sun_along_radial(self):
        # Солнце вдоль радиала Луны — защищаемся: базис остаётся валидным.
        x, y, z = billboard_basis((0.0, 0.0, 100.0), (0.0, 0.0, 1.0))
        for v in (x, y, z):
            self.assertAlmostEqual(_norm(v), 1.0, places=9)
        self.assertAlmostEqual(_dot(x, z), 0.0, places=9)
        self.assertAlmostEqual(_cross(x, y)[0], z[0], places=9)
        self.assertAlmostEqual(_cross(x, y)[1], z[1], places=9)
        self.assertAlmostEqual(_cross(x, y)[2], z[2], places=9)

    def test_zero_vector_rejected(self):
        with self.assertRaises(ValueError):
            billboard_basis((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))


class TestPhaseSprites(unittest.TestCase):
    def test_filename_mapping(self):
        self.assertEqual(phase_sprite_filename(0.0), "phase_01.png")       # новолуние
        self.assertEqual(phase_sprite_filename(90.0), "phase_08.png")      # 1-я четверть
        self.assertEqual(phase_sprite_filename(180.0), "phase_15.png")     # полнолуние
        self.assertEqual(phase_sprite_filename(270.0), "phase_22.png")     # посл. четверть
        # 359° — снова почти новолуние → idx 0; phase_28 = idx 27 (окно ~347–354°)
        self.assertEqual(phase_sprite_filename(350.0), "phase_28.png")
        self.assertEqual(phase_sprite_filename(359.0), "phase_01.png")

    def test_all_files_exist(self):
        # Набор заказчика: phase_01..phase_28.png, 28 файлов.
        for i in range(1, 29):
            path = os.path.join(_MOON_DIR, f"phase_{i:02d}.png")
            self.assertTrue(os.path.exists(path), f"нет файла {path}")
        # и ни одного лишнего
        actual = sorted(f for f in os.listdir(_MOON_DIR) if f.startswith("phase_"))
        self.assertEqual(len(actual), 28)

    def test_filename_matches_index_function(self):
        for deg in (0.0, 13.0, 90.0, 180.0, 200.0, 350.0):
            idx = phase_sprite_index(deg)
            self.assertEqual(phase_sprite_filename(deg), f"phase_{idx + 1:02d}.png")


if __name__ == "__main__":
    unittest.main()