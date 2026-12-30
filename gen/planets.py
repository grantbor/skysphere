# SPDX-License-Identifier: GPL-3.0-or-later
"""Планеты (этап 4, bpy-слой): по объекту на планету + коллекция Planets.

Каждая планета — отдельный объект NightSkyPlanet_<name> (одновершинный
mesh в локальном начале координат, позиция — в location объекта: хэндлер
anim/ просто перемещает объект, не трогая mesh). Объекты лежат в
коллекции "Planets"; у каждой планеты свой эмиссионный материал
(DEFAULT_MATERIALS в gen/materials.py).

Позиции — astro.planets.planet_positions_radec_deg (алгоритмы Шлитера,
верифицированы по JPL DE441, допуск 0.25°); координаты «на дату»
(epoch=None).
"""

from __future__ import annotations

import bpy

from ..astro.layout import celestial_to_position
from ..astro.planets import PLANETS, planet_positions_radec_deg
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_planets import build_planet_node_group
from . import GENERATED_TAG
from .materials import make_emission_material, set_group_material_default

OBJECT_NAME_PREFIX = "NightSkyPlanet_"

#: имя коллекции, в которой живут все планеты (решение grant)
COLLECTION_NAME = "Planets"


def _get_planets_collection(context) -> bpy.types.Collection:
    """Коллекция 'Planets' в сцене: создать при отсутствии, иначе взять."""
    coll = bpy.data.collections.get(COLLECTION_NAME)
    if coll is None:
        coll = bpy.data.collections.new(COLLECTION_NAME)
        context.scene.collection.children.link(coll)
    return coll


def build(context, settings) -> list[bpy.types.Object]:
    """Построить объекты всех планет и вернуть список."""
    dt = parse_utc(settings.date_time_utc)
    jd = julian_date(dt)
    lst = lst_degrees(jd, settings.longitude)

    positions = planet_positions_radec_deg(jd)

    collection = _get_planets_collection(context)

    objects: list[bpy.types.Object] = []
    for name in PLANETS:
        ra, dec = positions[name]
        x, y, z = celestial_to_position(
            ra, dec, lst, settings.latitude, settings.sphere_radius
        )

        # отдельная нода-группа на планету: у каждой свой материал-дефолт
        group = build_planet_node_group(
            settings.sphere_radius, f"NSS_Planets_{name}"
        )
        set_group_material_default(
            group, "Material", make_emission_material(name.capitalize())
        )

        mesh = bpy.data.meshes.new(f"{OBJECT_NAME_PREFIX}{name}")
        mesh.from_pydata([(0.0, 0.0, 0.0)], [], [])
        mesh.update()

        obj = bpy.data.objects.new(f"{OBJECT_NAME_PREFIX}{name}", mesh)
        obj[GENERATED_TAG] = True
        obj.location = (x, y, z)
        collection.objects.link(obj)

        modifier = obj.modifiers.new(name="NSS_Planets", type='NODES')
        modifier.node_group = group
        objects.append(obj)
    return objects