# SPDX-License-Identifier: GPL-3.0-or-later
"""Линии созвездий (этап 3c): edges-only mesh + Wireframe-модификатор.

Данные: data/constellations/lines.json (стик-фигуры всех 88 созвездий,
HR-номера, CC0-1.0). Вершины — те же горизонтальные координаты, что и у
звёздного поля (astro.layout.celestial_to_position), поэтому линии
совпадают с Дисками звёзд при любой дате/времени и широте.

Толщина линий — доля радиуса сферы (Wireframe.thickness в метрах).
"""

from __future__ import annotations

import bpy

from ..astro.constellations import build_edge_mesh_data, load_lines
from ..astro.layout import celestial_to_position
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from . import GENERATED_TAG
from .starfield import _load_stars

OBJECT_NAME = "NightSkyConstellations"

#: толщина трубок как доля радиуса сферы
_LINE_THICKNESS_RATIO = 0.0015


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

    modifier = obj.modifiers.new(name="NSS_ConstLines", type='WIREFRAME')
    modifier.thickness = _LINE_THICKNESS_RATIO * settings.sphere_radius
    return obj