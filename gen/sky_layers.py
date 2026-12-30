# SPDX-License-Identifier: GPL-3.0-or-later
"""Слои неба: эклиптика и линия горизонта (этап 3d, bpy-слой).

Оба слоя — замкнутые полилинии на сфере, но отрисованы по-разному:

* Эклиптика — NSS_DashLine: штрихи-цилиндры вдоль касательной
  (шаг Dash + Gap) — классический пунктир;
* Горизонт — NSS_ConstLines: точечные икосферы (шаг Gap).

Каждая
группа строится отдельным экземпляром (независимые
Dash/Gap/Radius/Material
в панели модификатора).

Шаг сэмплирования 2° даёт хордовую погрешность ~1.5 см на сфере 100 м —
разбиение дуг (см. gen/constellations.py) здесь не нужно: сами точки
уже лежат на сфере.
"""

from __future__ import annotations

import bpy

from ..astro.layers import sample_ecliptic, sample_horizon
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..nodes.nss_constlines import build_constline_node_group
from ..nodes.nss_dashline import build_dashline_node_group
from ..nodes.nss_horizon import build_horizon_node_group
from . import GENERATED_TAG
from .materials import make_emission_material, set_group_material_default

STEP_DEG = 2.0

ECLIPTIC_NAME = "NightSkyEcliptic"
HORIZON_NAME = "NightSkyHorizon"


def _make_loop_object(
    context,
    name: str,
    points: list[tuple[float, float, float]],
    settings,
    node_group: bpy.types.NodeTree,
    modifier_name: str = "NSS_Dots",
    material_key: str | None = None,
) -> bpy.types.Object:
    """Замкнутая полилиния из точек → объект с GN-модификатором."""
    n = len(points)
    edges = [(i, (i + 1) % n) for i in range(n)]

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, edges, [])
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj[GENERATED_TAG] = True
    context.collection.objects.link(obj)

    if material_key is not None:
        set_group_material_default(
            node_group, "Material", make_emission_material(material_key)
        )
    modifier = obj.modifiers.new(name=modifier_name, type='NODES')
    modifier.node_group = node_group
    return obj


def build_ecliptic(context, settings) -> bpy.types.Object:
    """Построить эклиптику (β = 0, замкнутый круг) и вернуть объект."""
    dt = parse_utc(settings.date_time_utc)
    lst = lst_degrees(julian_date(dt), settings.longitude)
    points = sample_ecliptic(lst, settings.latitude,
                             settings.sphere_radius, STEP_DEG)
    group = build_dashline_node_group(settings.sphere_radius)
    return _make_loop_object(context, ECLIPTIC_NAME, points, settings,
                             group, "NSS_EclipticDash", "Ecliptic")


def build_horizon(context, settings) -> bpy.types.Object:
    """Построить горизонт (alt = 0) и вернуть объект.

    GN-группа NSS_Horizon: вход Ground в модификаторе переключает
    точечную линию горизонта ↔ непрозрачную нижнюю полусферу «земля»
    (решение grant: режимы из панели убраны, переключение — в GN).
    """
    points = sample_horizon(settings.sphere_radius, STEP_DEG)
    group = build_horizon_node_group(settings.sphere_radius)
    return _make_loop_object(context, HORIZON_NAME, points, settings,
                             group, "NSS_Horizon", "Horizon")