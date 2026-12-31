# SPDX-License-Identifier: GPL-3.0-or-later
"""Шейдер-нода-группа NSS_Moon_Shader — плавная фаза Луны.

Дизайн grant (moon-01.py, 2026-06): градиент в координатах объекта,
поворотом через вход Rotation синтезируется фаза:

    TexCoord.Object -> Mapping(Point, Rotation) -> Gradient(LINEAR, ось X)
        -> ColorRamp(0=чёрный .. 0.064=белый) -> Emission.Strength
    Group Input.Color -> Emission.Color -> Group Output.Emission

Объект Луны отслеживается по камере Damped Track-констрейнтом
(локальный +X в камеру), поэтому видимое полушарие — x > 0: при Rotation = 0° градиент
вдоль +X — полная Луна; поворот вокруг Z на 180° разворачивает градиент
в −X — новая Луна; 90° — половина диска (терминатор — прямая).
anim.update_moon обновляет Rotation каждый кадр: θ = 180° − φ
(φ — элонгация, astro.moon.moon_phase_rotation_deg).

Текстура поверхности — позже (вход Color, по умолчанию белый).

Грабли Blender 5.3: сокеты Mapping/Gradient/Emission имеют уникальные
имена — берём по имени; у ColorRamp элементы по индексу.
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Moon_Shader"

#: ширина мягкого терминатора в координатах объекта (grant, moon-01.py)
TERMINATOR_SOFTNESS = 0.06438066065311432


def build_moon_shader_group(name: str = GROUP_NAME) -> bpy.types.NodeTree:
    """Построить шейдер-группу Луны (входы Rotation, Color; выход Emission)."""
    tree = bpy.data.node_groups.new(type='ShaderNodeTree', name=name)

    out = tree.interface.new_socket(
        name="Emission", in_out='OUTPUT', socket_type='NodeSocketShader')
    rot = tree.interface.new_socket(
        name="Rotation", in_out='INPUT', socket_type='NodeSocketVector')
    rot.subtype = 'EULER'
    rot.default_value = (0.0, 0.0, 0.0)
    col = tree.interface.new_socket(
        name="Color", in_out='INPUT', socket_type='NodeSocketColor')
    col.default_value = (1.0, 1.0, 1.0, 1.0)

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-790, 130)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (820, 60)
    group_out.is_active_output = True

    coord = nodes.new('ShaderNodeTexCoord')
    coord.location = (-600, 40)
    mapping = nodes.new('ShaderNodeMapping')
    mapping.vector_type = 'POINT'
    mapping.location = (-407, 20)
    gradient = nodes.new('ShaderNodeTexGradient')
    gradient.gradient_type = 'LINEAR'
    gradient.location = (-37, 50)
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'LINEAR'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = TERMINATOR_SOFTNESS
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    ramp.location = (123, 82)
    emission = nodes.new('ShaderNodeEmission')
    emission.location = (402, 270)

    links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    links.new(group_in.outputs['Rotation'], mapping.inputs['Rotation'])
    links.new(mapping.outputs['Vector'], gradient.inputs['Vector'])
    links.new(gradient.outputs['Color'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], emission.inputs['Strength'])
    links.new(group_in.outputs['Color'], emission.inputs['Color'])
    links.new(emission.outputs['Emission'], group_out.inputs['Emission'])
    return tree