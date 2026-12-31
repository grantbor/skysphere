# SPDX-License-Identifier: GPL-3.0-or-later
"""Преобразование координат: экваториальные <-> горизонтальные.

Соглашения:
    RA, Dec, часовой угол H — в градусах;
    азимут — от севера по часовой стрелке (восток = 90°);
    высота — над горизонтом, положительная вверх;
    параллактический угол — от вертикального круга к северу полюса мира.
"""

from __future__ import annotations

import math


def _deg(x: float) -> float:
    return math.degrees(x)


def _rad(x: float) -> float:
    return math.radians(x)


def hour_angle_deg(lst_deg: float, ra_deg: float) -> float:
    """Часовой угол H = LST − RA, в градусах [0, 360)."""
    return (lst_deg - ra_deg) % 360.0


def altaz_from_ha_deg(
    ha_deg: float, dec_deg: float, lat_deg: float
) -> tuple[float, float]:
    """Горизонтальные координаты из часового угла и склонения.

    :return: (азимут° [0,360), высота° [-90,90]).
    Формулы: Meeus, гл. 13 (азимут через юг, пересчёт к северу).
    """
    ha, dec, lat = _rad(ha_deg), _rad(dec_deg), _rad(lat_deg)
    sin_alt = math.sin(dec) * math.sin(lat) + math.cos(dec) * math.cos(lat) * math.cos(ha)
    sin_alt = max(-1.0, min(1.0, sin_alt))
    alt = math.asin(sin_alt)
    # Азимут от юга, к западу положительный (Meeus); переводим к северу.
    az_south = math.atan2(
        math.sin(ha),
        math.cos(ha) * math.sin(lat) - math.tan(dec) * math.cos(lat),
    )
    az = _deg(az_south) + 180.0
    return az % 360.0, _deg(alt)


def parallactic_angle_deg(ha_deg: float, dec_deg: float, lat_deg: float) -> float:
    """Параллактический угол q, градусы [0, 360).

    Угол между вертикальным кругом через объект и большим кругом к
    северному полюсу мира. Нужен для ориентации освещённого лимба Луны
    (зависит от широты и времени).

    Формула: tan q = sin H / (tan φ · cos δ − sin δ · cos H).

    Знак/конвенция: q — от вертикального круга к северу полюса мира,
    [0, 360). В боевом коде billboard'а Луны не используется (ориентация
    лимба берётся из направления на Солнце, gen/moon.py); функция
    оставлена как утилита с тестовым покрытием (tests/test_astro.py).
    """
    ha, dec, lat = _rad(ha_deg), _rad(dec_deg), _rad(lat_deg)
    q = math.atan2(
        math.sin(ha),
        math.tan(lat) * math.cos(dec) - math.sin(dec) * math.cos(ha),
    )
    return _deg(q) % 360.0


def altaz_to_unit_vector(az_deg: float, alt_deg: float) -> tuple[float, float, float]:
    """Единичный вектор в локальной системе ENU: x=восток, y=север, z=вверх.

    Используется генератором геометрии для размещения объектов на сфере.
    """
    az, alt = _rad(az_deg), _rad(alt_deg)
    cos_alt = math.cos(alt)
    return (
        cos_alt * math.sin(az),  # восток
        cos_alt * math.cos(az),  # север
        math.sin(alt),           # вверх
    )


def unit_vector_to_altaz(v: tuple[float, float, float]) -> tuple[float, float]:
    """Обратное преобразование: вектор ENU -> (азимут° [0,360), высота°)."""
    x, y, z = v
    length = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / length, y / length, z / length
    alt = _deg(math.asin(max(-1.0, min(1.0, z))))
    az = _deg(math.atan2(x, y)) % 360.0
    return az, alt