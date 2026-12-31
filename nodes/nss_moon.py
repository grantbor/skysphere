# SPDX-License-Identifier: GPL-3.0-or-later
"""Шейдер-нода-группа NSS_Moon_Shader — фаза + текстура Луны.

Рефактор (grant, 2026-12): заменил трюк «Mapping + поворот градиента
вокруг Z» на физически точный расчёт — фаза определяется положением
Солнца относительно Луны:

    TexCoord.Object -> VectorMath DOT_PRODUCT(object_coord, SunDir)
        -> ColorRamp(0=чёрный .. TERMINATOR_SOFTNESS=белый)
        -> Emission.Strength
    [Image Texture (equirectangular, по UV)] -> Mix(MULTIPLY, factor=1)
        c входом Color -> Emission.Color
    Group Output.Emission

SunDir — направление на Солнце В ЛОКАЛЬНОЙ СИСТЕМЕ Луны (единичный
вектор; gen/sun_direction_object_frame + anim.update_moon пересчитывают
его каждый кадр). Смысл: видимая сторона освещена полностью, когда
Солнце за спиной наблюдателя (SunDir ≈ +X — «0° разворота» из дизайна
moon-01); новая Луна — SunDir ≈ −X; терминатор — большой круг ⊥ SunDir.
Яркость = dot(p, ŝ): p — координаты точки в метрах (объект), поэтому
TERMINATOR_SOFTNESS сохраняет тот же смысл (метрическая ширина полосы),
что и у старого градиента.

Текстура: image передаётся в build (data/moon/Moon03.png); без image
Mix отсутствует — Emission.Color = вход Color (белый диск-заглушка).

Грабли Blender 5.3: у VectorMath DOT_PRODUCT два однотипных входа
«Vector» — берём по ИНДЕКСУ (inputs[0]/inputs[1]); у ShaderNodeMix
(A/B RGBA) индексы 6/7 (дизайн grant, moon_Material_01.py); сокеты
интерфейса — по уникальным именам.
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Moon_Shader"

#: ширина мягкого терминатора в метрах координат объекта (grant, moon-01.py)
TERMINATOR_SOFTNESS = 0.06438066065311432


def build_moon_shader_group(
    name: str = GROUP_NAME, image: bpy.types.Image | None = None
) -> bpy.types.NodeTree:
    """Построить шейдер-группу Луны.

    :param image: equirectangular-текстура Луны (или None — белый диск).
    Входы: SunDir (вектор), Color (цвет). Выход: Emission (шейдер).
    """
    tree = bpy.data.node_groups.new(type='ShaderNodeTree', name=name)

    out = tree.interface.new_socket(
        name="Emission", in_out='OUTPUT', socket_type='NodeSocketShader')
    sun_dir = tree.interface.new_socket(
        name="SunDir", in_out='INPUT', socket_type='NodeSocketVector')
    sun_dir.default_value = (1.0, 0.0, 0.0)
    sun_dir.description = (
        "Направление на Солнце в локальной системе Луны (единичный вектор)"
    )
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
    coord.location = (-600, -40)
    # DOT_PRODUCT: два входа «Vector» — по индексу (грабли 5.3)
    dot = nodes.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    dot.location = (-380, 0)
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'LINEAR'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = TERMINATOR_SOFTNESS
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    ramp.location = (-160, 60)
    emission = nodes.new('ShaderNodeEmission')
    emission.location = (402, 270)

    links.new(coord.outputs['Object'], dot.inputs[0])
    links.new(group_in.outputs['SunDir'], dot.inputs[1])
    links.new(dot.outputs['Value'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], emission.inputs['Strength'])
    links.new(emission.outputs['Emission'], group_out.inputs['Emission'])

    if image is not None:
        tex = nodes.new('ShaderNodeTexImage')
        tex.location = (-380, 330)
        tex.image = image
        tex.extension = 'REPEAT'
        tex.interpolation = 'Linear'
        # Mix(MULTIPLY, factor=1): Color × текстура → Emission.Color
        # (индексы 6/7 = A/B при data_type='RGBA' — дизайн grant)
        mix = nodes.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.blend_type = 'MULTIPLY'
        mix.factor_mode = 'UNIFORM'
        mix.location = (-60, 330)
        mix.inputs[0].default_value = 1.0
        links.new(tex.outputs['Color'], mix.inputs[7])
        links.new(group_in.outputs['Color'], mix.inputs[6])
        links.new(mix.outputs[2], emission.inputs['Color'])
    else:
        links.new(group_in.outputs['Color'], emission.inputs['Color'])

    return tree