# SPDX-License-Identifier: GPL-3.0-or-later
"""Эфемериды Солнца и планет по методике P. Schlyter.

Источник элементов и возмущений: stjarnhimlen.se/comp/ppcomp.html
(по мотивам van Flandern & Pulkkinen, 1980). Точность: доли угловой
минуты для Меркурия/Венеры/Марса, ~1' для внешних планет с учётом
возмущений Юпитера/Сатурна/Урана. Координаты — «на дату» (equinox of
date), что корректно для перевода в Az/Alt через LST данной даты.

Верификация: tests/test_ephemeris.py против JPL Horizons (DE441).
"""

from __future__ import annotations

import math

from .orbits import (
    Orbit,
    ecliptic_to_equatorial_deg,
    equatorial_radec_deg,
    orbit_position_deg,
)

#: «День 0» методики Шлитера: 1999 Dec 31.0 UT (JD 2451543.5).
#: Туториал, раздел 4: d = JD - 2451543.5 (контроль: 1990-04-19 0h UT -> -3543).
JD_DAY0 = 2451543.5

#: Элементы (значение, скорость за юлианский век) — Шлитер, раздел 4.
_PLANET_ELEMENTS: dict[str, dict[str, tuple[float, float]]] = {
    "mercury": {
        "N": (48.3313, 3.24587e-5), "i": (7.0047, 5.00e-8),
        "w": (29.1241, 1.01444e-5), "a": (0.387098, 0.0),
        "e": (0.205635, 5.59e-10), "M": (168.6562, 4.0923344368),
    },
    "venus": {
        "N": (76.6799, 2.46590e-5), "i": (3.3946, 2.75e-8),
        "w": (54.8910, 1.38374e-5), "a": (0.723330, 0.0),
        "e": (0.006773, -1.302e-9), "M": (48.0052, 1.6021302244),
    },
    "earth": {  # "Солнце" Шлитера = видимая орбита; гелиоцентрическое
        # положение Земли = -.
        "N": (0.0, 0.0), "i": (0.0, 0.0),
        "w": (282.9404, 4.70935e-5), "a": (1.000000, 0.0),
        "e": (0.016709, -1.151e-9), "M": (356.0470, 0.9856002585),
    },
    "mars": {
        "N": (49.5574, 2.11081e-5), "i": (1.8497, -1.78e-8),
        "w": (286.5016, 2.92961e-5), "a": (1.523688, 0.0),
        "e": (0.093405, 2.516e-9), "M": (18.6021, 0.5240207766),
    },
    "jupiter": {
        "N": (100.4542, 2.76854e-5), "i": (1.3030, -1.557e-7),
        "w": (273.8777, 1.64505e-5), "a": (5.20256, 0.0),
        "e": (0.048498, 4.469e-9), "M": (19.8950, 0.0830853001),
    },
    "saturn": {
        "N": (113.6634, 2.38980e-5), "i": (2.4886, -1.081e-7),
        "w": (339.3939, 2.97661e-5), "a": (9.55475, 0.0),
        "e": (0.055546, -9.499e-9), "M": (316.9670, 0.0334442282),
    },
    "uranus": {
        "N": (74.0005, 1.3978e-5), "i": (0.7733, 1.9e-8),
        "w": (96.6612, 3.0565e-5), "a": (19.18171, -1.55e-8),
        "e": (0.047318, 7.45e-9), "M": (142.5905, 0.011725806),
    },
    "neptune": {
        "N": (131.7806, 3.0173e-5), "i": (1.7700, -2.55e-7),
        "w": (272.8461, -6.027e-6), "a": (30.05826, 3.313e-8),
        "e": (0.008606, 2.15e-9), "M": (260.2471, 0.005995147),
    },
}

#: Имена планет для публичного API (порядок = порядок отображения в UI).
PLANETS: tuple[str, ...] = (
    "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune",
)

#: Все тела с элементами орбит, включая Землю (для гелиоцентрических
#: раскладок Солнечной системы — astro/ephemeris.py).
ALL_BODIES: tuple[str, ...] = PLANETS + ("earth",)

