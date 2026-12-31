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
from .planets import AU_KM, SUN_RADIUS_KM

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


def moon_angular_diameter_deg(distance_re: float) -> float:
    """Угловой диаметр Луны в градусах по расстоянию в радиусах Земли.

    sin(θ/2) = 1/d (радиус Луны = 1 радиус Земли, методика Шлитера).
    При d ≈ 60 R⊕ получаем ~1.9° (перигей ~1.8–2.0°, апогей ~1.5–1.7°).
    """
    if distance_re <= 1.0:
        raise ValueError("distance_re должен быть больше 1 радиуса Земли")
    return 2.0 * math.degrees(math.asin(1.0 / distance_re))


def sun_angular_diameter_deg(distance_au: float) -> float:
    """Угловой диаметр Солнца (градусы) по расстоянию Земля–Солнце, а.е.

    θ = 2·atan(R☉ / d). При 1 а.е. ≈ 0.533°; перигелий (0.983 а.е.)
    ≈ 0.542°, афелий (1.017 а.е.) ≈ 0.524°.

    :raises ValueError: если distance_au <= 0.
    """
    if distance_au <= 0.0:
        raise ValueError("distance_au должен быть положительным")
    return 2.0 * math.degrees(
        math.atan(SUN_RADIUS_KM / (distance_au * AU_KM))
    )


def chord_length_m(radius_m: float, ang_deg: float) -> float:
    """Хорда на сфере, соответствующая угловому размеру ang_deg."""
    return 2.0 * radius_m * math.sin(math.radians(ang_deg) / 2.0)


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