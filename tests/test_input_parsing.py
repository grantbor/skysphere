# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты разбора ввода панели (astro.input_parsing)."""

import unittest

from astro import input_parsing as ip
from astro.time_sideral import julian_date, parse_utc


class TestParseLocation(unittest.TestCase):
    def test_comma_format(self):
        self.assertEqual(
            ip.parse_location("55.018069, 82.944806"),
            (55.018069, 82.944806),
        )

    def test_without_comma(self):
        self.assertEqual(
            ip.parse_location("55.018069 82.944806"),
            (55.018069, 82.944806),
        )

    def test_comma_without_space(self):
        self.assertEqual(ip.parse_location("55.0,37.0"), (55.0, 37.0))

    def test_semicolon(self):
        self.assertEqual(ip.parse_location("55.0;37.0"), (55.0, 37.0))

    def test_negative_and_extremes(self):
        self.assertEqual(ip.parse_location("-33.86, 151.21"), (-33.86, 151.21))
        self.assertEqual(ip.parse_location("90, 180"), (90.0, 180.0))
        self.assertEqual(ip.parse_location("-90, -180"), (-90.0, -180.0))

    def test_wrong_count_raises(self):
        for bad in ("55.0", "55.0 37.0 10.0", "", "abc"):
            with self.assertRaises(ValueError, msg=bad):
                ip.parse_location(bad)

    def test_out_of_range_raises(self):
        for bad in ("91, 0", "0, 181", "-91, 0", "0, -181"):
            with self.assertRaises(ValueError, msg=bad):
                ip.parse_location(bad)

    def test_non_numeric_raises(self):
        with self.assertRaises(ValueError):
            ip.parse_location("север, восток")


class TestParseDate(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(ip.parse_date("20000101"), "2000-01-01")

    def test_leap_day_ok(self):
        self.assertEqual(ip.parse_date("20240229"), "2024-02-29")

    def test_leap_day_invalid_year(self):
        with self.assertRaises(ValueError):
            ip.parse_date("20230229")

    def test_bad_format_raises(self):
        for bad in ("2000-01-01", "20001301", "2000101", "abcdefgh", ""):
            with self.assertRaises(ValueError, msg=bad):
                ip.parse_date(bad)


class TestParseTime(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(ip.parse_time("000000"), "00:00:00")
        self.assertEqual(ip.parse_time("235959"), "23:59:59")

    def test_hhmm_accepted(self):
        self.assertEqual(ip.parse_time("1234"), "12:34:00")

    def test_out_of_range_raises(self):
        for bad in ("240000", "126000", "123460", "235960"):
            with self.assertRaises(ValueError, msg=bad):
                ip.parse_time(bad)

    def test_bad_format_raises(self):
        for bad in ("12:34:56", "12345", "abc", ""):
            with self.assertRaises(ValueError, msg=bad):
                ip.parse_time(bad)


class TestComposeUTC(unittest.TestCase):
    def test_compose(self):
        self.assertEqual(
            ip.compose_utc("20000101", "000000"), "2000-01-01 00:00:00"
        )

    def test_compose_feeds_parse_utc(self):
        # сквозная проверка: результат compose_utc понимается боевым парсером
        jd = julian_date(parse_utc(ip.compose_utc("20260215", "123000")))
        self.assertIsInstance(jd, float)
        self.assertGreater(jd, 2451544.5)

    def test_invalid_propagates(self):
        with self.assertRaises(ValueError):
            ip.compose_utc("20001301", "000000")
        with self.assertRaises(ValueError):
            ip.compose_utc("20000101", "250000")


if __name__ == "__main__":
    unittest.main()