#: экваториальный радиус Солнца, км; астрономическая единица, км (IAU 2012)
SUN_RADIUS_KM = 695_700.0
AU_KM = 149_597_870.7


def day_number(jd: float) -> float:
    """«День Шлитера» d: сутки от 1999 Dec 31.0 UT."""
    return jd - JD_DAY0


def precession_correction_deg(d: float, epoch_year: float) -> float:
    """Поправка к долготе эклиптики на стандартную эпоху (Шлитер, раздел 8).

    Приблизительный перевод координат «на дату» в координаты заданной
    эпохи (2000.0 = J2000/ICRF) вращением вокруг полюса эклиптики.
    """
    return 3.82394e-5 * (365.2422 * (epoch_year - 2000.0) - d)


def _rotate_ecliptic_z(x: float, y: float, delta_deg: float) -> tuple[float, float]:
    """Поворот вокруг оси Z эклиптики (добавление delta к долготе)."""
    dl = math.radians(delta_deg)
    c, s = math.cos(dl), math.sin(dl)
    return x * c - y * s, x * s + y * c


def obliquity_deg(d: float) -> float:
    """Наклонение эклиптики, градусы (Шлитер, раздел 4)."""
    return 23.4393 - 3.563e-7 * d


def make_orbit(name: str, d: float) -> Orbit:
    """Элементы тела (ключ из ALL_BODIES) на «дне Шлитера» d."""
    try:
        table = _PLANET_ELEMENTS[name]
    except KeyError:
        raise KeyError(f"неизвестное тело: {name}") from None
    return Orbit(**{k: v[0] + v[1] * d for k, v in table.items()})


_make_orbit = make_orbit


def sun_geocentric_state(
    jd: float, epoch: float | None = None
) -> dict:
    """Состояние Солнца: {"ra_deg", "dec_deg", "distance_au"}.

    distance_au — геоцентрическое расстояние Земля–Солнце в а.е.
    (используется для углового диаметра: 0.983..1.017 в году →
    θ ≈ 0.542°..0.524°).

    :param epoch: если задана (напр. 2000.0), координаты переводятся
        в стандартную эпоху приближённым прецессионным поворотом.
    """
    d = day_number(jd)
    xs, ys, zs = orbit_position_deg(_make_orbit("earth", d))  # видимая орбита
    distance_au = math.hypot(xs, ys, zs)
    if epoch is not None:
        xs, ys = _rotate_ecliptic_z(xs, ys, precession_correction_deg(d, epoch))
    # орбита «Солнца» уже в плоскости эклиптики (z == 0); в экватор.
    xe, ye, ze = ecliptic_to_equatorial_deg(xs, ys, zs, obliquity_deg(d))
    ra, dec = equatorial_radec_deg(xe, ye, ze)
    return {"ra_deg": ra, "dec_deg": dec, "distance_au": distance_au}


def sun_geocentric_radec_deg(
    jd: float, epoch: float | None = None
) -> tuple[float, float]:
    """Геоцентрические RA/Dec Солнца (градусы)."""
    state = sun_geocentric_state(jd, epoch=epoch)
    return state["ra_deg"], state["dec_deg"]


