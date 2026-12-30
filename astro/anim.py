# SPDX-License-Identifier: GPL-3.0-or-later
"""Анимация: чистая математика (этап 5).

Модельное время анимации: один полный оборот неба (звёздные сутки =
SIDEREAL_HOURS_PER_DAY средних солнечных часов) занимает
period_s секунд реального времени при текущем fps. Отсюда время на кадр
и угол поворота — одни и те же отображения используют драйвер вращения
(empty) и хэндлер обновления планет/Луны, поэтому звёзды и независимые
тела остаются согласованными при любом period/fps.
"""

from __future__ import annotations

import math

#: звёздные сутки в средних солнечных часах
SIDEREAL_HOURS_PER_DAY = 23.9344696


def pole_axis_enu(lat_deg: float) -> tuple[float, float, float]:
    """Направление северного полюса мира в ENU (= координаты Blender).

    Полюс мира: az = 0 (север), alt = широта φ. Единица:
    (0, cos φ, sin φ).
    """
    lat = math.radians(lat_deg)
    return (0.0, math.cos(lat), math.sin(lat))


def hours_per_frame(period_s: float, fps: int) -> float:
    """Модельное время (часы) на кадр анимации.

    Один оборот = period_s секунд = period_s × fps кадров =
    SIDEREAL_HOURS_PER_DAY модельных часов. period_s <= 0 или fps <= 0 →
    0.0 (статичное небо; деления на ноль нет).
    """
    if period_s <= 0.0 or fps <= 0:
        return 0.0
    return SIDEREAL_HOURS_PER_DAY / (period_s * fps)


def rotation_angle_rad(frame_delta: float, period_s: float, fps: int) -> float:
    """Угол поворота неба (рад) за frame_delta кадров.

    Знак: положительный — по часовой стрелке вокруг оси полюса мира,
    если смотреть с Земли на полюс (звёзды движутся против — см. знак
    драйвера в gen/). period_s <= 0 → 0.
    """
    if period_s <= 0.0 or fps <= 0:
        return 0.0
    return 2.0 * math.pi * frame_delta / (period_s * fps)