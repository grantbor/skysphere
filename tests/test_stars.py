# SPDX-License-Identifier: GPL-3.0-or-later
"""Проверка bundled-каталога звёзд data/stars/bsc.json.

Тесты пропускаются, пока каталог не сгенерирован
(см. tools/fetch_stars.py).
"""

import json
import math
import os
import unittest

CATALOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "stars", "bsc.json",
)


def _load_catalog():
    if not os.path.exists(CATALOG_PATH):
        return None
    with open(CATALOG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


_CATALOG = _load_catalog()


@unittest.skipIf(_CATALOG is None, "каталог не сгенерирован (tools/fetch_stars.py)")
class TestStarCatalog(unittest.TestCase):
    def test_count(self):
        # BSC содержит записи вплоть до ~6.7m; после фильтра Vmag<=6.5
        # остаётся ~8400 звёзд.
        self.assertGreaterEqual(_CATALOG["count"], 8000)
        self.assertEqual(len(_CATALOG["stars"]), _CATALOG["count"])

    def test_magnitude_limit(self):
        for star in _CATALOG["stars"]:
            self.assertLessEqual(star["vmag"], _CATALOG["vmag_limit"] + 1e-9)

    def test_coordinate_ranges(self):
        for star in _CATALOG["stars"]:
            self.assertGreaterEqual(star["ra_deg"], 0.0)
            self.assertLess(star["ra_deg"], 360.0)
            self.assertGreaterEqual(star["dec_deg"], -90.0)
            self.assertLessEqual(star["dec_deg"], 90.0)

    def test_sirius(self):
        # Сириус: HR 2491, RA 06h45m08.9s, Dec -16d42m58s, V = -1.46
        sirius = next((s for s in _CATALOG["stars"] if s["hr"] == 2491), None)
        self.assertIsNotNone(sirius, "HR 2491 (Сириус) отсутствует")
        self.assertAlmostEqual(sirius["ra_deg"], 101.2871, delta=0.01)
        self.assertAlmostEqual(sirius["dec_deg"], -16.7161, delta=0.01)
        self.assertAlmostEqual(sirius["vmag"], -1.46, delta=0.01)

    def test_polaris(self):
        # Полярная: HR 424, RA 02h31m49.1s, Dec +89d15m51s
        polaris = next((s for s in _CATALOG["stars"] if s["hr"] == 424), None)
        self.assertIsNotNone(polaris)
        self.assertAlmostEqual(polaris["ra_deg"], 37.9546, delta=0.01)
        self.assertAlmostEqual(polaris["dec_deg"], 89.2641, delta=0.01)

    def test_unique_hr_numbers(self):
        hrs = [s["hr"] for s in _CATALOG["stars"]]
        self.assertEqual(len(hrs), len(set(hrs)))

    def test_sky_coverage(self):
        # Небо должно быть покрыто равномерно: в каждом 30°-секторе
        # по RA есть звезды (грубая защита от обрезанного файла).
        sectors = [0] * 12
        for star in _CATALOG["stars"]:
            sectors[int(star["ra_deg"] // 30)] += 1
        self.assertTrue(all(n > 100 for n in sectors), f"сектора: {sectors}")


if __name__ == "__main__":
    unittest.main()