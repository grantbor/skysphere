# SPDX-License-Identifier: GPL-3.0-or-later
"""Тесты линий созвездий (этап 3c). Без bpy: только чистые функции."""

import json
import os
import unittest

from astro import constellations as co

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BSC_PATH = os.path.join(_REPO_ROOT, "data", "stars", "bsc.json")

POS = {1: (0.0, 0.0, 1.0), 2: (1.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0)}


class TestBuildEdgeMeshData(unittest.TestCase):
    def test_simple_polyline(self):
        verts, edges = co.build_edge_mesh_data([[1, 2, 3]], POS)
        self.assertEqual(len(verts), 3)
        self.assertEqual(edges, [(0, 1), (1, 2)])
        self.assertEqual(verts, [POS[1], POS[2], POS[3]])

    def test_dedup_shared_stars(self):
        # звезда 2 входит в две полилинии — вершина одна, ребро не дублируется
        verts, edges = co.build_edge_mesh_data([[1, 2], [2, 3]], POS)
        self.assertEqual(len(verts), 3)
        self.assertEqual(edges, [(0, 1), (1, 2)])

    def test_missing_star_breaks_polyline(self):
        # 999 отсутствует: сегменты 2-999 и 999-3 пропускаются
        verts, edges = co.build_edge_mesh_data([[1, 2, 999, 3]], POS)
        self.assertEqual(len(verts), 3)
        self.assertEqual(edges, [(0, 1)])  # только 1-2; 2-3 не соединяются

    def test_single_element_polyline_ignored(self):
        verts, edges = co.build_edge_mesh_data([[2]], POS)
        self.assertEqual(len(verts), 1)
        self.assertEqual(edges, [])

    def test_empty(self):
        verts, edges = co.build_edge_mesh_data([], POS)
        self.assertEqual((verts, edges), ([], []))

    def test_repeated_star_in_polyline(self):
        # замкнутая фигура: 1-2-3-1
        verts, edges = co.build_edge_mesh_data([[1, 2, 3, 1]], POS)
        self.assertEqual(len(verts), 3)
        self.assertEqual(edges, [(0, 1), (1, 2), (2, 0)])


class TestLinesData(unittest.TestCase):
    def test_eighty_eight_constellations(self):
        lines = co.load_lines()
        self.assertEqual(len(lines), 88)

    def test_all_hr_numbers_present_in_bsc(self):
        with open(_BSC_PATH, encoding="utf-8") as fh:
            bsc = json.load(fh)
        hr_set = {s["hr"] for s in bsc["stars"]}
        used = {
            hr
            for polys in co.load_lines().values()
            for poly in polys
            for hr in poly
        }
        self.assertEqual(used - hr_set, set(),
                         "HR-номера линий отсутствуют в bsc.json")

    def test_full_pipeline_positions(self):
        # все 88 фигур мапятся без потерь при полном каталоге
        with open(_BSC_PATH, encoding="utf-8") as fh:
            bsc = json.load(fh)
        hr_to_position = {
            s["hr"]: (s["ra_deg"], s["dec_deg"], s["vmag"])
            for s in bsc["stars"]
        }
        polylines = [
            poly for group in co.load_lines().values() for poly in group
        ]
        verts, edges = co.build_edge_mesh_data(polylines, hr_to_position)
        self.assertGreater(len(edges), 150)  # порядок сотен сегментов
        unique_hr = {hr for poly in polylines for hr in poly}
        self.assertEqual(len(verts), len(unique_hr))


if __name__ == "__main__":
    unittest.main()