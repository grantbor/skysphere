# SPDX-License-Identifier: GPL-3.0-or-later
"""Астеризмы (этап 3f, bpy-слой): edges mesh + GN-группа NSS_AsterLines.

Данные: data/asterisms/*.json (bundled, редактируются пользователем;
astro.asterisms.load_asterisms). Топология — отрезки между HR-звёздами
каталога BSC; вершины — те же горизонтальные координаты, что и у
звёздного поля и созвездий (astro.layout.celestial_to_position).

Дуги разбиваются по большим кругам тем же _build_subdivided_edges,
что и созвездия (шаг 2°) — линии не провисают хордами внутрь сферы.
Каждый астеризм — отдельный объект NightSkyAsterism_<slug> со своим
модификатором NSS_AsterLines (Thickness/Material настраиваются в
панели модификатора; нод-группа общая).

Звёзды, отсутствующие в bsc.json, разрывают цепочку (как в созвездиях).
"""

from __future__ import annotations

import bpy

from ..astro.asterisms import load_asterisms
from ..astro.layout import celestial_to_position
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_astelines import build_asterline_node_group
from . import GENERATED_TAG
from .constellations import _build_subdivided_edges
from .starfield import _load_stars

OBJECT_NAME_PREFIX = "NightSkyAsterism_"

#: имя коллекции, в которую складываются все астеризмы (решение grant)
COLLECTION_NAME = "Asterisms"


def _get_asterisms_collection(context) -> bpy.types.Collection:
    """Коллекция 'Asterisms' в сцене: создать при отсутствии, иначе взять."""
    coll = bpy.data.collections.get(COLLECTION_NAME)
    if coll is None:
        coll = bpy.data.collections.new(COLLECTION_NAME)
        context.scene.collection.children.link(coll)
    return coll


def build(context, settings) -> list[bpy.types.Object]:
    """Построить объекты всех астеризмов и вернуть список."""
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

    node_group = build_asterline_node_group(settings.sphere_radius)
    from .materials import make_emission_material, set_group_material_default
    set_group_material_default(
        node_group, "Material", make_emission_material("AsterLines")
    )
    collection = _get_asterisms_collection(context)

    objects: list[bpy.types.Object] = []
    for slug, asterism in sorted(load_asterisms().items()):
        polylines = [list(seg) for seg in asterism["segments"]]
        verts, edges = _build_subdivided_edges(
            polylines, hr_to_position, settings.sphere_radius
        )
        if len(edges) < 2:
            # все звёзды сегментов отсутствуют в каталоге — пропускаем
            continue

        name = f"{OBJECT_NAME_PREFIX}{slug}"
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, edges, [])
        mesh.update()

        obj = bpy.data.objects.new(name, mesh)
        obj[GENERATED_TAG] = True
        collection.objects.link(obj)

        modifier = obj.modifiers.new(name="NSS_AsterLines", type='NODES')
        modifier.node_group = node_group
        objects.append(obj)
    return objects