def planet_geocentric_radec_deg(
    jd: float, name: str, epoch: float | None = None
) -> tuple[float, float]:
    """Геоцентрические RA/Dec планеты (градусы).

    :param name: ключ из planets.PLANETS
    :param epoch: если задана (напр. 2000.0), координаты переводятся
        в стандартную эпоху приближённым прецессионным поворотом.
    """
    if name not in PLANETS:
        raise KeyError(f"неизвестная планета: {name}")
    d = day_number(jd)
    ecl = obliquity_deg(d)

    xh, yh, zh = orbit_position_deg(_make_orbit(name, d))
    xs, ys, zs = orbit_position_deg(_make_orbit("earth", d))
    # xs,ys,zs — геоцентрическое Солнце (= -гелиоцентрическая Земля);
    # гелиоцентрическая Земля = -Sun:
    geocentric = (xh + xs, yh + ys, zh + zs)  # planet_helio - earth_helio

    # Возмущения по долготе эклиптики (Шлитер, разделы 9-10).
    lon = math.degrees(math.atan2(geocentric[1], geocentric[0])) % 360.0
    lat = math.degrees(math.atan2(geocentric[2], math.hypot(geocentric[0], geocentric[1])))
    r = math.hypot(math.hypot(geocentric[0], geocentric[1]), geocentric[2])
    lon = _apply_perturbations(name, d, lon)
    if name == "saturn":
        lat += _saturn_latitude_correction(d)
    lon_r, lat_r = math.radians(lon), math.radians(lat)
    x2 = r * math.cos(lon_r) * math.cos(lat_r)
    y2 = r * math.sin(lon_r) * math.cos(lat_r)
    z2 = r * math.sin(lat_r)
    if epoch is not None:
        x2, y2 = _rotate_ecliptic_z(
            x2, y2, precession_correction_deg(d, epoch)
        )
    xe, ye, ze = ecliptic_to_equatorial_deg(x2, y2, z2, ecl)
    return equatorial_radec_deg(xe, ye, ze)


def planet_positions_radec_deg(
    jd: float, epoch: float | None = None
) -> dict[str, tuple[float, float]]:
    """RA/Dec всех PLANETS на юлианскую дату: {имя: (ra_deg, dec_deg)}."""
    return {
        name: planet_geocentric_radec_deg(jd, name, epoch=epoch)
        for name in PLANETS
    }


def _mean_anomalies(d: float) -> dict[str, float]:
    """Средние аномалии Mj, Ms, Mu (градусы) для возмущений."""
    out = {}
    for name in ("jupiter", "saturn", "uranus"):
        o = _make_orbit(name, d)
        out[name] = o.M % 360.0
    return out


def _apply_perturbations(name: str, d: float, lon_deg: float) -> float:
    """Поправка к долготе эклиптики (градусы), Шлитер разделы 9-10."""
    if name not in ("jupiter", "saturn", "uranus"):
        return lon_deg
    m = _mean_anomalies(d)
    mj, ms = m["jupiter"], m["saturn"]
    if name == "jupiter":
        dl = (
            -0.332 * math.sin(math.radians(2 * mj - 5 * ms - 67.6))
            - 0.056 * math.sin(math.radians(2 * mj - 2 * ms + 21.0))
            + 0.042 * math.sin(math.radians(3 * mj - 5 * ms + 21.0))
            - 0.036 * math.sin(math.radians(mj - 2 * ms))
            + 0.022 * math.cos(math.radians(mj - ms))
            + 0.023 * math.sin(math.radians(2 * mj - 3 * ms + 52.0))
            - 0.016 * math.sin(math.radians(mj - 5 * ms - 69.0))
        )
    elif name == "saturn":
        dl = (
            0.812 * math.sin(math.radians(2 * mj - 5 * ms - 67.6))
            - 0.229 * math.cos(math.radians(2 * mj - 4 * ms - 2.0))
            + 0.119 * math.sin(math.radians(mj - 2 * ms - 3.0))
            + 0.046 * math.sin(math.radians(2 * mj - 6 * ms - 69.0))
            + 0.014 * math.sin(math.radians(mj - 3 * ms + 32.0))
        )
    else:  # uranus
        mu = m["uranus"]
        dl = (
            0.040 * math.sin(math.radians(ms - 2 * mu + 6.0))
            + 0.035 * math.sin(math.radians(ms - 3 * mu + 33.0))
            - 0.015 * math.sin(math.radians(mj - mu + 20.0))
        )
    return (lon_deg + dl) % 360.0


def _saturn_latitude_correction(d: float) -> float:
    """Поправка к широте эклиптики Сатурна (Шлитер, раздел 10)."""
    m = _mean_anomalies(d)
    mj, ms = m["jupiter"], m["saturn"]
    return (
        -0.020 * math.cos(math.radians(2 * mj - 4 * ms - 2.0))
        + 0.018 * math.sin(math.radians(2 * mj - 6 * ms - 49.0))
    )