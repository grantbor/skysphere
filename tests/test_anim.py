# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты чистой математики анимации (этап 5)."""

from __future__ import annotations

import math
import unittest

from astro.anim import (
    SIDEREAL_HOURS_PER_DAY,
    hours_per_frame,
    pole_axis_enu,
    rotation_angle_rad,
)


class TestPoleAxis(unittest.TestCase):
    def test_equator(self):
        # на экваторе полюс мира на севере (ENU: +Y)
        v = pole_axis_enu(0.0)
        self.assertAlmostEqual(v[0], 0.0, places=12)
        self.assertAlmostEqual(v[1], 1.0, places=12)
        self.assertAlmostEqual(v[2], 0.0, places=12)

    def test_north_pole(self):
        # в северном полушарии полюс в зените (+Z); cos(90°) ≈ 6e-17, не 0
        v = pole_axis_enu(90.0)
        self.assertAlmostEqual(v[0], 0.0, places=12)
        self.assertAlmostEqual(v[1], 0.0, places=12)
        self.assertAlmostEqual(v[2], 1.0, places=12)

    def test_mid_latitude_unit(self):
        v = pole_axis_enu(55.7558)
        self.assertAlmostEqual(math.sqrt(sum(c * c for c in v)), 1.0, places=12)
        self.assertAlmostEqual(v[0], 0.0, places=12)
        self.assertAlmostEqual(v[1], math.cos(math.radians(55.7558)), places=12)
        self.assertAlmostEqual(v[2], math.sin(math.radians(55.7558)), places=12)


class TestTimeMapping(unittest.TestCase):
    def test_hours_per_frame(self):
        hpf = hours_per_frame(60.0, 24)
        self.assertAlmostEqual(hpf, SIDEREAL_HOURS_PER_DAY / (60.0 * 24))

    def test_day_consistency(self):
        # период × fps кадров × время на кадр = звёздные сутки
        period, fps = 120.0, 30
        frames_per_day = period * fps
        self.assertAlmostEqual(
            frames_per_day * hours_per_frame(period, fps),
            SIDEREAL_HOURS_PER_DAY,
            places=9,
        )

    def test_zero_period_is_static(self):
        self.assertEqual(hours_per_frame(0.0, 24), 0.0)
        self.assertEqual(hours_per_frame(-5.0, 24), 0.0)
        self.assertEqual(rotation_angle_rad(10, 0.0, 24), 0.0)

    def test_zero_fps_is_static(self):
        self.assertEqual(hours_per_frame(60.0, 0), 0.0)
        self.assertEqual(rotation_angle_rad(10, 60.0, 0), 0.0)

    def test_full_rotation_angle(self):
        # за period_s секунд (period×fps кадров) поворот = 2π
        period, fps = 90.0, 24
        angle = rotation_angle_rad(period * fps, period, fps)
        self.assertAlmostEqual(angle, 2.0 * math.pi, places=9)

    def test_angle_sign_and_linearity(self):
        a1 = rotation_angle_rad(24, 60.0, 24)   # 1 секунда при 24 fps
        a2 = rotation_angle_rad(48, 60.0, 24)
        self.assertGreater(a1, 0.0)
        self.assertAlmostEqual(a2, 2.0 * a1, places=12)


if __name__ == "__main__":
    unittest.main()