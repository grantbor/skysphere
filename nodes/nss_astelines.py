# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_AsterLines — сплошные линии астеризмов (этап 3f).

Дерево:

    edges mesh → Mesh to Curve → Curve to Mesh (профиль-круг r=Thickness)
                                        │
                                  Set Shade Smooth
                                        │
                                  Set Material → Output

В отличие от точечных NSS_ConstLines (созвездия) и NSS_DashLine
(эклиптика), астеризмы — сплошные трубы: толщина настраивается входом
Thickness в панели модификатора (дефолт — доля радиуса сферы), общий
для всех астеризмов; у каждого объекта-модификатора свои значения
(входы нод-группы хранятся пер-модификаторно).

Дуги заранее разбиты по большим кругам в генераторе (как созвездия,
шаг 2°), поэтому Curve to Mesh не даёт провисания хорд.

Грабли Blender 5.3: неоднозначные сокеты бери по индексу
(Mesh to Curve outputs[0]; Curve to Mesh inputs 0/1/2 =
Curve/Profile/Fill Caps; Set Shade Smooth inputs 0/1).
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_AsterLines"

#: дефолтная толщина (радиус трубы) как доля радиуса сферы
THICKNESS_RATIO = 0.0008

#: число граней профиля-круга
PROFILE_RESOLUTION = 12


def build_asterline_node_group(sphere_radius: float) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_AsterLines для заданного радиуса сферы."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    thickness = tree.interface.new_socket(
        name="Thickness", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    thickness.default_value = THICKNESS_RATIO * sphere_radius
    thickness.min_value = 0.0
    tree.interface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-900, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (600, 0)

    # edges → кривые. Выходной сокет единственный — по индексу
    # (имя менялось между версиями: 'Curves'/'Curve').
    m2c = nodes.new('GeometryNodeMeshToCurve')
    m2c.location = (-700, 0)
    links.new(group_in.outputs['Geometry'], m2c.inputs['Mesh'])

    # профиль-круг радиуса Thickness
    circle = nodes.new('GeometryNodeCurvePrimitiveCircle')
    circle.location = (-500, -250)
    circle.mode = 'RADIUS'
    circle.inputs['Resolution'].default_value = PROFILE_RESOLUTION
    links.new(group_in.outputs['Thickness'], circle.inputs['Radius'])

    # кривая → труба. Входы однозначны: 0=Curve, 1=Profile Curve,
    # 2=Fill Caps (по индексу — правило 5.3).
    c2mesh = nodes.new('GeometryNodeCurveToMesh')
    c2mesh.location = (-300, 0)
    c2mesh.inputs[2].default_value = True  # Fill Caps
    links.new(m2c.outputs[0], c2mesh.inputs[0])
    links.new(circle.outputs[0], c2mesh.inputs[1])

    smooth = nodes.new('GeometryNodeSetShadeSmooth')
    smooth.location = (-50, 0)
    smooth.inputs[1].default_value = True
    links.new(c2mesh.outputs[0], smooth.inputs[0])

    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (200, 0)
    links.new(smooth.outputs[0], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])

    links.new(set_mat.outputs['Geometry'], group_out.inputs['Geometry'])
    return tree