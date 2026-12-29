# SPDX-License-Identifier: GPL-3.0-or-later
"""Слои неба: эклиптика и горизонт — чистая математика (этап 3d).

Точки даются в тех же горизонтальных координатах (ENU × R), что и
звёздное поле (astro.layout.celestial_to_position), поэтому слои
совпадают с ним при любой дате/времени и широте.

Эклиптика — большой круг наклонён к небесному экватору на угол
склонности ε (средная/J2000). Параметризация по эклиптической долготе
λ при широте β = 0:
    sin δ = sin ε · sin λ
    tan α = cos ε · sin λ / cos λ
Горизонт — круг alt = 0 по азимуту.
"""

from __future__ import annotations

import math

from .coords import altaz_to_unit_vector
from .layout import celestial_to_position

#: среднее склонение эклиптики, J2000 (градусы)
ECLIPTIC_OBLIQUITY_DEG = 23.4393


def ecliptic_to_equatorial(
    lam_deg: float, eps_deg: float = ECLIPTIC_OBLIQUITY_DEG
) -> tuple[float, float]:
    """Эклиптическая долгота λ (°, β = 0) → экваториальные (RA°, Dec°).

    RA ∈ [0, 360). Частные случаи: λ = 0 → (0, 0) (точка весеннего
    равноденствия); λ = 90 → (90, +ε) (летнее солнцестояние);
    λ = 180 → (180, 0); λ = 270 → (270, −ε).
    """
    lam = math.radians(lam_deg % 360.0)
    eps = math.radians(eps_deg)
    dec = math.asin(max(-1.0, min(1.0, math.sin(eps) * math.sin(lam))))
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    return math.degrees(ra) % 360.0, math.degrees(dec)


def sample_ecliptic(
    lst_deg: float,
    lat_deg: float,
    radius_m: float,
    step_deg: float = 2.0,
) -> list[tuple[float, float, float]]:
    """Точки эклиптики (β = 0) на сфере радиуса radius_m.

    Замкнутый цикл: n = round(360/step) точек, последняя ≠ первой —
    замыкающее ребро добавляет вызывающий код. Все точки лежат на сфере.
    """
    if step_deg <= 0.0:
        raise ValueError("step_deg должен быть положительным")
    n = max(4, round(360.0 / step_deg))
    points: list[tuple[float, float, float]] = []
    for i in range(n):
        ra, dec = ecliptic_to_equatorial(i * 360.0 / n)
        points.append(celestial_to_position(ra, dec, lst_deg, lat_deg, radius_m))
    return points


def sample_horizon(
    radius_m: float,
    step_deg: float = 2.0,
) -> list[tuple[float, float, float]]:
    """Круг горизонта (alt = 0) на сфере радиуса radius_m.

    Замкнутый цикл: n = round(360/step) точек по азимуту, последняя ≠
    первой; замыкающее ребро добавляет вызывающий код. Все точки лежат
    в плоскости XY (z = 0).
    """
    if step_deg <= 0.0:
        raise ValueError("step_deg должен быть положительным")
    n = max(4, round(360.0 / step_deg))
    points: list[tuple[float, float, float]] = []
    for i in range(n):
        az = i * 360.0 / n
        x, y, z = altaz_to_unit_vector(az, 0.0)
        points.append((x * radius_m, y * radius_m, z * radius_m))
    return points