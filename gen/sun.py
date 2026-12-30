# SPDX-License-Identifier: GPL-3.0-or-later
"""Солнце (bpy-слой): эмиссионная икосфера реального угального размера.

В отличие от Луны — не биллборд: икосфера одинаково выглядит с любых
ракурсов, базис ориентации не нужен. Угловой диаметр θ = 2·atan(R☉/d)
(astro.layers.sun_angular_diameter_deg); расстояние Земля–Солнце d —
из astro.planets.sun_geocentric_state (кеплерова орбита, а.е.).
Физический радиус = chord(θ)/2 × sun_visual_scale.

Объект NightSkySun живёт в коллекции "Planets" и помечается тегом
nightsky_generated; хэндлер anim/ обновляет только позицию (ориентация
сферы не важна). GN-группа — та же, что у планет (NSS_Planets_Sun,
Ico Subdivisions по умолчанию 3).
"""

from __future__ import annotations

import bpy

from ..astro.layers import chord_length_m, sun_angular_diameter_deg
from ..astro.layout import celestial_to_position
from ..astro.planets import sun_geocentric_state
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_planets import build_planet_node_group
from . import GENERATED_TAG
from .materials import make_emission_material, set_group_material_default
from .planets import _get_planets_collection

OBJECT_NAME = "NightSkySun"
GROUP_NAME = "NSS_Planets_Sun"


def build(context, settings) -> bpy.types.Object:
    """Построить объект Солнца и вернуть его."""
    dt = parse_utc(settings.date_time_utc)
    jd = julian_date(dt)
    lst = lst_degrees(jd, settings.longitude)

    state = sun_geocentric_state(jd)
    x, y, z = celestial_to_position(
        state["ra_deg"], state["dec_deg"], lst,
        settings.latitude, settings.sphere_radius,
    )

    ang_diam = sun_angular_diameter_deg(state["distance_au"])
    radius_m = (
        chord_length_m(settings.sphere_radius, ang_diam) / 2.0
        * settings.sun_visual_scale
    )

    # отдельная нода-группа: свой материал-дефолт (как у планет)
    group = build_planet_node_group(
        settings.sphere_radius, GROUP_NAME, radius_m=radius_m
    )
    set_group_material_default(
        group, "Material", make_emission_material("Sun")
    )

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata([(0.0, 0.0, 0.0)], [], [])
    mesh.update()

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    obj.location = (x, y, z)
    _get_planets_collection(context).objects.link(obj)

    modifier = obj.modifiers.new(name="NSS_Planets", type='NODES')
    modifier.node_group = group
    return obj