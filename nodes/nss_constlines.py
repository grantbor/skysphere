# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_ConstLines — точечные линии созвездий (этап 3c).

Дерево:

    edges mesh → Mesh to Curve → Curve to Points (шаг = Gap)
                                        │
                  Mesh Ico Sphere (r=1) ┴→ Instance on Points
                                          Scale = Dot Radius
                                        └→ Set Material → Output

Точки — те же икосферы, что и звёздное поле (NSS_Stars), поэтому линии
визуально согласованы со звёздами. Пунктир (штрихи вдоль касательных)
отложен до эклиптики.

Параметры вынесены в выходы Group Input и редактируются в панели
модификатора; генератор задаёт дефолты Gap/Radius как доли радиуса
сферы, материал можно назначить свой (или оставить пустым).
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_ConstLines"

#: дефолты как доли радиуса сферы
DOT_RADIUS_RATIO = 0.0006
GAP_RATIO = 0.006


def build_constline_node_group(sphere_radius: float) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_ConstLines для заданного радиуса сферы."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    gap = tree.interface.new_socket(
        name="Gap", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    gap.default_value = GAP_RATIO * sphere_radius
    gap.min_value = 0.0
    radius = tree.interface.new_socket(
        name="Radius", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    radius.default_value = DOT_RADIUS_RATIO * sphere_radius
    radius.min_value = 0.0
    tree.interface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )
    subd = tree.interface.new_socket(
        name="Ico Subdivisions", in_out='INPUT', socket_type='NodeSocketInt'
    )
    subd.default_value = 1
    subd.min_value = 0
    subd.max_value = 6

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-900, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (500, 0)

    # edges → кривые. Выходной сокет у Mesh to Curve единственный —
    # берём по индексу: его имя ('Curves'/'Curve') менялось между версиями
    m2c = nodes.new('GeometryNodeMeshToCurve')
    m2c.location = (-700, 0)
    links.new(group_in.outputs['Geometry'], m2c.inputs['Mesh'])

    c2p = nodes.new('GeometryNodeCurveToPoints')
    c2p.location = (-500, 0)
    c2p.mode = 'LENGTH'
    links.new(m2c.outputs[0], c2p.inputs['Curve'])
    links.new(group_in.outputs['Gap'], c2p.inputs['Length'])

    ico = nodes.new('GeometryNodeMeshIcoSphere')
    ico.location = (-500, -300)
    ico.inputs['Radius'].default_value = 1.0
    links.new(group_in.outputs['Ico Subdivisions'], ico.inputs['Subdivisions'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (-100, 0)
    links.new(c2p.outputs['Points'], inst.inputs['Points'])
    links.new(ico.outputs['Mesh'], inst.inputs['Instance'])
    links.new(group_in.outputs['Radius'], inst.inputs['Scale'])

    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (200, 0)
    links.new(inst.outputs['Instances'], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])

    links.new(set_mat.outputs['Geometry'], group_out.inputs['Geometry'])
    return tree