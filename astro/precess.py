# SPDX-License-Identifier: GPL-3.0-or-later
"""Приближённая прецессия J2000 <-> B1875.0 (FK4).

Модель: поворот системы координат вокруг северного полюса эклиптики
(J2000: RA 270°, Dec 90° − ε) на угол накопленной прецессии
φ = 50.29″/год · (2000 − 1875) ≈ 1.746°. В первом приближении это
и есть движение полюса экватора по конусу вокруг полюса эклиптики;
члены второго порядка (изменение наклонности, планетарная прецессия)
и систематическое смещение FK4/FK5 (~1″) опущены.

Точность на интервале 125 лет — десятые доли угловой минуты; сверялась
с 8 опорными парами таблицы 'out' VizieR VI/42 (tests/test_constellations.py).
Этого достаточно для Membership-тестов границам IAU: шаг границ
≥ 15′ в RA и ~0.5° в Dec.

Не использовать для высокоточной астрономии.
"""

from __future__ import annotations

import math

_EPOCH_B1875 = 1875.0
_EPOCH_J2000 = 2000.0
# общая прецессия в долготе, градусы в год
_PRECESSION_RATE_DEG_PER_YEAR = 50.29 / 3600.0
_OBLIQUITY_J2000_DEG = 23.4392911


def _ecliptic_pole() -> tuple[float, float, float]:
    """Северный полюс эклиптики в экваториальных координатах J2000."""
    eps = math.radians(_OBLIQUITY_J2000_DEG)
    # RA 270°: x = cos(dec)·cos(270°) = 0, y = cos(dec)·sin(270°) = −cos(dec)
    return (0.0, -math.sin(eps), math.cos(eps))


def _rotate(v: tuple[float, float, float],
            axis: tuple[float, float, float],
            angle_rad: float) -> tuple[float, float, float]:
    """Поворот вектора вокруг оси (формула Родрига, правая схема)."""
    x, y, z = v
    ax, ay, az = axis
    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)
    dot = ax * x + ay * y + az * z
    cross_x = ay * z - az * y
    cross_y = az * x - ax * z
    cross_z = ax * y - ay * x
    return (
        x * cos_a + cross_x * sin_a + ax * dot * (1.0 - cos_a),
        y * cos_a + cross_y * sin_a + ay * dot * (1.0 - cos_a),
        z * cos_a + cross_z * sin_a + az * dot * (1.0 - cos_a),
    )


def _to_cartesian(ra_deg: float, dec_deg: float) -> tuple[float, float, float]:
    ra = math.radians(ra_deg)
    dec = math.radians(dec_deg)
    cos_dec = math.cos(dec)
    return (cos_dec * math.cos(ra), cos_dec * math.sin(ra), math.sin(dec))


def _to_radec(v: tuple[float, float, float]) -> tuple[float, float]:
    x, y, z = v
    ra_deg = math.degrees(math.atan2(y, x)) % 360.0
    dec_deg = math.degrees(math.asin(max(-1.0, min(1.0, z))))
    return ra_deg, dec_deg


def _precession_angle_deg() -> float:
    return _PRECESSION_RATE_DEG_PER_YEAR * (_EPOCH_J2000 - _EPOCH_B1875)


def b1875_to_j2000(ra_deg: float, dec_deg: float) -> tuple[float, float]:
    """B1875.0 (FK4) → J2000/ICRS; поворот вокруг полюса эклиптики на +φ."""
    angle = math.radians(_precession_angle_deg())
    return _to_radec(_rotate(_to_cartesian(ra_deg, dec_deg), _ecliptic_pole(), angle))


def j2000_to_b1875(ra_deg: float, dec_deg: float) -> tuple[float, float]:
    """J2000/ICRS → B1875.0 (FK4); обратный поворот (−φ)."""
    angle = math.radians(-_precession_angle_deg())
    return _to_radec(_rotate(_to_cartesian(ra_deg, dec_deg), _ecliptic_pole(), angle))