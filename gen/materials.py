# SPDX-License-Identifier: GPL-3.0-or-later
"""Дефолтные эмиссионные материалы и привязка к входам GN-модификаторов.

Каждый слой получает собственный материал (нода Emission: цвет + сила).
Цвета и силы — от grant (2026-12),see DEFAULT_MATERIALS.

ВНИМАНИЕ (Blender 5.3): bpy.types.Material НЕ поддерживает ID-проперти
('id properties not supported for this type') — теги на материалы
ставиться не могут. Очистка при перестроении идёт по префиксу имени
(MATERIAL_NAME_PREFIX): cleanup_generated удаляет все материалы с
начинающимся с префикса. Пользовательские материалы с префиксом NSS_
будут удалены — не называй свои так.

set_group_material_default пишет значение по умолчанию в сокет ИНТЕРФЕЙСА
группы (item.default_value) — именно так в Blender 5.3. Вызывать ДО
создания модификатора: модификатор копирует дефолты интерфейса при
создании.

ВНИМАНИЕ (Blender 5.3, боевой фикс): запись входа модификатора через
модификатор-проперти (modifier[identifier] = value) НЕ работает
('id properties not supported for this type') — использовать только
дефолт сокета интерфейса. Для объектов с РАЗными материалами в одной
группе (планеты) строится отдельная нода-группа на объект.
"""

from __future__ import annotations

import bpy

from ..astro.palette import hex_to_rgb

MATERIAL_NAME_PREFIX = "NSS_"

#: слой -> (сила эмиссии, цвет "#RRGGBB[AA]")
DEFAULT_MATERIALS: dict[str, tuple[float, str]] = {
    "Sun": (10.0, "#FFFFE4FF"),
    "Stars": (2.0, "#FFFFFF"),
    "ConstLines": (1.0, "#7DC6FF"),
    "AsterLines": (1.0, "#7DC6FF"),
    "Ecliptic": (1.0, "#FFB38E"),
    "Horizon": (1.0, "#FFB38E"),
    "Mercury": (1.2, "#FFF4C9"),
    "Venus": (2.0, "#FFAF64"),
    "Mars": (1.5, "#FF1E2F"),
    "Jupiter": (2.0, "#FFCD87"),
    "Saturn": (1.8, "#FFCD87"),
    "Uranus": (1.0, "#93DBFF"),
    "Neptune": (1.0, "#3E9EFF"),
    "Meteors": (2.0, "#FFF2D9"),
    "MeteorOrbit": (1.0, "#FFB38E"),
}


def make_emission_material(key: str) -> bpy.types.Material:
    """Создать эмиссионный материал слоя по ключу из DEFAULT_MATERIALS."""
    strength, color_hex = DEFAULT_MATERIALS[key]
    mat = bpy.data.materials.new(MATERIAL_NAME_PREFIX + key)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    r, g, b = hex_to_rgb(color_hex)
    emission.inputs["Color"].default_value = (r, g, b, 1.0)
    emission.inputs["Strength"].default_value = strength
    mat.node_tree.links.new(emission.outputs[0], output.inputs["Surface"])
    return mat


def set_group_material_default(node_group, socket_name: str, material) -> bool:
    """Установить дефолт входного сокета интерфейса нод-группы.

    Вызывать до создания GN-модификатора — модификатор копирует дефолты
    интерфейса при создании (Blender 5.3: запись через modifier[identifier]
    не поддерживается).

    :return: True если сокет найден и установлен.
    """
    for item in node_group.interface.items_tree:
        if (item.item_type == 'SOCKET' and item.in_out == 'INPUT'
                and item.name == socket_name):
            item.default_value = material
            return True
    return False