# SPDX-License-Identifier: GPL-3.0-or-later
"""Гелиоцентрические эфемериды для модуля Solar System.

Планеты: методика Шлитера (astro/planets.py) — гелиоцентрические
координаты в плоскости эклиптики «на дату», в а.е. (точность долей
угловой минуты — более чем достаточно для визуализации орбит).

Кометы: двумерная кеплерова механика по MPC-элементам (e, q, i, Ω, ω,
Tp) — эллиптическая и гиперболическая ветки. Элементы трактуются в
системе J2000 (как и в исходной skyfield-ветке аддона: парсер MPC
выставляет epoch='J2000').

Время: JD (TT≈UTC с точностью <70 c — несущественно для орбит).

Верификация: tests/test_ephemeris_heliocentric.py — сквозная сверка
гелио→гео против эталонов JPL Horizons (DE441), аналитические
инварианты комет (r(Tp)=q, период, vis-viva) и зашитые эталонные
позиции, полученные один раз из skyfield.mpc.comet_orbit (см. тесты).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from . import planets as _pl
from .orbits import orbit_position_deg

#: Гауссова гравитационная постоянная, рад/сут (система а.е.–сут:
#: GM_sun = k² а.е.³/сут²; k² = 2.95912208e-4 — та же величина, что
#: SOLAR_G в solarsystem/solar_system.py).
K_GAUSS = 0.01720209895

#: Тела, доступные planet_heliocentric (включая Землю).
BODIES: tuple[str, ...] = _pl.ALL_BODIES


def planet_heliocentric(jd: float, name: str) -> tuple[float, float, float]:
    """Гелиоцентрическая позиция планеты, а.е., эклиптика «на дату».

    :param name: ключ из ephemeris.BODIES (7 планет + «earth»).

    ВАЖНО: таблица «earth» у Шлитера — ВИДИМАЯ (геоцентрическая) орбита
    Солнца; гелиоцентрическая Земля = её минус, поэтому для «earth»
    знак инвертируется (без этого geocentric = planet − earth давал
    ошибки до 145° — поймано смоук-тестом 2026-06).
    """
    d = _pl.day_number(jd)
    x, y, z = orbit_position_deg(_pl.make_orbit(name, d))
    if name == "earth":  # видимая орбита Солнца -> гелиоцентрическая Земля
        return -x, -y, -z
    return x, y, z


def planet_heliocentric_velocity(
    jd: float, name: str, dt_days: float = 0.005
) -> tuple[float, float, float]:
    """Скорость планеты, а.е./сут (центральная разность, ±dt_days).

    Точность ~1e-6 а.е./сут — за глаза для вывода кеплеровых элементов
    орбиты (solar_state_to_keplerian) при рисовании эллипса.
    """
    p1 = planet_heliocentric(jd + dt_days, name)
    p0 = planet_heliocentric(jd - dt_days, name)
    return tuple((a - b) / (2.0 * dt_days) for a, b in zip(p1, p0))


# ==================== КОМЕТЫ (MPC -> кеплерова механика) ====================


@dataclass(frozen=True)
class CometOrbit:
    """Оскулирующая кеплерова орбита кометы по MPC-элементам.

    :param e: эксцентриситет (>= 1 — гипербола/парабола-вектор).
    :param q: расстояние в перигелии, а.е. (> 0).
    :param i_deg: наклонение, градусы.
    :param node_deg: долгота восходящего узла Ω, градусы.
    :param peri_deg: аргумент перигелия ω, градусы.
    :param tp_jd: JD перигелия (TT).
    """

    e: float
    q: float
    i_deg: float
    node_deg: float
    peri_deg: float
    tp_jd: float

    @property
    def a(self) -> float:
        """Большая полуось, а.е. (отрицательна для гиперболы)."""
        if self.e == 1.0:
            raise ValueError("парабола e=1: большая полуось бесконечна")
        return self.q / (1.0 - self.e)

    @property
    def period_days(self) -> float | None:
        """Период обращения, сутки; None для гипербол/парабол."""
        if self.e >= 1.0:
            return None
        a = abs(self.a)
        return 2.0 * math.pi / (K_GAUSS / a ** 1.5)


def _solve_kepler_elliptic(M: float, e: float) -> float:
    """Эксцентрическая аномалия E (рад) из M (рад), e < 1. Ньютон.

    Стартовое приближение — как в astro/orbits.solve_kepler (Шлитер);
    ожидается M в [-π, π) (кометная ветка обёртывает сама).
    """
    E = M + e * math.sin(M) * (1.0 + e * math.cos(M))
    for _ in range(60):
        dE = (E - e * math.sin(E) - M) / (1.0 - e * math.cos(E))
        E -= dE
        if abs(dE) < 1e-12:
            break
    return E


def _solve_kepler_hyperbolic(M: float, e: float) -> float:
    """Гиперболическая аномалия H (рад) из M (рад), e > 1.

    Уравнение e·sinh(H) − H = M; f монотонно возрастает и выпукла при
    H > 0, поэтому Ньютон сходится с любого старта (первый шаг с H ≤ 0
    перебрасывает выше корня, далее монотонно сверху).
    """
    s = 1.0 if M >= 0.0 else -1.0
    H = s * math.asinh(abs(M) / e)
    for _ in range(80):
        f = e * math.sinh(H) - H - M
        df = e * math.cosh(H) - 1.0
        step = f / df
        H -= step
        if abs(step) < 1e-12 * max(1.0, abs(H)):
            break
    return H


def _rotate_orbital_to_ecliptic(
    xv: float, yv: float, i_deg: float, node_deg: float, peri_deg: float
) -> tuple[float, float, float]:
    """Поворот из орбитальной плоскости (перигелий на +x) в эклиптику:
    ω (вокруг z), i (вокруг x), Ω (вокруг z) — та же последовательность,
    что в astro/orbits.orbit_position_deg и solar_keplerian_to_cartesian.
    """
    n_r = math.radians(node_deg)
    i_r = math.radians(i_deg)
    w_r = math.radians(peri_deg)

    cw, sw = math.cos(w_r), math.sin(w_r)
    x1 = xv * cw - yv * sw
    y1 = xv * sw + yv * cw

    ci, si = math.cos(i_r), math.sin(i_r)
    x2 = x1
    y2 = y1 * ci
    z2 = y1 * si

    cn, sn = math.cos(n_r), math.sin(n_r)
    x = x2 * cn - y2 * sn
    y = x2 * sn + y2 * cn
    return x, y, z2


def comet_heliocentric(
    orbit: CometOrbit, jd: float
) -> tuple[float, float, float]:
    """Гелиоцентрическая позиция кометы, а.е., эклиптика «на дату».

    Эллипс (e < 1): уравнение Кеплера E − e·sinE = M,
    x = a(cosE − e), y = a·√(1−e²)·sinE.
    Гипербола (e > 1): e·sinhH − H = M, A = q/(e−1),
    x = A(e − coshH), y = A·√(e²−1)·sinhH, r = A(e·coshH − 1).
    """
    e = orbit.e
    if e == 1.0:
        raise ValueError("парабола e=1 не поддерживается")
    M = K_GAUSS * (jd - orbit.tp_jd) / abs(orbit.a) ** 1.5  # рад

    if e < 1.0:
        a = orbit.a
        Mw = (M + math.pi) % (2.0 * math.pi) - math.pi  # [-π, π)
        E = _solve_kepler_elliptic(Mw, e)
        xv = a * (math.cos(E) - e)
        yv = a * math.sqrt(1.0 - e * e) * math.sin(E)
    else:  # e > 1
        A = orbit.q / (e - 1.0)
        H = _solve_kepler_hyperbolic(M, e)
        xv = A * (e - math.cosh(H))
        yv = A * math.sqrt(e * e - 1.0) * math.sinh(H)

    return _rotate_orbital_to_ecliptic(
        xv, yv, orbit.i_deg, orbit.node_deg, orbit.peri_deg
    )


def comet_heliocentric_velocity(
    orbit: CometOrbit, jd: float, dt_days: float = 0.002
) -> tuple[float, float, float]:
    """Скорость кометы, а.е./сут (центральная разность)."""
    p1 = comet_heliocentric(orbit, jd + dt_days)
    p0 = comet_heliocentric(orbit, jd - dt_days)
    return tuple((a - b) / (2.0 * dt_days) for a, b in zip(p1, p0))


# ==================== ДАТЫ MPC ====================

_MPC_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11,
    "dec": 12,
}

#: MPC-дата вида «2024 Sept. 9.0 TT» / «1986 Feb 9.4».
_MPC_DATE_RE = re.compile(
    r"(\d{4})\s+([A-Za-z]{3,4})\.?\s+(\d{1,2}(?:\.\d+)?)"
)


def jd_from_calendar(year: int, month: int, day: float) -> float:
    """JD календарной даты (день — дробный, доля суток от 0h).

    Стандартная формула (Meeus, 7.1); UT≈TT — погрешность <70 c.
    """
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    return (
        int(365.25 * (year + 4716))
        + int(30.6001 * (month + 1))
        + day + b - 1524.5
    )


def mpc_date_to_jd(text: str) -> float:
    """JD из MPC-строки даты перигелия: «2024 Sept. 9.0 TT».

    Бросает ValueError, если дата не распознана.
    """
    m = _MPC_DATE_RE.search(text)
    if not m:
        raise ValueError(f"не разобрана MPC-дата: {text!r}")
    year = int(m.group(1))
    mon = _MPC_MONTHS.get(m.group(2).lower().rstrip("."))
    if mon is None:
        raise ValueError(f"неизвестный месяц в MPC-дате: {text!r}")
    return jd_from_calendar(year, mon, float(m.group(3)))