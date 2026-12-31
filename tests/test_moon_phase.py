# SPDX-License-Identifier: GPL-3.0-or-later
"""Фаза Луны -> поворот градиента шейдера (дизайн grant, moon-01.py)."""

import unittest

from astro.moon import moon_phase_rotation_deg


class TestMoonPhaseRotation(unittest.TestCase):
    def test_new_moon(self):
        # φ = 0 (новолуние) -> θ = 180° (градиент в −X, видимая сторона тёмна)
        self.assertAlmostEqual(moon_phase_rotation_deg(0.0), 180.0)

    def test_full_moon(self):
        # φ = 180 (полнолуние) -> θ = 0°
        self.assertAlmostEqual(moon_phase_rotation_deg(180.0), 0.0)

    def test_first_quarter(self):
        self.assertAlmostEqual(moon_phase_rotation_deg(90.0), 90.0)

    def test_last_quarter_mirror(self):
        # убывающая половина — зеркальная растущей
        self.assertAlmostEqual(moon_phase_rotation_deg(270.0), 270.0)

    def test_wraparound(self):
        self.assertAlmostEqual(moon_phase_rotation_deg(359.0), 181.0)
        self.assertAlmostEqual(moon_phase_rotation_deg(360.0 + 45.0), 135.0)

    def test_range(self):
        for deg in range(0, 360, 7):
            theta = moon_phase_rotation_deg(float(deg))
            self.assertGreaterEqual(theta, 0.0)
            self.assertLess(theta, 360.0)


if __name__ == "__main__":
    unittest.main()