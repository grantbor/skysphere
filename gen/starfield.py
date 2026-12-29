# SPDX-License-Identifier: GPL-3.0-or-later
"""Звёздное поле (этап 3b): mesh позиций BSC + GN-группа NSS_Stars.

Данные: data/stars/bsc.json (bundled, J2000). Позиции — горизонтальные
координаты для даты/времени и широты из настроек сцены
(astro.layout.celestial_to_position).

На вершинах mesh:
    vmag        — FLOAT-атрибут, магнитуда (для режима MAGNITUDE);
    vertex group 'weight' — все нули, заполняется weight paint
                           (для режима UNIFORM_PLUS).
"""

from __future__ import annotations

import json
import os

import bpy

from ..astro.layout import celestial_to_position
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_stars import build_star_node_group
from . import GENERATED_TAG

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BSC_PATH = os.path.join(_REPO_ROOT, "data", "stars", "bsc.json")

OBJECT_NAME = "NightSkyStars"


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
    obj.vertex_groups.new(name="weight")  # заполняется weight paint
    context.collection.objects.link(obj)

    tree = build_star_node_group(settings.star_size_mode)
    modifier = obj.modifiers.new(name="NSS_Stars", type='NODES')
    modifier.node_group = tree
    return obj