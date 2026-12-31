# SPDX-License-Identifier: GPL-3.0-or-later
"""Кроссфейд фаз Луны: чистая математика astro.moon.phase_sprite_mix."""

import math
import unittest

from astro.moon import (
    phase_sprite_filename_index,
    phase_sprite_mix,
)


class TestPhaseSpriteMix(unittest.TestCase):
    def test_new_moon(self):
        idx, frac = phase_sprite_mix(0.0)
        self.assertEqual(idx, 0)
        self.assertAlmostEqual(frac, 0.0, places=12)

    def test_half_step(self):
        # половина шага между phase_01 и phase_02
        idx, frac = phase_sprite_mix(360.0 / 28.0 * 0.5)
        self.assertEqual(idx, 0)
        self.assertAlmostEqual(frac, 0.5, places=12)

    def test_full_moon_region(self):
        # 180° = полнолуние: t = 14.0 -> idx 14, frac 0
        idx, frac = phase_sprite_mix(180.0)
        self.assertEqual(idx, 14)
        self.assertAlmostEqual(frac, 0.0, places=12)

    def test_wraparound(self):
        # 359° -> t = 27.922 -> idx 27, frac ~0.92
        idx, frac = phase_sprite_mix(359.0)
        self.assertEqual(idx, 27)
        self.assertAlmostEqual(frac, 359.0 / 360.0 * 28.0 - 27.0, places=12)

    def test_out_of_range_wraps(self):
        idx, frac = phase_sprite_mix(360.0 + 90.0)
        self.assertEqual(idx, phase_sprite_mix(90.0)[0])
        self.assertAlmostEqual(frac, phase_sprite_mix(90.0)[1], places=12)

    def test_continuity_at_integer_boundary(self):
        eps = 1e-9
        below = phase_sprite_mix(360.0 / 28.0 * 3.0 - eps)
        above = phase_sprite_mix(360.0 / 28.0 * 3.0 + eps)
        # при переходе границы индекс меняется, frac скачет 1->0,
        # но отображаемая картинка непрерывна (B-спрайт "нижнего" = A "верхнего")
        self.assertEqual(below[0], 2)
        self.assertGreater(below[1], 1.0 - 1e-6)
        self.assertEqual(above[0], 3)
        self.assertLess(above[1], 1e-6)

    def test_filenames(self):
        self.assertEqual(phase_sprite_filename_index(0), "phase_01.png")
        self.assertEqual(phase_sprite_filename_index(27), "phase_28.png")
        self.assertEqual(phase_sprite_filename_index(28), "phase_01.png")


if __name__ == "__main__":
    unittest.main()