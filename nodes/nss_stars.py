# SPDX-License-Identifier: GPL-3.0-or-later
"""GN-группа NSS_Stars — звёздное поле (этап 3b, генерируется кодом).

Дерево: вершины mesh (позиции звёзд) → Delete Geometry (фильтр «Main
Only») → Instance on Points (иккосфера радиуса 1) → Scale:

    Magnitude    — Map Range по атрибуту вершины 'vmag'
                   (M Faint → R Min, M Bright → R Max, clamp);
    Uniform      — R Base · вес vertex group 'Size';

какой режим активен — switch 'Uniform Size' в интерфейсе группы
(rebuild не нужен; оба режима живут в одном дереве).

Второй switch — 'Main Only': удаляет точки вне vertex group 'Main'
(звёзды, входящие в соединения созвездий).

Vertex groups создаёт генератор (gen/starfield):
    'Main' — 1.0 для звёзд созвездий, иначе 0;
    'Size' — 0.5 для Main, 0.1 для остальных; пользователь может
             править веса выборочно (weight paint / N-panel).
"""

from __future__ import annotations

import bpy

GROUP_NAME = "NSS_Stars"


def _float_input(tree, name: str, default: float, minimum: float | None = None):
    socket = tree.interface.new_socket(
        name=name, in_out='INPUT', socket_type='NodeSocketFloat'
    )
    socket.default_value = default
    if minimum is not None:
        socket.min_value = minimum
    return socket


def _bool_input(tree, name: str, default: bool = False):
    socket = tree.interface.new_socket(
        name=name, in_out='INPUT', socket_type='NodeSocketBool'
    )
    socket.default_value = default
    return socket


def build_star_node_group() -> bpy.types.NodeTree:
    """Построить GN-группу NSS_Stars (оба режима — внутри дерева)."""
    tree = bpy.data.node_groups.new(GROUP_NAME, 'GeometryNodeTree')
    tree.interface.new_socket(
        name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry'
    )
    tree.interface.new_socket(
        name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry'
    )

    _bool_input(tree, "Main Only")
    _bool_input(tree, "Uniform Size")
    _float_input(tree, "R Min", 0.03, 0.0)
    _float_input(tree, "R Max", 0.15, 0.0)
    _float_input(tree, "R Base", 0.20, 0.0)
    _float_input(tree, "M Bright", -1.5)
    _float_input(tree, "M Faint", 6.5)
    subd = tree.interface.new_socket(
        name="Ico Subdivisions", in_out='INPUT', socket_type='NodeSocketInt'
    )
    subd.default_value = 2
    subd.min_value = 0
    subd.max_value = 6
    tree.interface.new_socket(
        name="Material", in_out='INPUT', socket_type='NodeSocketMaterial'
    )

    nodes, links = tree.nodes, tree.links
    group_in = nodes.new('NodeGroupInput')
    group_in.location = (-1100, 0)
    group_out = nodes.new('NodeGroupOutput')
    group_out.location = (600, 0)

    # --- фильтр «Main Only»: удалить точки вне vertex group 'Main' ---
    attr_main = nodes.new('GeometryNodeInputNamedAttribute')
    attr_main.location = (-900, 350)
    attr_main.data_type = 'FLOAT'
    attr_main.inputs['Name'].default_value = "Main"

    compare = nodes.new('FunctionNodeCompare')
    compare.location = (-700, 350)
    compare.data_type = 'FLOAT'
    compare.operation = 'GREATER_THAN'
    links.new(attr_main.outputs['Attribute'], compare.inputs[0])
    compare.inputs[1].default_value = 0.0

    not_main = nodes.new('FunctionNodeBooleanMath')
    not_main.location = (-550, 350)
    not_main.operation = 'NOT'
    links.new(compare.outputs['Result'], not_main.inputs[0])

    del_sel = nodes.new('FunctionNodeBooleanMath')
    del_sel.location = (-400, 350)
    del_sel.operation = 'AND'
    links.new(group_in.outputs['Main Only'], del_sel.inputs[0])
    # выход единственный — по индексу: имя сокета менялось между версиями
    links.new(not_main.outputs[0], del_sel.inputs[1])

    dele = nodes.new('GeometryNodeDeleteGeometry')
    dele.location = (-250, 200)
    dele.domain = 'POINT'
    links.new(group_in.outputs['Geometry'], dele.inputs['Geometry'])
    links.new(del_sel.outputs[0], dele.inputs['Selection'])

    # --- инстансинг ---
    ico = nodes.new('GeometryNodeMeshIcoSphere')
    ico.location = (-250, -300)
    ico.inputs['Radius'].default_value = 1.0
    links.new(group_in.outputs['Ico Subdivisions'], ico.inputs['Subdivisions'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (300, 0)
    links.new(dele.outputs['Geometry'], inst.inputs['Points'])
    links.new(ico.outputs['Mesh'], inst.inputs['Instance'])

    # --- режим Magnitude: Map Range по vmag ---
    attr_vmag = nodes.new('GeometryNodeInputNamedAttribute')
    attr_vmag.location = (-900, -100)
    attr_vmag.data_type = 'FLOAT'
    attr_vmag.inputs['Name'].default_value = "vmag"
    map_range = nodes.new('ShaderNodeMapRange')
    map_range.location = (-700, -100)
    map_range.clamp = True
    links.new(attr_vmag.outputs['Attribute'], map_range.inputs['Value'])
    links.new(group_in.outputs['M Faint'], map_range.inputs['From Min'])
    links.new(group_in.outputs['M Bright'], map_range.inputs['From Max'])
    links.new(group_in.outputs['R Min'], map_range.inputs['To Min'])
    links.new(group_in.outputs['R Max'], map_range.inputs['To Max'])

    # --- режим Uniform: R Base · вес vertex group 'Size' ---
    attr_size = nodes.new('GeometryNodeInputNamedAttribute')
    attr_size.location = (-900, -400)
    attr_size.data_type = 'FLOAT'
    attr_size.inputs['Name'].default_value = "Size"
    mul = nodes.new('ShaderNodeMath')
    mul.location = (-700, -400)
    mul.operation = 'MULTIPLY'
    links.new(attr_size.outputs['Attribute'], mul.inputs[0])
    links.new(group_in.outputs['R Base'], mul.inputs[1])

    # switch: False → Magnitude, True → Uniform.
    # Сокеты берём по индексам (имена у GeometryNodeSwitch зависят от
    # input_type; порядок фиксирован: Switch, False, True).
    sw = nodes.new('GeometryNodeSwitch')
    sw.location = (-450, -150)
    sw.input_type = 'FLOAT'
    links.new(group_in.outputs['Uniform Size'], sw.inputs[0])
    links.new(map_range.outputs['Result'], sw.inputs[1])
    links.new(mul.outputs['Value'], sw.inputs[2])

    links.new(sw.outputs[0], inst.inputs['Scale'])

    # материал: Set Material перед выходом (вход добавлен для дефолтных
    # материалов gen/materials.py)
    set_mat = nodes.new('GeometryNodeSetMaterial')
    set_mat.location = (450, 0)
    links.new(inst.outputs['Instances'], set_mat.inputs['Geometry'])
    links.new(group_in.outputs['Material'], set_mat.inputs['Material'])
    links.new(set_mat.outputs['Geometry'], group_out.inputs['Geometry'])
    return tree