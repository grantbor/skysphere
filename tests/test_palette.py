# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты разбора цветов палитры (astro.palette)."""

from __future__ import annotations

import unittest

from astro.palette import hex_to_rgb


class TestHexToRgb(unittest.TestCase):
    def test_white_black(self):
        self.assertEqual(hex_to_rgb("#FFFFFF"), (1.0, 1.0, 1.0))
        self.assertEqual(hex_to_rgb("#000000"), (0.0, 0.0, 0.0))

    def test_red(self):
        self.assertEqual(hex_to_rgb("#FF1E2F"), (1.0, 0x1E / 255.0, 0x2F / 255.0))

    def test_no_hash(self):
        self.assertEqual(hex_to_rgb("7DC6FF"), hex_to_rgb("#7DC6FF"))

    def test_eight_digits_alpha_ignored(self):
        self.assertEqual(hex_to_rgb("#7DC6FFFF"), hex_to_rgb("#7DC6FF"))

    def test_case_insensitive(self):
        self.assertEqual(hex_to_rgb("#abcdef"), hex_to_rgb("#ABCDEF"))

    def test_invalid(self):
        for bad in ("", "#FFF", "#GGGGGG", "#12345", "#1234567"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    hex_to_rgb(bad)


if __name__ == "__main__":
    unittest.main()