# SPDX-License-Identifier: GPL-3.0-or-later
"""Луна-billboard (этап 3e, bpy-слой).

Плоский quad на позиции Луны со спрайтом текущей фазы:
    position — astro.layout.celestial_to_position (RA/Dec Луны);
    фаза     — astro.moon.phase_sprite_filename (элонгация, набор
               data/moon/phase_01..28.png, 1-based);
    ориентация — astro.layers.billboard_basis: нормаль в центр сферы
               (камера), ось +X спрайта (освещённый лимб) — на Солнце
               в касательной плоскости. Параллактический угол со
               знаком-TODO не нужен: направление на Солнце уже несёт
               всю информацию о roll;
    размер   — угловой диаметр 2·asin(1/d) × chord × moon_visual_scale.

Материал: Emission (цвет спрайта, сила 1 — Луна светится сама, от
освещения сцены не зависит) + Transparent BSDF через Mix Shader по
alpha спрайта. surface_render_method='BLENDED' (EEVEE Next, 4.2+/5.x)
с fallback на 'BLEND' (legacy EEVEE).

Грабли Blender 5.3 учтены: у создания нод/сокетов используются
индексы outputs[0] там, где socket однозначен; enum-значения короче
префиксов из старого API.
"""

from __future__ import annotations

import os

import bpy
from mathutils import Matrix

from ..astro.layers import (
    billboard_basis,
    chord_length_m,
    moon_angular_diameter_deg,
)
from ..astro.layout import celestial_to_position
from ..astro.moon import (
    moon_geocentric_state,
    moon_phase_angle_deg,
    phase_sprite_filename,
)
from ..astro.planets import sun_geocentric_radec_deg
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from . import GENERATED_TAG

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MOON_DATA_DIR = os.path.join(_REPO_ROOT, "data", "moon")

OBJECT_NAME = "NightSkyMoon"
MATERIAL_NAME = "NSS_Moon"


def _build_material(image_path: str) -> bpy.types.Material:
    """Материал спрайта: Emission + Transparent по alpha.

    Имя начинается с MATERIAL_NAME_PREFIX (NSS_) — cleanup_generated
    удаляет материал по префиксу (Material не поддерживает ID-проперти
    в Blender 5.3).
    """
    mat = bpy.data.materials.new(MATERIAL_NAME)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (400, 0)
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (200, 0)
    emission = nodes.new("ShaderNodeEmission")
    emission.location = (0, 100)
    emission.inputs["Strength"].default_value = 1.0
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    transparent.location = (0, -100)
    texture = nodes.new("ShaderNodeTexImage")
    texture.location = (-300, 0)
    texture.image = bpy.data.images.load(image_path, check_existing=True)

    links.new(texture.outputs["Color"], emission.inputs["Color"])
    links.new(texture.outputs["Alpha"], mix.inputs["Fac"])
    links.new(transparent.outputs[0], mix.inputs[1])
    links.new(emission.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs["Surface"])

    # Прозрачность: EEVEE Next (4.2+/5.x) — 'BLENDED', legacy — 'BLEND'.
    try:
        mat.surface_render_method = 'BLENDED'
    except TypeError:
        try:
            mat.surface_render_method = 'BLEND'
        except TypeError:
            pass  # Cycles-only сценарий: render method нет — ок
    return mat


def build(context, settings) -> bpy.types.Object:
    """Построить объект Луны и вернуть его."""
    dt = parse_utc(settings.date_time_utc)
    jd = julian_date(dt)
    lst = lst_degrees(jd, settings.longitude)

    state = moon_geocentric_state(jd)
    phase = moon_phase_angle_deg(jd)
    sprite_name = phase_sprite_filename(phase)
    image_path = os.path.join(_MOON_DATA_DIR, sprite_name)
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"нет спрайта фазы Луны: {image_path}")

    position = celestial_to_position(
        state["ra_deg"], state["dec_deg"], lst, settings.latitude,
        settings.sphere_radius,
    )
    sun_ra, sun_dec = sun_geocentric_radec_deg(jd)
    sun_dir = celestial_to_position(
        sun_ra, sun_dec, lst, settings.latitude, 1.0
    )

    ang_diam = moon_angular_diameter_deg(state["distance_re"])
    size = chord_length_m(settings.sphere_radius, ang_diam) \
        * settings.moon_visual_scale
    half = size / 2.0

    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata(
        [(-half, -half, 0.0), (half, -half, 0.0),
         (half, half, 0.0), (-half, half, 0.0)],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.update()
    # UV: (0,0) — левый нижний угол изображения (стандарт Blender),
    # правый край изображения = локальный +X = освещённый лимб.
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    for loop in mesh.loops:
        uv_layer.data[loop.index].uv = uvs[loop.vertex_index]

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    context.collection.objects.link(obj)

    x_axis, y_axis, z_axis = billboard_basis(
        position, sun_dir, waning=(phase > 180.0)
    )
    # Матрица поворота: столбцы — оси базиса (строки в конструкторе).
    rot = Matrix((
        (x_axis[0], y_axis[0], z_axis[0]),
        (x_axis[1], y_axis[1], z_axis[1]),
        (x_axis[2], y_axis[2], z_axis[2]),
    ))
    obj.rotation_euler = rot.to_euler()
    obj.location = position

    mesh.materials.append(_build_material(image_path))
    return obj