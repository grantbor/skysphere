# SPDX-License-Identifier: GPL-3.0-or-later
"""Угловой размер Луны и хорда на сфере (чистая математика).

Исторически файл тестировал также раскладку billboard'а и спрайты фаз
(этап 3e) — эти конструкции удалены (Луна: UV-сфера + SunDir-шейдер,
рефактор grant 2026-12-31); остались только тесты углового размера,
которые использует gen/moon.py.
"""

from __future__ import annotations

import math
import unittest

from astro.layers import chord_length_m, moon_angular_diameter_deg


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


if __name__ == "__main__":
    unittest.main()