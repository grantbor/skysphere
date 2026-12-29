# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_Stars — звёздное поле (этап 3b, генерируется кодом).

Дерево: вершины mesh (позиции звёзд) → Instance on Points (иккосфера
радиуса 1) → Scale = радиус диска звезды в зависимости от режима:

    MAGNITUDE    — Map Range по атрибуту вершины 'vmag'
                   (M Faint → R Min, M Bright → R Max, clamp);
    UNIFORM      — константа 'R Uniform';
    UNIFORM_PLUS — 'R Uniform' + weight · 'Boost', где weight — vertex
                   group 'weight' (стандартный weight paint; группа
                   создаётся генератором со всеми нулями).

Режим выбирается при построении дерева (Python перестраивает группу при
смене режима в настройках); все числовые параметры вынесены в выходы
Group Input и редактируются в панели модификатора.
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Stars"

MODE_MAGNITUDE = "MAGNITUDE"
MODE_UNIFORM = "UNIFORM"
MODE_UNIFORM_PLUS = "UNIFORM_PLUS"


def _float_input(tree, name: str, default: float, minimum: float | None = None):
    socket = tree.interface.new_socket(
        name=name, in_out='INPUT', socket_type='NodeSocketFloat'
    )
    socket.default_value = default
    if minimum is not None:
        socket.min_value = minimum
    return socket


def build_star_node_group(mode: str) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_Stars для заданного режима размера."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    _float_input(tree, "R Min", 0.03, 0.0)
    _float_input(tree, "R Max", 0.15, 0.0)
    _float_input(tree, "R Uniform", 0.06, 0.0)
    _float_input(tree, "Boost", 0.24, 0.0)
    _float_input(tree, "M Bright", -1.5)
    _float_input(tree, "M Faint", 6.5)

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-900, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (500, 0)

    ico = nodes.new('GeometryNodeMeshIcoSphere')
    ico.location = (-300, -300)
    ico.inputs['Subdivisions'].default_value = 1
    ico.inputs['Radius'].default_value = 1.0

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (100, 0)
    links.new(group_in.outputs['Geometry'], inst.inputs['Points'])
    links.new(ico.outputs['Mesh'], inst.inputs['Instance'])
    links.new(inst.outputs['Instances'], group_out.inputs['Geometry'])

    # --- поле радиуса диска ---
    if mode == MODE_MAGNITUDE:
        attr = nodes.new('GeometryNodeInputNamedAttribute')
        attr.location = (-700, 250)
        attr.data_type = 'FLOAT'
        attr.inputs['Name'].default_value = "vmag"
        map_range = nodes.new('ShaderNodeMapRange')
        map_range.location = (-500, 250)
        map_range.clamp = True
        links.new(attr.outputs['Attribute'], map_range.inputs['Value'])
        links.new(group_in.outputs['M Faint'], map_range.inputs['From Min'])
        links.new(group_in.outputs['M Bright'], map_range.inputs['From Max'])
        links.new(group_in.outputs['R Min'], map_range.inputs['To Min'])
        links.new(group_in.outputs['R Max'], map_range.inputs['To Max'])
        radius = map_range.outputs['Result']
    elif mode == MODE_UNIFORM:
        radius = group_in.outputs['R Uniform']
    elif mode == MODE_UNIFORM_PLUS:
        attr = nodes.new('GeometryNodeInputNamedAttribute')
        attr.location = (-700, 250)
        attr.data_type = 'FLOAT'
        attr.inputs['Name'].default_value = "weight"
        math_node = nodes.new('ShaderNodeMath')
        math_node.location = (-500, 250)
        math_node.operation = 'MULTIPLY_ADD'
        # weight · Boost + R Uniform
        links.new(attr.outputs['Attribute'], math_node.inputs[0])
        links.new(group_in.outputs['Boost'], math_node.inputs[1])
        links.new(group_in.outputs['R Uniform'], math_node.inputs[2])
        radius = math_node.outputs['Value']
    else:
        raise ValueError(f"неизвестный режим размера звёзд: {mode!r}")

    links.new(radius, inst.inputs['Scale'])
    return tree