# SPDX-License-Identifier: GPL-3.0-or-later
"""Луна (bpy-слой): UV-сфера с текстурой и детерминированной ориентацией.

Рефактор (grant, 2026-12), заменил два решения предыдущей версии:

    геометрия   — UV-сфера 128×64 (astro/uv_sphere.uv_sphere_mesh, чистая
                  топология) вместо GN-икосферы: только у сферы есть
                  сферическая UV-развёртка под экваториальную текстуру.
                  Радиус тот же: угловой диаметр × chord × scale / 2.
                  Развёртка: центр текстуры (u = 0.5) смотрит на +X
                  («видимая сторона»), полюсы текстурные вдоль ±Z;
    ориентация — свой базис (astro/moon.moon_orientation_basis +
                  astro/orientation.look_basis) вместо Damped Track:
                  +X — из Луны в центр мира, +Z — на северный полюс
                  вращения Луны (спроецирован ⊥ взгляду). Констрейменты
                  трекинга давали неуправляемый доворот диска; поворот
                  диска («реальное наклонение Луны для выбранной точки»)
                  теперь физически корректен и обновляется в anim/;
    фаза        — шейдер NSS_Moon_Shader (nodes/nss_moon.py): яркость =
                  градиент от dot(object_coord, SunDir); SunDir — направление
                  на Солнце в локальной системе Луны, anim/ пересчитывает
                  его каждый кадр. Полная Луна = SunDir ≈ +X (Солнце за
                  спиной наблюдателя), новая = −X;
    текстура    — data/moon/Moon03.png (equirectangular), Mix(MULTIPLY)
                  с входом Color → Emission.Color; без файла — белый диск.

Позиция — astro.layout.celestial_to_position (RA/Dec Луны).
Грабли Blender 5.3 учтены: неоднозначные сокеты GN/шейдера — по ИНДЕКСУ
(VectorMath DOT_PRODUCT: inputs[0]/inputs[1]); интерфейс шейдера —
по уникальным именам.
"""

from __future__ import annotations

from pathlib import Path

import bpy
from mathutils import Matrix

from ..astro.layout import celestial_to_position
from ..astro.layers import chord_length_m, moon_angular_diameter_deg
from ..astro.moon import (
    moon_geocentric_state,
    moon_orientation_basis,
    sun_direction_object_frame,
)
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..astro.uv_sphere import UV_SPHERE_RINGS, UV_SPHERE_SEGMENTS, uv_sphere_mesh
from ..nodes.nss_moon import build_moon_shader_group
from . import GENERATED_TAG

OBJECT_NAME = "NightSkyMoon"
MATERIAL_NAME = "NSS_Moon"
SHADER_GROUP_NAME = "NSS_Moon_Shader"

#: имя узла шейдера в материале (anim ищет его для обновления SunDir)
SHADER_NODE_NAME = "MoonShader"

#: цвет диска-заглушки / множитель текстуры (дефолт grant)
MOON_COLOR = (1.0, 1.0, 1.0, 1.0)

#: каталог bundled-данных Луны и кандидаты текстуры (первый найденный)
MOON_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "moon"
MOON_TEXTURE_CANDIDATES = ("Moon03.png", "moon_equirect.png", "moon.jpg")


def basis_to_euler(basis) -> tuple[float, float, float]:
    """Базис (локальные оси в мировых координатах) → Euler для rotation_euler.

    Матрица с СТРОКАМИ = локальные оси — это world→local; object matrix
    (local→world) — её транспонирование (ортогональная → обратная =
    транспонированная).
    """
    x, y, z = basis
    return Matrix((x, y, z)).transposed().to_euler("XYZ")


def _load_moon_image():
    """Image-данные текстуры Луны из data/moon/ или None (белый диск).

    Дат blocks переиспользуются по имени (идемпотентная регенерация не
    плодит копии).
    """
    for fname in MOON_TEXTURE_CANDIDATES:
        path = MOON_DATA_DIR / fname
        if not path.is_file():
            continue
        existing = bpy.data.images.get(fname)
        if existing is not None:
            return existing
        image = bpy.data.images.load(str(path))
        image.name = fname
        return image
    print(
        f"⚠️ NightSkyMoon: текстура не найдена в {MOON_DATA_DIR} "
        f"(кандидаты: {', '.join(MOON_TEXTURE_CANDIDATES)}) — белый диск"
    )
    return None


def _build_moon_material(image, sun_dir) -> bpy.types.Material:
    """NSS_Moon: шейдер-группа Луны (текстура + фаза) → Output Surface.

    Имя начинается с MATERIAL_NAME_PREFIX (NSS_) — cleanup_generated
    удаляет материал по префиксу (Material не поддерживает ID-проперти
    в Blender 5.3).
    """
    shader_group = build_moon_shader_group(SHADER_GROUP_NAME, image=image)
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
    # начальное направление на Солнце вычислено при генерации; дальше
    # anim.update_moon пересчитывает его каждый кадр
    grp.inputs["SunDir"].default_value = sun_dir

    links.new(grp.outputs["Emission"], output.inputs["Surface"])
    return mat


def build(context, settings) -> bpy.types.Object:
    """Построить объект Луны и вернуть его."""
    dt = parse_utc(settings.date_time_utc)
    jd = julian_date(dt)
    lst = lst_degrees(jd, settings.longitude)

    state = moon_geocentric_state(jd)
    basis = moon_orientation_basis(
        state["ra_deg"], state["dec_deg"], lst, settings.latitude, jd
    )
    position = celestial_to_position(
        state["ra_deg"], state["dec_deg"], lst, settings.latitude,
        settings.sphere_radius,
    )

    ang_diam = moon_angular_diameter_deg(state["distance_re"])
    radius = chord_length_m(settings.sphere_radius, ang_diam) \
        * settings.moon_visual_scale / 2.0

    # Геометрия: UV-сфера с развёрткой под экваториальную текстуру
    vertices, faces, face_uvs = uv_sphere_mesh(
        UV_SPHERE_SEGMENTS, UV_SPHERE_RINGS, radius
    )
    mesh = bpy.data.meshes.new(OBJECT_NAME)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for polygon, uvs in zip(mesh.polygons, face_uvs):
        for loop_index, uv in zip(polygon.loop_indices, uvs):
            uv_layer.data[loop_index].uv = uv

    mesh.materials.append(
        _build_moon_material(
            _load_moon_image(),
            sun_direction_object_frame(jd, lst, settings.latitude, basis),
        )
    )

    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    obj[GENERATED_TAG] = True
    obj.location = position
    # Детерминированная ориентация (без констрейгентов): +X в центр мира,
    # +Z на северный полюс Луны — доворот диска физически корректен
    obj.rotation_euler = basis_to_euler(basis)
    context.collection.objects.link(obj)

    return obj
