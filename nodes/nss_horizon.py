# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_Horizon — горизонт с переключателем «земля» (этап 3g).

Дерево (вход — edges mesh круга горизонта, gen/sky_layers):

    Geometry ──┬─ Ground = False: Mesh to Curve → Curve to Points (шаг
    │           Gap) → инстансы икосфер радиуса Dot Radius → Material
    │
    └─ Ground = True: Mesh UV Sphere (Radius) → удалить вершины z > 0
                      (нижняя полусфера) → Ground Material
                      ──→ Switch (Geometry) → Output

Решение grant: режимы NONE/LINE/GROUND из панели убраны — слой
включается чекбоксом show_horizon, а выбор «линия ↔ земля» переключается
входом Ground в панели модификатора (одна GN-группа, один объект).

Грабли Blender 5.3: однозначные сокеты — по индексу (Mesh to Curve
outputs[0]; Compare inputs 0/1, outputs[0]; у GeometryNodeSwitch выход
тоже по индексу — имя 'Result' в 5.3 отсутствует); имена
Switch/False/True у Switch-ноды в 5.3 валидны.
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Horizon"

#: дефолты линии как доли радиуса сферы (как NSS_ConstLines)
DOT_RADIUS_RATIO = 0.0006
GAP_RATIO = 0.006

#: разрешение полусферы «земли»
GROUND_SEGMENTS = 96
GROUND_RINGS = 48


def build_horizon_node_group(sphere_radius: float) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_Horizon для заданного радиуса сферы."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    ground = tree.interface.new_socket(
        name="Ground", in_out='INPUT', socket_type='NodeSocketBool'
    )
    ground.default_value = False
    radius = tree.interface.new_socket(
        name="Radius", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    radius.default_value = sphere_radius
    radius.min_value = 0.0
    gap = tree.interface.new_socket(
        name="Gap", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    gap.default_value = GAP_RATIO * sphere_radius
    gap.min_value = 0.0
    dot_radius = tree.interface.new_socket(
        name="Dot Radius", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    dot_radius.default_value = DOT_RADIUS_RATIO * sphere_radius
    dot_radius.min_value = 0.0
    subd = tree.interface.new_socket(
        name="Ico Subdivisions", in_out='INPUT', socket_type='NodeSocketInt'
    )
    subd.default_value = 1
    subd.min_value = 0
    subd.max_value = 6
    material = tree.interface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )
    ground_material = tree.interface.new_socket(
        name="Ground Material", in_out='INPUT',
        socket_type='NodeSocketMaterial',
    )

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-1100, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (700, 0)

    # --- ветка линии: точки-икосферы вдоль круга горизонта (как созвездия) ---
    m2c = nodes.new('GeometryNodeMeshToCurve')
    m2c.location = (-900, 150)
    links.new(group_in.outputs['Geometry'], m2c.inputs['Mesh'])

    c2p = nodes.new('GeometryNodeCurveToPoints')
    c2p.location = (-700, 150)
    c2p.mode = 'LENGTH'
    links.new(m2c.outputs[0], c2p.inputs['Curve'])
    links.new(group_in.outputs['Gap'], c2p.inputs['Length'])

    ico = nodes.new('GeometryNodeMeshIcoSphere')
    ico.location = (-700, -50)
    ico.inputs['Radius'].default_value = 1.0
    ico.inputs['Subdivisions'].default_value = 1
    links.new(group_in.outputs['Ico Subdivisions'], ico.inputs['Subdivisions'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (-500, 150)
    links.new(c2p.outputs['Points'], inst.inputs['Points'])
    links.new(ico.outputs['Mesh'], inst.inputs['Instance'])
    links.new(group_in.outputs['Dot Radius'], inst.inputs['Scale'])

    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (-300, 150)
    links.new(inst.outputs['Instances'], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])

    # --- ветка земли: нижняя полусфера радиуса Radius ---
    sphere = nodes.new('GeometryNodeMeshUVSphere')
    sphere.location = (-900, -300)
    sphere.inputs['Segments'].default_value = GROUND_SEGMENTS
    sphere.inputs['Rings'].default_value = GROUND_RINGS
    links.new(group_in.outputs['Radius'], sphere.inputs['Radius'])

    pos = nodes.new('GeometryNodeInputPosition')
    pos.location = (-900, -500)
    sep = nodes.new('ShaderNodeSeparateXYZ')
    sep.location = (-750, -500)
    links.new(pos.outputs[0], sep.inputs[0])

    cmp = nodes.new('FunctionNodeCompare')
    cmp.location = (-600, -500)
    cmp.data_type = 'FLOAT'
    cmp.operation = 'GREATER_THAN'
    cmp.inputs[1].default_value = 0.001  # эпсилон: не срезать экватор
    links.new(sep.outputs['Z'], cmp.inputs[0])

    delete = nodes.new('GeometryNodeDeleteGeometry')
    delete.location = (-450, -300)
    delete.domain = 'POINT'
    links.new(sphere.outputs['Mesh'], delete.inputs['Geometry'])
    links.new(cmp.outputs[0], delete.inputs['Selection'])

    set_ground_mat = nodes.new('GeometryNodeSetMaterial')
    set_ground_mat.location = (-250, -300)
    links.new(delete.outputs['Geometry'], set_ground_mat.inputs['Geometry'])
    links.new(group_in.outputs['Ground Material'],
              set_ground_mat.inputs['Material'])

    # --- switch: False → линия, True → земля ---
    switch = nodes.new('GeometryNodeSwitch')
    switch.location = (100, 0)
    switch.input_type = 'GEOMETRY'
    links.new(group_in.outputs['Ground'], switch.inputs['Switch'])
    links.new(set_mat.outputs['Geometry'], switch.inputs['False'])
    links.new(set_ground_mat.outputs['Geometry'], switch.inputs['True'])
    # выход единственный — по индексу: имя ('Result' и пр.) не
    # гарантировано между версиями (грабли 5.3)
    links.new(switch.outputs[0], group_out.inputs['Geometry'])
    return tree