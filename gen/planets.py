# SPDX-License-Identifier: GPL-3.0-or-later
"""Планеты (этап 4, bpy-слой): mesh позиций + GN-группа NSS_Planets.

Позиции — astro.planets.planet_positions_radec_deg (алгоритмы Шлитера,
верифицированы по JPL DE441, допуск 0.25°); координаты «на дату»
(equinox of date, epoch=None). Порядок вершин = порядок PLANETS
(mercury, venus, mars, jupiter, saturn, uranus, neptune).

Размер точек единый (вход Radius модификатора): видимые магнитуды
методика Шлитера не даёт — магнитудный режим отложен (нужны фазовая
функция и альбедо планет). Плутон и Ceres не включены: элементы Шлитера
их не покрывают (отдельная задача — элементы из JPL).
"""

from __future__ import annotations

import bpy

from ..astro.layout import celestial_to_position
from ..astro.planets import PLANETS, planet_positions_radec_deg
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_planets import build_planet_node_group
from . import GENERATED_TAG

OBJECT_NAME = "NightSkyPlanets"


def build(context, settings) -> bpy.types.Object:
    """Построить объект планет и вернуть его."""
    dt = parse_utc(settings.date_time_utc)
    jd = julian_date(dt)
    lst = lst_degrees(jd, settings.longitude)

    positions = planet_positions_radec_deg(jd)
    verts = [
        celestial_to_position(
            positions[name][0], positions[name][1], lst,
            settings.latitude, settings.sphere_radius,
        )
        for name in PLANETS
    ]

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata(verts, [], [])
    mesh.update()

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    context.collection.objects.link(obj)

    modifier = obj.modifiers.new(name="NSS_Planets", type='NODES')
    modifier.node_group = build_planet_node_group(settings.sphere_radius)
    return obj