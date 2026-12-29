# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_DashLine — пунктирная линия вдоль кривой (этап 3d).

Дерево:

    edges mesh → Mesh to Curve → Curve to Points (шаг = Dash + Gap)
                                        │ Tangent
                  Mesh Cylinder (r=Radius, depth=Dash) ─┬→ Instance on Points
                                                        │  Rotation ← Align
                                                        │  Euler to Vector (Z→Tangent)
                                                        └→ Set Material → Output

Штрихи — цилиндрические сегменты, ориентированные вдоль касательной
кривой (в отличие от NSS_ConstLines — точечных икосфер). Параметры
редактируются в панели модификатора; дефолты — доли радиуса сферы.

Риски API (Blender 5.3; в песочнице нет сети для сверки):
  * Tangent у Curve to Points берётся по индексу outputs[1]
    (Points = 0, Normal = 2) — правило «индекс для однозначных сокетов»;
  * Align Euler to Vector — тип 'FunctionNodeAlignEulerToVector',
    ось axis='Z' (в 5.3 enum ('X','Y','Z'), не 'AXIS_Z' — проверено
    боевым прогоном 2026-12-29), выход Rotation по индексу outputs[0];
  * у Mesh Cylinder depth linked от group-входа Dash (полевая связь
    допустима — примитив перегенерируется при изменении).
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_DashLine"

#: дефолты как доли радиуса сферы
DASH_RATIO = 0.012      # длина штриха
GAP_RATIO = 0.006       # зазор между штрихами (штрих : зазор = 2 : 1)
CYL_RADIUS_RATIO = 0.0006  # как радиус точек NSS_ConstLines
CYL_VERTICES = 12


def build_dashline_node_group(sphere_radius: float) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_DashLine для заданного радиуса сферы."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    dash = tree.interface.new_socket(
        name="Dash", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    dash.default_value = DASH_RATIO * sphere_radius
    dash.min_value = 0.0
    gap = tree.interface.new_socket(
        name="Gap", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    gap.default_value = GAP_RATIO * sphere_radius
    gap.min_value = 0.0
    radius = tree.interface.new_socket(
        name="Radius", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    radius.default_value = CYL_RADIUS_RATIO * sphere_radius
    radius.min_value = 0.0
    tree.interface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-1100, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (500, 0)

    # edges → кривые (выходной сокет единственный — по индексу)
    m2c = nodes.new('GeometryNodeMeshToCurve')
    m2c.location = (-900, 0)
    links.new(group_in.outputs['Geometry'], m2c.inputs['Mesh'])

    # шаг пунктира = Dash + Gap
    add = nodes.new('ShaderNodeMath')
    add.operation = 'ADD'
    add.location = (-900, -200)
    links.new(group_in.outputs['Dash'], add.inputs[0])
    links.new(group_in.outputs['Gap'], add.inputs[1])

    c2p = nodes.new('GeometryNodeCurveToPoints')
    c2p.mode = 'LENGTH'
    c2p.location = (-700, 0)
    links.new(m2c.outputs[0], c2p.inputs['Curve'])
    links.new(add.outputs[0], c2p.inputs['Length'])

    # штрих: цилиндр радиуса Radius, длиной Dash (полевая связь с group-входом)
    cyl = nodes.new('GeometryNodeMeshCylinder')
    cyl.location = (-700, -300)
    cyl.inputs['Vertices'].default_value = CYL_VERTICES
    links.new(group_in.outputs['Radius'], cyl.inputs['Radius'])
    links.new(group_in.outputs['Dash'], cyl.inputs['Depth'])

    # ориентация штриха вдоль касательной: локальная ось Z → Tangent.
    # В Blender 5.3 enum axis — ('X', 'Y', 'Z'), НЕ 'AXIS_Z'.
    align = nodes.new('FunctionNodeAlignEulerToVector')
    align.axis = 'Z'
    align.location = (-450, -150)
    # Tangent — outputs[1] Curve to Points (Points = 0, Normal = 2)
    links.new(c2p.outputs[1], align.inputs['Vector'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (-150, 0)
    links.new(c2p.outputs['Points'], inst.inputs['Points'])
    links.new(cyl.outputs['Mesh'], inst.inputs['Instance'])
    links.new(align.outputs[0], inst.inputs['Rotation'])

    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (200, 0)
    links.new(inst.outputs['Instances'], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])

    links.new(set_mat.outputs['Geometry'], group_out.inputs['Geometry'])
    return tree