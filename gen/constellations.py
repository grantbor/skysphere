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

from ..astro.constellations import (
    build_edge_mesh_data,
    load_extra_stars,
    load_lines,
)
from ..astro.layout import celestial_to_position
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_constlines import build_constline_node_group
from . import GENERATED_TAG
from .starfield import _load_stars

OBJECT_NAME = "NightSkyConstellations"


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
    verts, edges = build_edge_mesh_data(polylines, hr_to_position)

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata(verts, edges, [])
    mesh.update()

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    context.collection.objects.link(obj)

    modifier = obj.modifiers.new(name="NSS_ConstLines", type='NODES')
    modifier.node_group = build_constline_node_group(settings.sphere_radius)
    return obj