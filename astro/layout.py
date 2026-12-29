# SPDX-License-Identifier: GPL-3.0-or-later
"""Раскладка небесной сферы: координаты → позиция на сфере (этап 3a).

Чистая математика без bpy — тестируется из корня репозитория
(tests/test_layout.py). bpy-слой (генерация mesh и GN-деревьев) —
позже в gen/.

Соглашение пространства Blender (решение этапа 3):
    ENU-вектор из astro.coords (x = восток, y = север, z = зенит)
    кладётся напрямую в координаты Blender:
        X = восток, Y = север, Z = вверх.
    Горизонт — плоскость XY (Z = 0), камера модели — в центре сферы.

Режимы размера звёзд (исторично, GN-группа NSS_Stars больше их не
использует — переключатели переехали в интерфейс группы):
    MAGNITUDE    — радиус диска интерполируется по реальной магнитуде;
    UNIFORM      — единый радиус;
    UNIFORM_PLUS — единый радиус + надбавка по весу вершины (weight paint).
"""

from __future__ import annotations

import math

from .coords import altaz_from_ha_deg, altaz_to_unit_vector, hour_angle_deg

SIZE_MODES = ("MAGNITUDE", "UNIFORM", "UNIFORM_PLUS")

# Референсы режима MAGNITUDE (магнитуды naked-eye диапазона BSC):
M_BRIGHT = -1.5  # ярчайшая (Сириус -1.46) → r_max
M_FAINT = 6.5    # предел каталога → r_min

# Радиусы точек по умолчанию — для сферы радиуса 100 м (см. ui/):
R_MIN = 0.03     # м, самая тусклая звезда
R_MAX = 0.15     # м, самая яркая звезда
R_UNIFORM = 0.06  # м, единый размер
WEIGHT_BOOST = 0.24  # м, надбавка при weight = 1 (UNIFORM_PLUS)


def celestial_to_position(
    ra_deg: float,
    dec_deg: float,
    lst_deg: float,
    lat_deg: float,
    radius_m: float,
) -> tuple[float, float, float]:
    """RA/Dec + звёздное время + широта → позиция (x, y, z) на сфере.

    Цепочка: часовой угол H = LST − RA → (az, alt) → ENU-вектор × R.
    """
    ha = hour_angle_deg(lst_deg, ra_deg)
    az, alt = altaz_from_ha_deg(ha, dec_deg, lat_deg)
    x, y, z = altaz_to_unit_vector(az, alt)
    return (x * radius_m, y * radius_m, z * radius_m)


def angular_distance_deg(
    v1: tuple[float, float, float], v2: tuple[float, float, float]
) -> float:
    """Угол между двумя векторами в градусах [0, 180]."""
    n1 = math.sqrt(sum(c * c for c in v1))
    n2 = math.sqrt(sum(c * c for c in v2))
    dot = sum(a * b / (n1 * n2) for a, b in zip(v1, v2))
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def star_dot_radius(
    mode: str,
    vmag: float = 0.0,
    weight: float = 0.0,
    *,
    r_min: float = R_MIN,
    r_max: float = R_MAX,
    r_uniform: float = R_UNIFORM,
    weight_boost: float = WEIGHT_BOOST,
) -> float:
    """Радиус диска звезды (м) по режиму размера.

    MAGNITUDE: линейная интерполяция по магнитуде между M_BRIGHT (r_max)
        и M_FAINT (r_min), значения вне диапазона зажимаются.
    UNIFORM: константа r_uniform.
    UNIFORM_PLUS: r_uniform + weight · weight_boost, weight ∈ [0, 1]
        (вес вершины из weight paint, зажимается).
    """
    if mode == "MAGNITUDE":
        span = M_FAINT - M_BRIGHT
        t = (M_FAINT - vmag) / span
        t = max(0.0, min(1.0, t))
        return r_min + (r_max - r_min) * t
    if mode == "UNIFORM":
        return r_uniform
    if mode == "UNIFORM_PLUS":
        weight = max(0.0, min(1.0, weight))
        return r_uniform + weight * weight_boost
    raise ValueError(f"неизвестный режим размера: {mode!r}")


def subdivide_arc(
    v1: tuple[float, float, float],
    v2: tuple[float, float, float],
    radius_m: float,
    max_step_deg: float,
) -> list[tuple[float, float, float]]:
    """Точки большой круговой дуги v1 → v2 с угловым шагом ≤ max_step_deg.

    Тонкая обёртка над sample_arc_dots: spacing переводится из градусов
    в длину дуги. Возвращает точки включая концы (концы лежат точно на
    сфере). Почти совпадающие векторы → [v1]; антиподальные → ValueError.

    Точность шага: sample_arc_dots использует round(arc/spacing), поэтому
    на коротких дугах сегмент может достигать ~1.5×max_step_deg
    (прогиб такой хорды на R=100 м ~3 см — невидим).
    """
    if max_step_deg <= 0.0:
        raise ValueError("max_step_deg должен быть положительным")
    return sample_arc_dots(v1, v2, radius_m, math.radians(max_step_deg) * radius_m)


def sample_arc_dots(
    v1: tuple[float, float, float],
    v2: tuple[float, float, float],
    radius_m: float,
    spacing_m: float,
) -> list[tuple[float, float, float]]:
    """Точки пунктира вдоль большой круговой дуги v1 → v2 (векторы — направления).

    Дуга разбивается на n = round(длина_дуги / spacing) равных частей;
    возвращаются n+1 точка, включая концы (концы совпадают с позициями
    звёзд — визуальное наложение допустимо). Векторы нормализуются.

    Выбрасывает ValueError при spacing <= 0 или почти антиподальных
    векторах (дуга не определена однозначно).
    """
    if spacing_m <= 0.0:
        raise ValueError("spacing должен быть положительным")
    n1 = math.sqrt(sum(c * c for c in v1))
    n2 = math.sqrt(sum(c * c for c in v2))
    a = tuple(c / n1 for c in v1)
    b = tuple(c / n2 for c in v2)
    dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))
    omega = math.acos(dot)
    if omega < 1e-12:
        return [(a[0] * radius_m, a[1] * radius_m, a[2] * radius_m)]
    sin_omega = math.sin(omega)
    if sin_omega < 1e-9:
        raise ValueError("антиподальные векторы: дуга не определена")
    arc = omega * radius_m
    n = max(1, round(arc / spacing_m))
    points: list[tuple[float, float, float]] = []
    for i in range(n + 1):
        t = i / n
        w1 = math.sin((1.0 - t) * omega) / sin_omega
        w2 = math.sin(t * omega) / sin_omega
        points.append((
            (a[0] * w1 + b[0] * w2) * radius_m,
            (a[1] * w1 + b[1] * w2) * radius_m,
            (a[2] * w1 + b[2] * w2) * radius_m,
        ))
    return points