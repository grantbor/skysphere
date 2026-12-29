# SPDX-License-Identifier: GPL-3.0-or-later
"""Общая механика орбит: кеплеровы элементы, решение уравнения Кеплера.

Методика: P. Schlyter, "Computing planetary positions"
(stjarnhimlen.se/comp/ppcomp.html), по мотивам van Flandern & Pulkkinen
(1980). Точность: доли угловой минуты для внутренних планет,
~1' для внешних, 1-2' для Луны (с учётом возмущений) — более чем
достаточно для сферы радиусом N метров.

Все внутренние вычисления в градусах, как в исходной методике.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TWO_PI = 2.0 * math.pi


@dataclass
class Orbit:
    """Кеплеровы элементы орбиты (градусы; a — в а.е. или в радиусах Земли)."""

    N: float    # долгота восходящего узла
    i: float    # наклонение к плоскости эклиптики
    w: float    # аргумент перигелия
    a: float    # большая полуось
    e: float    # эксцентриситет
    M: float    # средняя аномалия


def solve_kepler(M_deg: float, e: float) -> float:
    """Эксцентрическая аномалия E (градусы) из средней аномалии M (градусы).

    Метод Ньютона; стартовое приближение по Шлитеру. Сходимость
    гарантирована для e < 1 (наши тела: e <= 0.21).

    ВАЖНО: итерация ведётся целиком в радианах, возврат в градусах
    (orbit_position_deg ожидает градусы). Смешение единиц ранее давало
    ошибки 1-7° — не возвращать E в радианах.
    """
    m = math.radians(M_deg % 360.0)
    E = m + e * math.sin(m) * (1.0 + e * math.cos(m))
    for _ in range(50):
        dE = (E - e * math.sin(E) - m) / (1.0 - e * math.cos(E))
        E -= dE
        if abs(dE) < 1e-10:
            break
    return math.degrees(E)


def orbit_position_deg(o: Orbit) -> tuple[float, float, float]:
    """Позиция тела в его орбитальной плоскости и в системе эклиптики.

    :return: (x, y, z) — координаты в плоскости эклиптики, в тех же
        единицах, что и a (а.е. для планет, радиусы Земли для Луны).
    Для Луны результат геоцентрический, для планет — гелиоцентрический.
    """
    E = solve_kepler(o.M, o.e)
    e_r, E_r = o.e, math.radians(E)
    xv = o.a * (math.cos(E_r) - e_r)
    yv = o.a * math.sqrt(1.0 - e_r * e_r) * math.sin(E_r)
    v = math.atan2(yv, xv)  # истинная аномалия, радианы
    r = math.hypot(xv, yv)

    n_r, i_r, w_r = math.radians(o.N), math.radians(o.i), math.radians(o.w)
    u = v + w_r  # аргумент широты
    xh = r * (math.cos(n_r) * math.cos(u) - math.sin(n_r) * math.sin(u) * math.cos(i_r))
    yh = r * (math.sin(n_r) * math.cos(u) + math.cos(n_r) * math.sin(u) * math.cos(i_r))
    zh = r * math.sin(u) * math.sin(i_r)
    return xh, yh, zh


def ecliptic_to_equatorial_deg(
    x: float, y: float, z: float, obliquity_deg: float
) -> tuple[float, float, float]:
    """Поворот вокруг оси X на наклонение эклиптики: эклиптика -> экватор."""
    ob = math.radians(obliquity_deg)
    xe = x
    ye = y * math.cos(ob) - z * math.sin(ob)
    ze = y * math.sin(ob) + z * math.cos(ob)
    return xe, ye, ze


def equatorial_radec_deg(x: float, y: float, z: float) -> tuple[float, float]:
    """Из вектора в экваториальной системе: (RA°, Dec°), RA в [0, 360)."""
    ra = math.degrees(math.atan2(y, x)) % 360.0
    dec = math.degrees(math.atan2(z, math.hypot(x, y)))
    return ra, dec