# SPDX-License-Identifier: GPL-3.0-or-later
"""UV-сфера с экваториальной (equirectangular) UV-развёрткой (чистая топология, без bpy).

Для Луны (grant, 2026-12): икосфера не подходит — к ней нельзя
применить equirectangular-текстуру. Генерируем mesh вручную: сегментов × колец как у
примитива UV Sphere (128×64), радиус тот же, что у икосферы.

Соглашение развёртки (equirectangular, «как карта»):
    - полюсы (u произвольное) вдоль ±Z: +Z — северный полюс Луны (v = 1);
    - u = 0.5 — центр текстуры, смотрит на +X («видимая сторона» Луны,
      субземная точка); u растёт от 0 до 1 при долготе −180° → +180°;
    - восточная долгота (против часовой стрелки вокруг +Z при взгляде
      с +Z) уходит в +Y: при взгляде снаружи с +X (up = +Z) восток на
      экране справа — не зеркально;
    - шов u=0/u=1: вершины колонки дублируются (одна позиция, два UV),
      иначе UV-интерполяция «затянет» текстуру через шов.

Вершины: 2 полюса + (rings−1) × (segments+1) колец (шов продублирован).
Грани: 2 полярных веера треугольников + (rings−2) × segments квадов;
всего segments × rings (как у примитива). Нормали наружу (CCW снаружи).
"""

from __future__ import annotations

import math

#: стандарт Blender primitive_uv_sphere (решение grant)
UV_SPHERE_SEGMENTS = 128
UV_SPHERE_RINGS = 64


def uv_sphere_mesh(
    segments: int = UV_SPHERE_SEGMENTS,
    rings: int = UV_SPHERE_RINGS,
    radius: float = 1.0,
):
    """UV-сфера: (vertices, faces, face_uvs).

    :param segments: число сегментов по долготе (≥ 3).
    :param rings: число колец по широте, включая полярные (≥ 2).
    :param radius: радиус сферы.
    :return: vertices — список (x, y, z);
        faces — список кортежей индексов (треугольники/квады, CCW снаружи);
        face_uvs — список кортежей (u, v) по вершинам каждой грани.
    """
    if segments < 3:
        raise ValueError("segments должен быть ≥ 3")
    if rings < 2:
        raise ValueError("rings должен быть ≥ 2")
    if radius <= 0.0:
        raise ValueError("radius должен быть положительным")

    south_pole = 0
    north_pole = 1
    vertices = [(0.0, 0.0, -radius), (0.0, 0.0, radius)]
    # Кольца j = 1..rings−1 (полюса отдельные): широта от −90° до +90°
    for j in range(1, rings):
        phi = -math.pi / 2.0 + math.pi * j / rings  # широта
        cos_phi = math.cos(phi)
        sin_phi = math.sin(phi)
        for i in range(segments + 1):  # i = segments дублирует i = 0 (шов)
            lam = -math.pi + 2.0 * math.pi * i / segments  # долгота
            vertices.append((
                radius * cos_phi * math.cos(lam),
                radius * cos_phi * math.sin(lam),
                radius * sin_phi,
            ))

    def ring_index(j: int, i: int) -> int:
        """Индекс вершины кольца j (1..rings−1), сегмента i (0..segments)."""
        return 2 + (j - 1) * (segments + 1) + i

    faces: list[tuple[int, ...]] = []
    face_uvs: list[tuple[tuple[float, float], ...]] = []

    def uv(j: int, i: int) -> tuple[float, float]:
        return (i / segments, j / rings)

    # Южный полярный веер (треугольники, нормаль наружу — вниз)
    for i in range(segments):
        faces.append((south_pole, ring_index(1, i + 1), ring_index(1, i)))
        u_mid = (i + 0.5) / segments
        face_uvs.append(((u_mid, 0.0), uv(1, i + 1), uv(1, i)))

    # Квад-пояса между кольцами j и j+1 (j = 1..rings−2)
    for j in range(1, rings - 1):
        for i in range(segments):
            faces.append((
                ring_index(j, i),
                ring_index(j, i + 1),
                ring_index(j + 1, i + 1),
                ring_index(j + 1, i),
            ))
            face_uvs.append((uv(j, i), uv(j, i + 1), uv(j + 1, i + 1), uv(j, i)))

    # Северный полярный веер
    for i in range(segments):
        faces.append((north_pole, ring_index(rings - 1, i), ring_index(rings - 1, i + 1)))
        u_mid = (i + 0.5) / segments
        face_uvs.append(((u_mid, 1.0), uv(rings - 1, i), uv(rings - 1, i + 1)))

    return vertices, faces, face_uvs