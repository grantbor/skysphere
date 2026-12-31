# SPDX-License-Identifier: GPL-3.0-or-later
"""Луна: позиция, фаза, ориентация освещённого лимба.

Методика: P. Schlyter (stjarnhimlen.se/comp/ppcomp.html) — кеплеровы
элементы Луны + 12 членов возмущений по долготе, 5 по широте, 2 по
расстоянию. Точность ~1-2 угловых минут — достаточно для сферы.

Координаты геоцентрические, «на дату» (equinox of date). Топоцентрическая
поправка (параллакс до 1°) не вводится: для воображаемой сферы радиусом
N метров смещение позиции Луны на ~1° не проявится, но при желании будет
добавлено на этапе 3 (формулы есть в исходной методике, раздел 13).
"""

from __future__ import annotations

import math

from .coords import altaz_from_ha_deg, altaz_to_unit_vector, hour_angle_deg
from .layout import celestial_to_position
from .orientation import look_basis, project_into_basis
from .orbits import (
    Orbit,
    ecliptic_to_equatorial_deg,
    equatorial_radec_deg,
    orbit_position_deg,
)
from .planets import (
    _rotate_ecliptic_z,
    day_number,
    obliquity_deg,
    precession_correction_deg,
    sun_geocentric_state,
)

#: Элементы Луны (Шлитер, раздел 4): a — в радиусах Земли.
_MOON_ELEMENTS = {
    "N": (125.1228, -0.0529538083),
    "i": (5.1454, 0.0),
    "w": (318.0634, 0.1643573223),
    "a": (60.2666, 0.0),
    "e": (0.054900, 0.0),
    "M": (115.3654, 13.0649929509),
}


def moon_geocentric_state(jd: float, epoch: float | None = None) -> dict:
    """Состояние Луны на юлианскую дату jd.

    :param epoch: если задана (напр. 2000.0), координаты переводятся
        в стандартную эпоху приближённым прецессионным поворотом.
    :return: {"ra_deg", "dec_deg", "distance_re"} — геоцентрические
        координаты и расстояние в радиусах Земли.
    """
    d = day_number(jd)
    orbit = Orbit(**{k: v[0] + v[1] * d for k, v in _MOON_ELEMENTS.items()})

    xh, yh, zh = orbit_position_deg(orbit)
    r = math.hypot(math.hypot(xh, yh), zh)
    lon = math.degrees(math.atan2(yh, xh))
    lat = math.degrees(math.atan2(zh, math.hypot(xh, yh)))

    # Возмущения (Шлитер, раздел 9): аргументы через средние элементы.
    lon, lat, r = _perturbations(d, lon, lat, r)

    lon_r, lat_r = math.radians(lon), math.radians(lat)
    x2 = r * math.cos(lon_r) * math.cos(lat_r)
    y2 = r * math.sin(lon_r) * math.cos(lat_r)
    z2 = r * math.sin(lat_r)
    if epoch is not None:
        x2, y2 = _rotate_ecliptic_z(
            x2, y2, precession_correction_deg(d, epoch)
        )
    xe, ye, ze = ecliptic_to_equatorial_deg(x2, y2, z2, obliquity_deg(d))
    ra, dec = equatorial_radec_deg(xe, ye, ze)
    return {"ra_deg": ra, "dec_deg": dec, "distance_re": r}


