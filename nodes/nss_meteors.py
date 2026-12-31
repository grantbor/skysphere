# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_Meteors — облако частиц метеорного потока (этап 4b).

Дерево: вершины mesh (позиции частиц, обновляются frame-хэндлером
meteors/) → Instance on Points (масштаб = вход Size) → switch:

    Use Object Instance = False — дефолтная икосфера (Ico Subdivisions,
        материал из входа Material);
    Use Object Instance = True  — геометрия пользовательского объекта
        (Object Info, transform_space='ORIGINAL' — мировой трансформ
        объекта-инстанса частицы НЕ наследуют, только геометрию и
        её материалы).

Дефолты интерфейса выставляются при построении группы (build_*):
модификатор копирует дефолты сокета интерфейса при создании, а
запись modifier[identifier] в Blender 5.3 не поддерживается
(см. DEV.md «Грабли»).
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Meteors"


def build_meteor_node_group(
    use_object_instance: bool = False,
    instance_object: bpy.types.Object | None = None,
    instance_size: float = 0.02,
    ico_subdivisions: int = 1,
) -> bpy.types.NodeTree:
    """Построить GN-группу NSS_Meteors с заданными дефолтами входов."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    iface = tree.interface
    sw_bool = iface.new_socket(
        name="Use Object Instance", in_out='INPUT',
        socket_type='NodeSocketBool',
    )
    sw_bool.default_value = bool(use_object_instance and instance_object)
    obj_sock = iface.new_socket(
        name="Instance Object", in_out='INPUT', socket_type='NodeSocketObject'
    )
    if instance_object is not None:
        obj_sock.default_value = instance_object
    size_sock = iface.new_socket(
        name="Size", in_out='INPUT', socket_type='NodeSocketFloat'
    )
    size_sock.default_value = float(instance_size)
    size_sock.min_value = 0.0
    subd = iface.new_socket(
        name="Ico Subdivisions", in_out='INPUT', socket_type='NodeSocketInt'
    )
    subd.default_value = int(ico_subdivisions)
    subd.min_value = 0
    subd.max_value = 6
    iface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-800, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (600, 0)

    # --- дефолтная ветка: икосфера + материал ---
    ico = nodes.new('GeometryNodeMeshIcoSphere')
    ico.location = (-550, -250)
    ico.inputs['Radius'].default_value = 1.0
    links.new(group_in.outputs['Ico Subdivisions'], ico.inputs['Subdivisions'])

    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (-350, -250)
    links.new(ico.outputs['Mesh'], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])

    # --- ветка пользователя: геометрия объекта-инстанса ---
    # transform_space='ORIGINAL': берётся геометрия объекта без его
    # мирового трансформа (частицы стоят там, где вершины mesh).
    obj_info = nodes.new('GeometryNodeObjectInfo')
    obj_info.location = (-350, 150)
    obj_info.transform_space = 'ORIGINAL'
    links.new(group_in.outputs['Instance Object'], obj_info.inputs[0])

    # switch: False → икосфера, True → объект.
    # Сокеты по индексам (порядок фиксирован: Switch, False, True).
    sw = nodes.new('GeometryNodeSwitch')
    sw.location = (-100, 0)
    sw.input_type = 'GEOMETRY'
    links.new(group_in.outputs['Use Object Instance'], sw.inputs[0])
    links.new(set_mat.outputs['Geometry'], sw.inputs[1])
    links.new(obj_info.outputs['Geometry'], sw.inputs[2])

    # --- инстансинг по вершинам ---
    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (200, 0)
    links.new(group_in.outputs['Geometry'], inst.inputs['Points'])
    links.new(sw.outputs[0], inst.inputs['Instance'])
    links.new(group_in.outputs['Size'], inst.inputs['Scale'])

    links.new(inst.outputs['Instances'], group_out.inputs['Geometry'])
    return tree