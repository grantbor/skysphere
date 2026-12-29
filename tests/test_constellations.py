# SPDX-License-Identifier: GPL-3.0-or-later
"""Проверка данных созвездий, прецессии и тестов принадлежности.

Тесты membership/lines пропускаются, пока данные не сгенерированы
(см. tools/fetch_constellations.py). Тесты прецессии работают всегда.
"""

import json
import os
import unittest

from astro.constellations import constellation_of_b1875, constellation_of_j2000
from astro.precess import b1875_to_j2000, j2000_to_b1875

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BOUNDARIES_PATH = os.path.join(_ROOT, "data", "constellations", "boundaries.json")
_LINES_PATH = os.path.join(_ROOT, "data", "constellations", "lines.json")
_CATALOG_PATH = os.path.join(_ROOT, "data", "stars", "bsc.json")

# Опорные пары из таблицы 'out' VizieR VI/42 (Roman 1987):
# (RA1875°, DE1875°) → (RA_ICRS°, DE_ICRS°), созвездие точки.
_REFERENCE_PAIRS = (
    ((135.0000, +65.0000), (137.6201, +64.4967), "UMa"),
    ((352.5000, -20.0000), (354.1298, -19.3086), "Aqr"),
    ((76.8000, +9.1200), (78.5108, +9.2688), "Ori"),
    ((141.8325, -19.9000), (143.2777, -20.4527), "Hya"),
    ((193.3320, +22.0000), (194.8655, +21.3249), "Com"),
    ((235.0305, -12.1234), (236.7573, -12.5137), "Lib"),
    ((285.0000, -40.0000), (287.1603, -39.8072), "CrA"),
    ((93.3330, -81.1234), (90.4715, -81.1465), "Men"),
)


def _load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


_BOUNDARIES = _load_json(_BOUNDARIES_PATH)
_LINES = _load_json(_LINES_PATH)
_CATALOG = _load_json(_CATALOG_PATH)


class TestPrecession(unittest.TestCase):
    """astro.precess: сверка с опорными парами Roman 1987."""

    def test_b1875_to_j2000_reference_pairs(self):
        # Модель первого порядка (поворот вокруг полюса эклиптики);
        # ожидаемая точность ~0.01–0.05° на интервале 125 лет.
        for (ra1875, dec1875), (ra_j2000, dec_j2000), _ in _REFERENCE_PAIRS:
            ra, dec = b1875_to_j2000(ra1875, dec1875)
            self.assertAlmostEqual(ra, ra_j2000, delta=0.05,
                                   msg=f"RA для {(ra1875, dec1875)}")
            self.assertAlmostEqual(dec, dec_j2000, delta=0.05,
                                   msg=f"Dec для {(ra1875, dec1875)}")

    def test_round_trip(self):
        for (ra1875, dec1875), _, _ in _REFERENCE_PAIRS:
            ra_j2000, dec_j2000 = b1875_to_j2000(ra1875, dec1875)
            ra_back, dec_back = j2000_to_b1875(ra_j2000, dec_j2000)
            self.assertAlmostEqual(ra_back, ra1875, places=6)
            self.assertAlmostEqual(dec_back, dec1875, places=6)


@unittest.skipIf(_BOUNDARIES is None,
                 "данные не сгенерированы (tools/fetch_constellations.py)")
class TestBoundaryData(unittest.TestCase):
    def test_count_and_labels(self):
        segments = _BOUNDARIES["segments"]
        self.assertEqual(len(segments), _BOUNDARIES["count"])
        labels = {s[3] for s in segments}
        self.assertEqual(len(labels), 88)
        # «редкие» созвездия, которые легко пропустить при выгрузке
        tricky = {"UMi", "Oct", "Cru", "CrA", "Tel", "Pyx", "Lyn", "Lup",
                  "Sco", "TrA", "Vul", "Ara", "Crt", "Dor", "Phe",
                  "CMa", "CMi", "CVn", "LMi"}
        self.assertTrue(tricky <= labels, f"нет: {sorted(tricky - labels)}")

    def test_segment_ranges(self):
        for ra_low, ra_up, de_low, const in _BOUNDARIES["segments"]:
            self.assertGreaterEqual(ra_low, 0.0)
            self.assertLessEqual(ra_up, 24.0)
            self.assertLessEqual(ra_low, ra_up)
            self.assertGreaterEqual(de_low, -90.0)
            self.assertLessEqual(de_low, 88.0)

    def test_polar_closures(self):
        segments = {(s[0], s[1], s[2], s[3]) for s in _BOUNDARIES["segments"]}
        self.assertIn((0.0, 24.0, 88.0, "UMi"), segments)
        self.assertIn((0.0, 24.0, -90.0, "Oct"), segments)