def _perturbations(d: float, lon: float, lat: float, r_re: float):
    """Возмущения Луны: 12 членов по долготе, 5 по широте, 2 по dist."""
    # Средние элементы для аргументов (Шлитер):
    ms = (356.0470 + 0.9856002585 * d) % 360.0          # M Солнца
    ws = 282.9404 + 4.70935e-5 * d                      # перигелий Солнца
    nm = (_MOON_ELEMENTS["N"][0] + _MOON_ELEMENTS["N"][1] * d) % 360.0
    wm = _MOON_ELEMENTS["w"][0] + _MOON_ELEMENTS["w"][1] * d
    mm = (_MOON_ELEMENTS["M"][0] + _MOON_ELEMENTS["M"][1] * d) % 360.0
    ls = (ms + ws) % 360.0                              # средняя долгота Солнца
    lm = (mm + wm + nm) % 360.0                        # средняя долгота Луны
    big_d = (lm - ls) % 360.0                          # D — средняя элонгация
    f = (lm - nm) % 360.0                              # аргумент широты

    def s(x_deg: float) -> float:
        return math.sin(math.radians(x_deg))

    def c(x_deg: float) -> float:
        return math.cos(math.radians(x_deg))

    # Долгота (градусы):
    d_lon = (
        -1.274 * s(mm - 2 * big_d)      # эвекция
        + 0.658 * s(2 * big_d)          # вариация
        - 0.186 * s(ms)                 # годовое уравнение
        - 0.059 * s(2 * mm - 2 * big_d)
        - 0.057 * s(mm - 2 * big_d + ms)
        + 0.053 * s(mm + 2 * big_d)
        + 0.046 * s(2 * big_d - ms)
        + 0.041 * s(mm - ms)
        - 0.035 * s(big_d)              # параллактическое уравнение
        - 0.031 * s(mm + ms)
        - 0.015 * s(2 * f - 2 * big_d)
        + 0.011 * s(mm - 4 * big_d)
    )
    # Широта (градусы):
    d_lat = (
        -0.173 * s(f - 2 * big_d)
        - 0.055 * s(mm - f - 2 * big_d)
        - 0.046 * s(mm + f - 2 * big_d)
        + 0.033 * s(f + 2 * big_d)
        + 0.017 * s(2 * mm + f)
    )
    # Расстояние (в радиусах Земли):
    d_r = -0.58 * c(mm - 2 * big_d) - 0.46 * c(2 * big_d)

    return lon + d_lon, lat + d_lat, r_re + d_r


def moon_phase_angle_deg(jd: float) -> float:
    """Угол фазы Луны (элонгация Луна–Солнце), градусы [0, 360).

    0° = новолуние, 180° = полнолуние. Считается по геоцентрическим
    RA/Dec Луны и Солнца (угловое расстояние между ними отсчитывается
    от направления на Солнце).
    """
    from .planets import sun_geocentric_radec_deg

    moon = moon_geocentric_state(jd)
    sun_ra, sun_dec = sun_geocentric_radec_deg(jd)

    def vec(ra_deg: float, dec_deg: float) -> tuple[float, float, float]:
        ra, dec = math.radians(ra_deg), math.radians(dec_deg)
        return (
            math.cos(dec) * math.cos(ra),
            math.cos(dec) * math.sin(ra),
            math.sin(dec),
        )

    vm = vec(moon["ra_deg"], moon["dec_deg"])
    vs = vec(sun_ra, sun_dec)
    # Угол между направлениями:
    cos_angle = max(-1.0, min(1.0, sum(a * b for a, b in zip(vm, vs))))
    angle = math.degrees(math.acos(cos_angle))  # 0..180
    # Знак: растущая Луна (восточнее Солнца по эклиптике) -> 0..180°,
    # убывающая -> 180..360°. Для растущей фазы векторное произведение
    # vm x vs по z-оси отрицательно, поэтому разворачиваем угол только
    # при cross_z > 0 (убывающая фаза).
    cross_z = vm[0] * vs[1] - vm[1] * vs[0]
    if cross_z > 0:
        angle = 360.0 - angle
    return angle % 360.0


def illuminated_fraction(jd: float) -> float:
    """Освещённая доля диска Луны [0, 1] (для справки/UI)."""
    phase = math.radians(moon_phase_angle_deg(jd))
    return (1.0 - math.cos(phase)) / 2.0


