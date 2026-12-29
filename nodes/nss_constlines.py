# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_ConstLines — пунктирные линии созвездий (этап 3c).

Дерево:

    edges mesh → Mesh to Curve → Curve to Points (шаг = Dash + Gap)
                                          │            │
                      Curve Line (0→DashLength, по +Z)│
                      Curve Circle (радиус Dash)      │
                      Curve to Mesh (Fill Caps) ──────┤
                                          └→ Instance on Points
                       Rotation ← Align Euler to Vector (Z ← Tangent)

Штрих — короткий цилиндр, начинающийся в точке points и идущий вдоль
касательной кривой; шаг сэмплирования = длина штриха + зазор, поэтому
получается классический пунктир.

Все параметры вынесены в выходы Group Input и редактируются в панели
модификатора; генератор задаёт дефолты как доли радиуса сферы.
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_ConstLines"

#: дефолты как доли радиуса сферы
DASH_RADIUS_RATIO = 0.0005
DASH_LENGTH_RATIO = 0.008
GAP_LENGTH_RATIO = 0.008


def _float_input(tree, name: str, default: float, minimum: float = 0.0):
    socket = tree.interface.new_socket(
        name=name, in_out='INPUT', socket_type='NodeSocketFloat'
    )
    socket.default_value = default
    socket.min_value = minimum
    return socket


def build_constline_node_group(sphere_radius: float) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_ConstLines для заданного радиуса сферы."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    _float_input(tree, "Dash Radius", DASH_RADIUS_RATIO * sphere_radius)
    _float_input(tree, "Dash Length", DASH_LENGTH_RATIO * sphere_radius)
    _float_input(tree, "Gap Length", GAP_LENGTH_RATIO * sphere_radius)

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-1200, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (700, 0)

    # edges → кривые. Выходной сокет у Mesh to Curve единственный —
    # берём по индексу: его имя ('Curves'/'Curve') менялось между версиями
    m2c = nodes.new('GeometryNodeMeshToCurve')
    m2c.location = (-1000, 0)
    links.new(group_in.outputs['Geometry'], m2c.inputs['Mesh'])

    # шаг пунктира = Dash + Gap
    step = nodes.new('ShaderNodeMath')
    step.location = (-1000, -250)
    step.operation = 'ADD'
    links.new(group_in.outputs['Dash Length'], step.inputs[0])
    links.new(group_in.outputs['Gap Length'], step.inputs[1])

    c2p = nodes.new('GeometryNodeCurveToPoints')
    c2p.location = (-800, 0)
    c2p.mode = 'LENGTH'
    links.new(m2c.outputs[0], c2p.inputs['Curve'])
    links.new(step.outputs['Value'], c2p.inputs['Length'])

    # штрих: отрезок вдоль +Z длиной Dash Length
    z_len = nodes.new('ShaderNodeCombineXYZ')
    z_len.location = (-600, 300)
    links.new(group_in.outputs['Dash Length'], z_len.inputs['Z'])
    line = nodes.new('GeometryNodeCurvePrimitiveLine')
    line.location = (-400, 300)
    links.new(z_len.outputs['Vector'], line.inputs['End'])

    # круглый профиль штриха
    circle = nodes.new('GeometryNodeCurvePrimitiveCircle')
    circle.location = (-400, 100)
    circle.inputs['Resolution'].default_value = 8
    links.new(group_in.outputs['Dash Radius'], circle.inputs['Radius'])

    c2m = nodes.new('GeometryNodeCurveToMesh')
    c2m.location = (-150, 200)
    c2m.inputs['Fill Caps'].default_value = True
    links.new(line.outputs['Curve'], c2m.inputs['Curve'])
    links.new(circle.outputs['Curve'], c2m.inputs['Profile Curve'])

    # ориентация штриха по касательной (локальная +Z → Tangent)
    align = nodes.new('FunctionNodeAlignEulerToVector')
    align.location = (-400, -300)
    align.axis = 'Z'
    links.new(c2p.outputs['Tangent'], align.inputs['Vector'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (200, 0)
    links.new(c2p.outputs['Points'], inst.inputs['Points'])
    links.new(c2m.outputs['Mesh'], inst.inputs['Instance'])
    links.new(align.outputs['Rotation'], inst.inputs['Rotation'])

    links.new(inst.outputs['Instances'], group_out.inputs['Geometry'])
    return tree