@unittest.skipIf(_BOUNDARIES is None,
                 "данные не сгенерированы (tools/fetch_constellations.py)")
class TestMembershipB1875(unittest.TestCase):
    """Scanline-тест по границам напрямую (без прецессии)."""

    def test_reference_points(self):
        for (ra1875, dec1875), _, expected in _REFERENCE_PAIRS:
            self.assertEqual(constellation_of_b1875(ra1875, dec1875), expected,
                             f"точка {(ra1875, dec1875)}")


@unittest.skipIf(_BOUNDARIES is None,
                 "данные не сгенерированы (tools/fetch_constellations.py)")
class TestMembershipJ2000(unittest.TestCase):
    """Сквозной тест: J2000 → прецессия → scanline."""

    def test_reference_points(self):
        for (_, _), (ra_j2000, dec_j2000), expected in _REFERENCE_PAIRS:
            self.assertEqual(constellation_of_j2000(ra_j2000, dec_j2000), expected,
                             f"точка {(ra_j2000, dec_j2000)}")

    def test_known_stars(self):
        # Яркие звёзды глубоко внутри своих созвездий (J2000).
        cases = (
            ((37.9546, 89.2641), "UMi"),    # Полярная
            ((101.2871, -16.7161), "CMa"),  # Сириус
            ((213.9153, 19.1824), "Boo"),   # Арктур
            ((203.6720, -11.1613), "Vir"),  # Спика
            ((186.6496, -63.0991), "Cru"),  # Акрукс
            ((279.2339, 38.7837), "Lyr"),   # Вега
        )
        for (ra, dec), expected in cases:
            self.assertEqual(constellation_of_j2000(ra, dec), expected,
                             f"звезда {(ra, dec)}")


@unittest.skipIf(_LINES is None,
                 "данные не сгенерированы (tools/fetch_constellations.py)")
class TestLines(unittest.TestCase):
    def test_count_and_keys(self):
        constellations = _LINES["constellations"]
        self.assertEqual(len(constellations), _LINES["count"])
        # все 88 из stellarium modern_iau (Men/Sex — нативно)
        self.assertEqual(len(constellations), 88)
        labels = {s[3] for s in _BOUNDARIES["segments"]} if _BOUNDARIES else set()
        if labels:
            self.assertTrue(set(constellations) <= labels,
                            f"ключи вне IAU-88: {sorted(set(constellations) - labels)}")

    def test_chains(self):
        extra_ids = {int(k) for k in (_LINES.get("extra_stars") or {})}
        for abbrev, chains in _LINES["constellations"].items():
            self.assertGreater(len(chains), 0, abbrev)
            for chain in chains:
                self.assertGreaterEqual(len(chain), 2, f"{abbrev}: {chain}")
                for hr in chain:
                    self.assertGreaterEqual(hr, 1)
                    # реальные HR 1..9110 либо проектные синтетические
                    # номера из extra_stars (звёзды фигур без HR)
                    self.assertTrue(hr <= 9110 or hr in extra_ids,
                                    f"{abbrev}: подозрительный номер {hr}")

    @unittest.skipIf(_CATALOG is None, "каталог звёзд не сгенерирован")
    def test_hr_numbers_exist_in_catalog(self):
        # данные stellarium modern_iau полностью покрыты bsc.json
        # (исключение — extra_stars: вершины без HR, координаты в lines.json)
        catalog_hrs = {s["hr"] for s in _CATALOG["stars"]}
        extra_ids = {int(k) for k in (_LINES.get("extra_stars") or {})}
        missing = set()
        for chains in _LINES["constellations"].values():
            for chain in chains:
                missing.update(hr for hr in chain
                               if hr not in catalog_hrs and hr not in extra_ids)
        self.assertEqual(missing, set(), f"нет в каталоге: {sorted(missing)}")


    @unittest.skipIf(_CATALOG is None, "каталог звёзд не сгенерирован")
    def test_project_figures_are_in_their_constellations(self):
        # Men и Sex сейчас приходят нативно из stellarium modern_iau
        # (ранее добавлялись проектом); проверка сохранена как защита
        # от опечаток в HR: цепочки должны сидеть внутри границ своих
        # созвездий.
        catalog = {s["hr"]: s for s in _CATALOG["stars"]}
        for abbrev in ("Men", "Sex"):
            chains = _LINES["constellations"].get(abbrev)
            self.assertIsNotNone(chains, f"{abbrev} отсутствует в lines.json")
            for chain in chains:
                for hr in chain:
                    star = catalog.get(hr)
                    self.assertIsNotNone(star, f"HR {hr} ({abbrev}) нет в каталоге")
                    self.assertEqual(
                        constellation_of_j2000(star["ra_deg"], star["dec_deg"]),
                        abbrev, f"HR {hr} не внутри {abbrev}")


if __name__ == "__main__":
    unittest.main()