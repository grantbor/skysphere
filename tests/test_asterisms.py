# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты астеризмов (этап 3f): загрузчик, валидация, целостность данных.

bpy-слой (gen/asterisms.py, nodes/nss_astelines.py) юнит-тестами не
покрывается — проверяется вручную в Blender.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from astro.asterisms import (
    AsterismDataError,
    load_asterisms,
    validate_asterism,
)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BSC_PATH = os.path.join(_REPO_ROOT, "data", "stars", "bsc.json")

with open(_BSC_PATH, encoding="utf-8") as _fh:
    _BSC_HRS = {star["hr"]: star for star in json.load(_fh)["stars"]}


class TestLoadAsterisms(unittest.TestCase):
    def test_starts_set_is_loaded(self):
        asterisms = load_asterisms()
        self.assertEqual(
            sorted(asterisms),
            [
                "big_dipper",
                "leo_sickle",
                "orions_belt",
                "orions_sword",
                "pegasus_square",
                "spring_triangle",
                "summer_triangle",
                "water_jar",
                "winter_circle",
                "winter_triangle",
            ],
        )

    def test_all_hrs_in_bsc(self):
        for slug, asterism in load_asterisms().items():
            for a, b in asterism["segments"]:
                with self.subTest(asterism=slug, segment=(a, b)):
                    self.assertIn(a, _BSC_HRS)
                    self.assertIn(b, _BSC_HRS)

    def test_known_compositions(self):
        asterisms = load_asterisms()
        expected = {
            # Ковш: Дубхе, Мерак, Пхеда, Мегрез, Алиот, Мицар, Элькат
            "big_dipper": {4301, 4295, 4554, 4660, 4905, 5054, 5191},
            # Пояс Ориона: Альнитак, Альнилам, Минтака
            "orions_belt": {1949, 1903, 1852},
            # Меч Ориона: 42 Ori, θ¹ Ori, ι Ori
            "orions_sword": {1892, 1895, 1899},
            # Летний треугольник: Веха, Денеб, Альтайр
            "summer_triangle": {7001, 7924, 7557},
            # Весенний треугольник: Арктур, Спика, Денебола
            "spring_triangle": {5340, 5056, 4534},
            # Зимний треугольник: Сириус, Процион, Бетельгейзе
            "winter_triangle": {2491, 2943, 2061},
            # Зимний круг: + Поллукс, Кастор, Менкалинан, Капелла,
            # Альдебаран, Ригель
            "winter_circle": {
                2491, 2943, 2990, 2891, 2088, 1708, 1457, 1713,
            },
            # Кувшин Водолея: ζ² (центр) — γ, η, π
            "water_jar": {8559, 8518, 8597, 8539},
            # Серп Льва: Регул, η, γ¹ (Альгияба), ζ, μ, ε
            "leo_sickle": {3982, 3975, 4057, 4031, 3905, 3873},
            # Большой квадрат Пегаса: Альферац, Шеат, Маркаб, Альгениб
            "pegasus_square": {15, 8775, 8781, 39},
        }
        for slug, hrs in expected.items():
            with self.subTest(asterism=slug):
                actual = {
                    hr
                    for seg in asterisms[slug]["segments"]
                    for hr in seg
                }
                self.assertEqual(actual, hrs)

    def test_asterism_stars_are_bright(self):
        # все звёзды астеризмов — naked-eye, с запасом до предела каталога
        # (θ¹ Ori в мече — 5.13m)
        for slug, asterism in load_asterisms().items():
            for a, b in asterism["segments"]:
                with self.subTest(asterism=slug, segment=(a, b)):
                    self.assertLess(_BSC_HRS[a]["vmag"], 5.5)
                    self.assertLess(_BSC_HRS[b]["vmag"], 5.5)

    def test_big_dipper_bowl_is_closed(self):
        # решение grant: чаша Ковша замкнута segment'ом Дубхе — Мегрез
        segments = {
            tuple(sorted(seg))
            for seg in load_asterisms()["big_dipper"]["segments"]
        }
        self.assertIn(tuple(sorted((4301, 4660))), segments)

    def test_segments_non_degenerate(self):
        for slug, asterism in load_asterisms().items():
            for a, b in asterism["segments"]:
                with self.subTest(asterism=slug, segment=(a, b)):
                    self.assertNotEqual(a, b)


class TestValidateAsterism(unittest.TestCase):
    def test_minimal_valid(self):
        data = validate_asterism({"name": "X", "segments": [[1, 2]]})
        self.assertEqual(data["name"], "X")
        self.assertEqual(data["description"], "")
        self.assertEqual(data["segments"], [(1, 2)])

    def test_rejects_bad_structures(self):
        bad_cases = [
            [],                                        # не объект
            {"segments": [[1, 2]]},                   # нет name
            {"name": "  ", "segments": [[1, 2]]},    # пустое name
            {"name": "X"},                            # нет segments
            {"name": "X", "segments": []},            # пустой список
            {"name": "X", "segments": [1, 2]},        # не пара
            {"name": "X", "segments": [[1, 2, 3]]},   # три элемента
            {"name": "X", "segments": [[0, 2]]},      # HR <= 0
            {"name": "X", "segments": [[-1, 2]]},     # отрицательный HR
            {"name": "X", "segments": [["a", 2]]},    # не int
            {"name": "X", "segments": [[1, 2]], "description": 42},
        ]
        for case in bad_cases:
            with self.subTest(case=case):
                with self.assertRaises(AsterismDataError):
                    validate_asterism(case)

    def test_load_rejects_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = {"name": "X", "segments": "не список"}
            with open(os.path.join(tmp, "broken.json"), "w", encoding="utf-8") as fh:
                json.dump(broken, fh)
            with self.assertRaises(AsterismDataError):
                load_asterisms(tmp)

    def test_load_rejects_non_ascii_slug(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "кош.json"), "w", encoding="utf-8") as fh:
                json.dump({"name": "X", "segments": [[1, 2]]}, fh)
            with self.assertRaises(AsterismDataError):
                load_asterisms(tmp)

    def test_load_rejects_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(AsterismDataError):
                load_asterisms(tmp)


if __name__ == "__main__":
    unittest.main()