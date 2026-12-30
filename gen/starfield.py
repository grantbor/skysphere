# SPDX-License-Identifier: GPL-3.0-or-later
"""Звёздное поле (этап 3b): mesh позиций BSC + GN-группа NSS_Stars.

Данные: data/stars/bsc.json (bundled, J2000). Позиции — горизонтальные
координаты для даты/времени и широты из настроек сцены
(astro.layout.celestial_to_position).

На вершинах mesh:
    vmag        — FLOAT-атрибут, магнитуда (для режима Magnitude);
    vertex group 'Main' — 1.0 для звёзд, входящих в соединения
                          созвездий (фильтр «Main Only» в GN);
    vertex group 'Size' — 0.5 для Main, 0.1 для остальных (вес в
                          режиме Uniform; пользователь может править
                          веса выборочно средствами Blender).
"""

from __future__ import annotations

import json
import os

import bpy

from ..astro.constellations import load_lines
from ..astro.layout import celestial_to_position
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_stars import build_star_node_group
from . import GENERATED_TAG

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BSC_PATH = os.path.join(_REPO_ROOT, "data", "stars", "bsc.json")

OBJECT_NAME = "NightSkyStars"

#: вес 'Size' для звёзд созвездий и фоновых звёзд (см. докстринг)
SIZE_WEIGHT_MAIN = 0.5
SIZE_WEIGHT_BG = 0.1


def _load_stars() -> list[dict]:
    with open(_BSC_PATH, encoding="utf-8") as fh:
        return json.load(fh)["stars"]


def build(context, settings) -> bpy.types.Object:
    """Построить объект звёздного поля и вернуть его."""
    stars = _load_stars()

    dt = parse_utc(settings.date_time_utc)
    lst = lst_degrees(julian_date(dt), settings.longitude)

    verts = [
        celestial_to_position(
            star["ra_deg"], star["dec_deg"], lst, settings.latitude,
            settings.sphere_radius,
        )
        for star in stars
    ]
    vmags = [float(star["vmag"]) for star in stars]

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata(verts, [], [])
    mesh.update()

    attr = mesh.attributes.new(name="vmag", type='FLOAT', domain='POINT')
    attr.data.foreach_set("value", vmags)

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    context.collection.objects.link(obj)

    # vertex groups: 'Main' (соединения созвездий) и 'Size' (вес в Uniform)
    main_hrs = {
        hr
        for group in load_lines().values()
        for poly in group
        for hr in poly
    }
    vg_main = obj.vertex_groups.new(name="Main")
    vg_size = obj.vertex_groups.new(name="Size")
    main_ids = []
    for i, star in enumerate(stars):
        if star["hr"] in main_hrs:
            main_ids.append(i)
            vg_size.add([i], SIZE_WEIGHT_MAIN, 'REPLACE')
        else:
            vg_size.add([i], SIZE_WEIGHT_BG, 'REPLACE')
    if main_ids:
        vg_main.add(main_ids, 1.0, 'REPLACE')

    group = build_star_node_group()
    from .materials import make_emission_material, set_group_material_default
    set_group_material_default(
        group, "Material", make_emission_material("Stars")
    )
    modifier = obj.modifiers.new(name="NSS_Stars", type='NODES')
    modifier.node_group = group
    return obj