# SPDX-License-Identifier: GPL-3.0-or-later
"""Луна (bpy-слой): сфера с плавной фазой (дизайн grant, 2026-06).

Заменил кроссфейд 28 спрайтов (dva плана: «двойной терминатор» на
промежуточных фазах был виден всю месячную анимацию). Теперь:

    геометрия   — одновершинный mesh + GN-икосфера (паттерн планет,
                  nodes/nss_planets.build_planet_node_group); радиус —
                  угловой диаметр × chord × moon_visual_scale / 2;
    ориентация  — Damped Track-констрейгент: локальный +X в камеру
                  (scene.camera); констрейгент задаёт ориентацию,
                  rotation_euler объекта не используется;
    фаза        — шейдер-группа NSS_Moon_Shader (nodes/nss_moon.py,
                  дизайн grant moon-01.py): линейный градиент в
                  координатах объекта; вход Rotation поворачивает
                  градиент (0° — полная Луна, 180° — новая).
                  anim.update_moon обновляет Rotation каждый кадр:
                  θ = 180° − φ (astro.moon.moon_phase_rotation_deg);
    текстура    — позже (вход Color шейдера, по умолчанию белый).

Позиция — astro.layout.celestial_to_position (RA/Dec Луны).

Грабли Blender 5.3 учтены: дефолт сокета Material у GN-группы ставится
ДО создания модификатора (set_group_material_default); интерфейсные
сокеты шейдера — по уникальным именам.
"""

from __future__ import annotations

import math

import bpy

from ..astro.layout import celestial_to_position
from ..astro.layers import chord_length_m, moon_angular_diameter_deg
from ..astro.moon import (
    moon_geocentric_state,
    moon_phase_angle_deg,
    moon_phase_rotation_deg,
)
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_moon import build_moon_shader_group
from ..nodes.nss_planets import build_planet_node_group
from . import GENERATED_TAG
from .materials import set_group_material_default

OBJECT_NAME = "NightSkyMoon"
MATERIAL_NAME = "NSS_Moon"
SHADER_GROUP_NAME = "NSS_Moon_Shader"
GN_GROUP_NAME = "NSS_Moon_Sphere"

#: имя узла шейдера в материале (anim ищет его для обновления Rotation)
SHADER_NODE_NAME = "MoonShader"

#: цвет светящегося диска (пока без текстуры — белый, дефолт grant)
MOON_COLOR = (1.0, 1.0, 1.0, 1.0)

#: имя Damped Track-констрейгента (объект удаляется целиком — по имени не нужен)
TRACK_CONSTRAINT_NAME = "MoonTrackCamera"


def _build_moon_material(phase_deg: float) -> bpy.types.Material:
    """NSS_Moon: шейдер-группа Луны -> Output Surface.

    Имя начинается с MATERIAL_NAME_PREFIX (NSS_) — cleanup_generated
    удаляет материал по префиксу (Material не поддерживает ID-проперти
    в Blender 5.3).
    """
    shader_group = build_moon_shader_group(SHADER_GROUP_NAME)
    mat = bpy.data.materials.new(MATERIAL_NAME)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (300, 0)
    grp = nodes.new("ShaderNodeGroup")
    grp.node_tree = shader_group
    grp.name = SHADER_NODE_NAME
    grp.location = (0, 0)
    grp.inputs["Color"].default_value = MOON_COLOR
    # начальная фаза; дальше Rotation обновляется каждый кадр в anim
    grp.inputs["Rotation"].default_value = (
        0.0, 0.0, math.radians(moon_phase_rotation_deg(phase_deg)))

    links.new(grp.outputs["Emission"], output.inputs["Surface"])
    return mat


def build(context, settings) -> bpy.types.Object:
    """Построить объект Луны и вернуть его."""
    dt = parse_utc(settings.date_time_utc)
    jd = julian_date(dt)
    lst = lst_degrees(jd, settings.longitude)

    state = moon_geocentric_state(jd)
    phase = moon_phase_angle_deg(jd)

    position = celestial_to_position(
        state["ra_deg"], state["dec_deg"], lst, settings.latitude,
        settings.sphere_radius,
    )

    ang_diam = moon_angular_diameter_deg(state["distance_re"])
    radius = chord_length_m(settings.sphere_radius, ang_diam) \
        * settings.moon_visual_scale / 2.0

    # GN-икосфера (паттерн планет) + дефолт сокета Material до модификатора
    group = build_planet_node_group(
        settings.sphere_radius, GN_GROUP_NAME, radius_m=radius)
    set_group_material_default(group, "Material", _build_moon_material(phase))

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata([(0.0, 0.0, 0.0)], [], [])
    mesh.update()

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    obj.location = position
    context.collection.objects.link(obj)

    modifier = obj.modifiers.new(name=GN_GROUP_NAME, type='NODES')
    modifier.node_group = group

    # локальный +X в камеру: видимое полушарие x > 0, фаза синтезируется
    # поворотом градиента в шейдере (не освещением сцены)
    camera = context.scene.camera
    if camera is not None:
        track = obj.constraints.new('DAMPED_TRACK')
        track.name = TRACK_CONSTRAINT_NAME
        track.track_axis = 'TRACK_X'
        track.target = camera
    else:
        print("⚠️ NightSkyMoon: в сцене нет камеры — констрейгент "
              "Damped Track не создан")

    return obj