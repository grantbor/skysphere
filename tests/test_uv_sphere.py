# SPDX-License-Identifier: GPL-3.0-or-later
"""UV-сфера (astro/uv_sphere): топология, радиус, нормали, развёртка."""

import math
import unittest

from astro.uv_sphere import UV_SPHERE_RINGS, UV_SPHERE_SEGMENTS, uv_sphere_mesh


def _norm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


class TestUvSphereTopology(unittest.TestCase):
    def test_counts_default(self):
        verts, faces, face_uvs = uv_sphere_mesh()
        # 2 полюса + (rings−1) колец × (segments+1) вершин (шов продублирован)
        self.assertEqual(len(verts), 2 + (UV_SPHERE_RINGS - 1) * (UV_SPHERE_SEGMENTS + 1))
        self.assertEqual(len(faces), UV_SPHERE_SEGMENTS * UV_SPHERE_RINGS)
        self.assertEqual(len(face_uvs), len(faces))
        for face, uvs in zip(faces, face_uvs):
            self.assertIn(len(face), (3, 4))
            self.assertEqual(len(face), len(uvs))

    def test_counts_small(self):
        verts, faces, _ = uv_sphere_mesh(segments=6, rings=3, radius=2.0)
        self.assertEqual(len(verts), 2 + 2 * 7)
        self.assertEqual(len(faces), 18)

    def test_invalid_params(self):
        with self.assertRaises(ValueError):
            uv_sphere_mesh(segments=2)
        with self.assertRaises(ValueError):
            uv_sphere_mesh(rings=1)
        with self.assertRaises(ValueError):
            uv_sphere_mesh(radius=0.0)


class TestUvSphereGeometry(unittest.TestCase):
    def test_all_vertices_on_sphere(self):
        radius = 0.26
        verts, _, _ = uv_sphere_mesh(radius=radius)
        for v in verts:
            self.assertAlmostEqual(_norm(v), radius, places=9)

    def test_normals_outward(self):
        verts, faces, _ = uv_sphere_mesh(segments=16, rings=8, radius=1.0)
        for face in faces:
            a, b, c = (verts[face[0]], verts[face[1]], verts[face[2]])
            n = _cross((b[0] - a[0], b[1] - a[1], b[2] - a[2]),
                       (c[0] - a[0], c[1] - a[1], c[2] - a[2]))
            centroid = tuple(
                sum(verts[i][k] for i in face) / len(face) for k in range(3)
            )
            self.assertGreater(
                n[0] * centroid[0] + n[1] * centroid[1] + n[2] * centroid[2],
                0.0,
                f"нормаль внутрь у faces {face}",
            )

    def test_seam_duplicated(self):
        # Колонки i=0 и i=segments — одна позиция (с float-допуском:
        # sin(−π) и sin(π) различаются на ~1e-16), разные UV (шов)
        verts, _, _ = uv_sphere_mesh(segments=8, rings=4, radius=1.0)
        for j in range(1, 3):  # средние кольца
            i0 = 2 + (j - 1) * 9 + 0
            i1 = 2 + (j - 1) * 9 + 8
            for c0, c1 in zip(verts[i0], verts[i1]):
                self.assertAlmostEqual(c0, c1, places=12)

    def test_texture_center_faces_plus_x(self):
        # u=0.5, v=0.5 (центр текстуры, экватор) — на +X («видимая сторона»)
        segments, rings = UV_SPHERE_SEGMENTS, UV_SPHERE_RINGS
        j = rings // 2          # экватор
        i = segments // 2       # u = 0.5
        verts, _, _ = uv_sphere_mesh(radius=1.0)
        v = verts[2 + (j - 1) * (segments + 1) + i]
        self.assertAlmostEqual(v[0], 1.0, places=9)
        self.assertAlmostEqual(v[1], 0.0, places=9)
        self.assertAlmostEqual(v[2], 0.0, places=9)

    def test_poles_on_z(self):
        verts, _, _ = uv_sphere_mesh(radius=1.0)
        self.assertEqual(verts[0], (0.0, 0.0, -1.0))  # южный полюс
        self.assertEqual(verts[1], (0.0, 0.0, 1.0))   # северный полюс


class TestUvSphereUnwrap(unittest.TestCase):
    def test_uv_range_and_monotonic(self):
        _, faces, face_uvs = uv_sphere_mesh(segments=8, rings=4, radius=1.0)
        for uvs in face_uvs:
            for u, v in uvs:
                self.assertGreaterEqual(u, 0.0)
                self.assertLessEqual(u, 1.0)
                self.assertGreaterEqual(v, 0.0)
                self.assertLessEqual(v, 1.0)

    def test_uv_v_increases_north(self):
        # v: 0 — южный полюс, 1 — северный (+Z = северный полюс Луны)
        _, faces, face_uvs = uv_sphere_mesh(segments=8, rings=4, radius=1.0)
        # Полярные веера: первая грань — южный (v=0 у полюсной вершины),
        # последние segments граней — северный (v=1)
        self.assertEqual(face_uvs[0][0][1], 0.0)
        self.assertEqual(face_uvs[-1][0][1], 1.0)

    def test_east_is_counterclockwise(self):
        # Восточная долгота (u > 0.5) — в +Y: при взгляде с +X (up +Z)
        # восток справа, развёртка не зеркальная
        verts, _, _ = uv_sphere_mesh(radius=1.0)
        j = UV_SPHERE_RINGS // 2
        i_east = (UV_SPHERE_SEGMENTS // 2) + 8  # u = 0.5 + 8/128 → восток
        v = verts[2 + (j - 1) * (UV_SPHERE_SEGMENTS + 1) + i_east]
        self.assertGreater(v[1], 0.0)


if __name__ == "__main__":
    unittest.main()