def moon_north_pole_radec_deg(jd: float) -> tuple[float, float]:
    """Направление северного полюса вращения Луны (RA/Dec, equinox of date).

    Полюс ⊥ орбитальной плоскости (нормаль по движению, правая рука):
    n̂_эклип = (sin i·sin N, −cos N·sin i, cos i). Берём текущие элементы
    Шлитера: узел N прецессирует (18.6-летний период) — учтён автоматически
    через его вековую скорость; наклонение i считаем постоянным (5.1454°).
    Собственное наклонение оси Луны к её орбите (~1.54°) не вводится:
    для визуальной ориентации текстуры достаточно (ошибка ≤ 1.5°;
    либрация ±7° — вне модели).
    """
    d = day_number(jd)
    inc = math.radians(_MOON_ELEMENTS["i"][0])
    node = math.radians(_MOON_ELEMENTS["N"][0] + _MOON_ELEMENTS["N"][1] * d)
    # Нормаль орбиты в эклиптических координатах Шлитера:
    nx = math.sin(node) * math.sin(inc)
    ny = -math.cos(node) * math.sin(inc)
    nz = math.cos(inc)
    xe, ye, ze = ecliptic_to_equatorial_deg(nx, ny, nz, obliquity_deg(d))
    return equatorial_radec_deg(xe, ye, ze)


def moon_orientation_basis(
    ra_deg: float, dec_deg: float, lst_deg: float, lat_deg: float, jd: float
) -> tuple:
    """Базис Луны: +X — из Луны в центр мира, +Z — на северный полюс Луны.

    :return: (x̂, ŷ, ẑ) — локальные оси Луны в мировых координатах ENU
        (X = восток, Y = север, Z = зенит; см. astro/layout).

    ẑ — направление северного полюса вращения Луны (moon_north_pole_radec_deg),
    спроецированное на плоскость ⊥ взгляду: доворот диска (position angle)
    получается физически корректным для выбранной точки и времени
    (grant, 2026-12: «поворот диска = реальное наклонение Луны»). Модельный
    полюс не учитывает либрацию и собственное наклонение оси (~1.5°).
    """
    # Направление на Луну (ENU-единичный) и взгляд в центр мира
    ha_moon = hour_angle_deg(lst_deg, ra_deg)
    az_moon, alt_moon = altaz_from_ha_deg(ha_moon, dec_deg, lat_deg)
    to_moon = altaz_to_unit_vector(az_moon, alt_moon)
    # «Верх»: северный полюс Луны в ENU
    ra_pole, dec_pole = moon_north_pole_radec_deg(jd)
    ha_pole = hour_angle_deg(lst_deg, ra_pole)
    az_pole, alt_pole = altaz_from_ha_deg(ha_pole, dec_pole, lat_deg)
    up_pole = altaz_to_unit_vector(az_pole, alt_pole)
    return look_basis(
        (-to_moon[0], -to_moon[1], -to_moon[2]), up_pole
    )


def sun_direction_object_frame(
    jd: float, lst_deg: float, lat_deg: float, basis
) -> tuple[float, float, float]:
    """Направление на Солнце в локальной системе Луны (для шейдера фазы).

    Геоцентрический единичный вектор «наблюдатель → Солнце» (RA/Dec →
    altaz → ENU, радиус 1.0). Направление Луна→Солнце отличается от
    наблюдатель→Солнце не более чем на параллакс Луны (≤ 1°) — для
    терминатора ничтожно.

    ВАЖНО (баг grant, 2026-12-31): нельзя считать хорду sun_pos −
    moon_pos между точками на сфере: в соединении (RA/Dec Луны и
    Солнца совпадают) вектор обращенияется в нуль, нормализация
    усиливает шум float'ов → SunDir flip'ается хаотично (освещение
    переключалось при «встрече» Луны и Солнца на орбите). Прямой
    вектор на Солнце определён всегда.
    """
    sun_state = sun_geocentric_state(jd)
    sun_unit = celestial_to_position(
        sun_state["ra_deg"], sun_state["dec_deg"], lst_deg, lat_deg, 1.0
    )
    return project_into_basis(basis, sun_unit)