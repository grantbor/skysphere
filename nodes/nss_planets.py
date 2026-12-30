# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_Planets — точки планет (этап 4).

Дерево:

    mesh-вершины позиций → Instance on Points (икосфера r=1,
                           Scale = Radius) → Set Material → Output

Планеты — те же икосферы, что и звёзды/созвездия, но своим объектом и
своим материалом (отличаются от звёздным поля настройками). Размер
единый (вход Radius, дефолт — доля радиуса сферы): видимые магнитуды
планет методика Шлитера не даёт (нужны фазовая функция и альбедо —
отложено), поэтому магнитудный режим здесь не применяется.

Грабли Blender 5.3: однозначные выходные сокеты — по индексу.
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Planets"

#: дефолтный радиус точки планеты как доля радиуса сферы
PLANET_RADIUS_RATIO = 0.0012

#: дефолтная разбивость икосферы планет/Солнца (решение grant, 2026-06)
ICO_SUBDIVISIONS = 3


def build_planet_node_group(
    sphere_radius: float,
    name: str = GROUP_NAME,
    radius_m: float | None = None,
) -> bpy.types.NodeTree:
    """Построить GN-группу планет для заданного радиуса сферы.

    :param name: имя группы (для планет строится отдельная группа на
        каждую — у каждой свой материал-дефолт сокета интерфейса;
        Blender 5.3: запись входа через modifier[identifier] не
        поддерживается, см. gen/materials.py).
    :param radius_m: если задан — физический радиус икосферы (Солнце
        реального углового размера); иначе PLANET_RADIUS_RATIO × сфера.
    """
    tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    radius = tree.interface.new_socket(
        name="Radius", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    radius.default_value = (
        radius_m if radius_m is not None
        else PLANET_RADIUS_RATIO * sphere_radius
    )
    radius.min_value = 0.0
    subd = tree.interface.new_socket(
        name="Ico Subdivisions", in_out='INPUT', socket_type='NodeSocketInt'
    )
    subd.default_value = ICO_SUBDIVISIONS
    subd.min_value = 0
    subd.max_value = 6
    tree.interface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-700, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (400, 0)

    ico = nodes.new('GeometryNodeMeshIcoSphere')
    ico.location = (-700, -250)
    ico.inputs['Radius'].default_value = 1.0
    ico.inputs['Subdivisions'].default_value = ICO_SUBDIVISIONS
    links.new(group_in.outputs['Ico Subdivisions'], ico.inputs['Subdivisions'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (-300, 0)
    links.new(group_in.outputs['Geometry'], inst.inputs['Points'])
    links.new(ico.outputs['Mesh'], inst.inputs['Instance'])
    links.new(group_in.outputs['Radius'], inst.inputs['Scale'])

    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (0, 0)
    links.new(inst.outputs['Instances'], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])

    links.new(set_mat.outputs['Geometry'], group_out.inputs['Geometry'])
    return tree