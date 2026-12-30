# SPDX-License-Identifier: GPL-3.0-or-later
"""Линии созвездий (этап 3c): edges mesh + GN-группа NSS_ConstLines.

Данные: data/constellations/lines.json (стик-фигуры всех 88 созвездий
stellarium modern_iau / IAU, ключи HR; вершины без HR — в extra_stars).
Вершины — те же горизонтальные координаты, что и у
звёздного поля (astro.layout.celestial_to_position), поэтому линии
совпадают с дисками звёзд при любой дате/времени и широте.

Точки-соединители строит GN-группа (nodes/nss_constlines): Mesh to Curve →
Curve to Points (шаг Gap) → инстансы икосфер радиуса Radius с настраиваемым
материалом. Дефолты Gap/Radius — доли радиуса сферы, редактируются в
модификаторе.
"""

from __future__ import annotations

import bpy

from ..astro.constellations import load_extra_stars, load_lines
from ..astro.layout import celestial_to_position, subdivide_arc
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_constlines import build_constline_node_group
from . import GENERATED_TAG
from .starfield import _load_stars

OBJECT_NAME = "NightSkyConstellations"

#: максимальный шаг разбивки дуг созвездий (градусы). Линии идут по
#: большим кругам сферы: без разбиения Mesh to Curve соединяет звёзды
#: прямыми хордами, и на длинных дугах (Пегас–Писцы 60–90°) линия
#: провисает внутрь сферы (на R=100 м прогиб хорды 90° ≈ 29 м).
#: Разбиение на сегменты ≤2° делает хорду неотличимой от дуги; Mesh to
#: Curve склеивает связанные рёбра в один сплайн, пунктир Curve to Points
#: идёт ровно по сфере.
SUBDIVIDE_ARC_DEG = 2.0


def _build_subdivided_edges(
    polylines: list[list[int]],
    hr_to_position: dict[int, tuple[float, float, float]],
    radius_m: float,
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    """Полилинии HR-номеров → вершины/рёбра mesh с дугами по большим кругам.

    Пропущенная звезда разрывает цепь (как build_edge_mesh_data); вершины
    дедуплицируются по координатам (звезда может входить в несколько фигур
    и в точки перегиба соседних сегментов).
    """
    verts: list[tuple[float, float, float]] = []
    edges: list[tuple[int, int]] = []
    index_by_key: dict[tuple[float, float, float], int] = {}

    def add_chain(chain: list[tuple[float, float, float]]) -> None:
        prev: int | None = None
        for pos in chain:
            key = tuple(round(c, 6) for c in pos)
            idx = index_by_key.get(key)
            if idx is None:
                idx = len(verts)
                index_by_key[key] = idx
                verts.append(pos)
            if prev is not None and idx != prev:
                edges.append((prev, idx))
            prev = idx

    for poly in polylines:
        chain: list[tuple[float, float, float]] = []
        for hr in poly:
            pos = hr_to_position.get(hr)
            if pos is None:  # разрыв: звезда отсутствует в модели
                if len(chain) >= 2:
                    add_chain(chain)
                chain = []
                continue
            if not chain:
                chain.append(pos)
                continue
            arc = subdivide_arc(chain[-1], pos, radius_m, SUBDIVIDE_ARC_DEG)
            if len(arc) >= 2:
                chain.extend(arc[1:])
            # len(arc) < 2: совпадающие звёзды подряд — точка уже в цепи
        if len(chain) >= 2:
            add_chain(chain)
    return verts, edges


def build(context, settings) -> bpy.types.Object:
    """Построить объект линий созвездий и вернуть его."""
    stars = _load_stars()

    dt = parse_utc(settings.date_time_utc)
    lst = lst_degrees(julian_date(dt), settings.longitude)

    hr_to_position = {
        star["hr"]: celestial_to_position(
            star["ra_deg"], star["dec_deg"], lst, settings.latitude,
            settings.sphere_radius,
        )
        for star in stars
    }

    # вершины фигур без HR (синтетические номера 9111+): координаты
    # лежат прямо в lines.json (extra_stars), каталог BSC их не содержит
    hr_to_position.update({
        int(hr_key): celestial_to_position(
            extra["ra_deg"], extra["dec_deg"], lst, settings.latitude,
            settings.sphere_radius,
        )
        for hr_key, extra in load_extra_stars().items()
    })

    polylines = [
        poly
        for group in load_lines().values()
        for poly in group
    ]
    verts, edges = _build_subdivided_edges(polylines, hr_to_position, settings.sphere_radius)

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata(verts, edges, [])
    mesh.update()

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    context.collection.objects.link(obj)

    group = build_constline_node_group(settings.sphere_radius)
    from .materials import make_emission_material, set_group_material_default
    set_group_material_default(
        group, "Material", make_emission_material("ConstLines")
    )
    modifier = obj.modifiers.new(name="NSS_ConstLines", type='NODES')
    modifier.node_group = group
    return obj