# SPDX-License-Identifier: GPL-3.0-or-later
"""Точные эфемериды Солнца и Луны и расчёт затмений (методика Meeus).

Назначение: карты затмений (этап 4). Точность — уровень ~10 угловых секунд
по Луне, чего хватает для полос тотальности на земле (10″ ≈ 19 км смещения).

Источники (J. Meeus, "Astronomical Algorithms", 2nd ed.):
    - Луна: глава 47, усечённый ряд до 10″ (таблицы 47.A-47.I). Табличные
      члены транскрипированы через реализацию soniakeys/meeus (MIT License),
      сверены с примером 47.a книги (тесты).
    - Солнце: глава 25, low precision (~0.01°, пример 25.a в тестах).
    - Нутация: упрощённые формулы главы 22 (точность ~0.5″ по Δψ).
    - Средное наклонение: многочлен IAU 1980 (глава 22, формула 22.2).
    - GMST: стандартный многочлен (глава 12), точность ~0.1″ в нашем диапазоне.
    - ΔT: якорные наблюдаемые значения (NASA/Espenak) + линейная экстраполяция.

Временная шкала: все jd_* — юлианские даты TT (динамическое время).
Перевод UTC -> TT выполняет jd_tt_from_utc() через delta_t_seconds().

Топоцентрика считается ВЕКТОРНЫМ методом (геоцентрический вектор тела минус
вектор наблюдателя на эллипсоиде WGS-84) — без формул аугментации: угловой
радиус Луны автоматически получается из топоцентрического расстояния.
"""

from __future__ import annotations

import math

from .ephemeris import jd_from_calendar

#: астрономическая единица, км (IAU)
AU_KM = 149597870.7
#: большой полуось Земли WGS-84, км
EARTH_RADIUS_EQ_KM = 6378.137
#: сжатие Земли WGS-84
EARTH_FLATTENING = 1.0 / 295.23271282
#: радиус Луны, км (IAU)
MOON_RADIUS_KM = 1737.4
#: радиус Солнца, км (IAU 2012)
SUN_RADIUS_KM = 695700.0

_J2000 = 2451545.0


# ---------------------------------------------------------------------------
# Время: ΔT, GMST
# ---------------------------------------------------------------------------

#: якорные значения ΔT = TT − UT, секунды (наблюдаемые, NASA/Espenak)
_DELTA_T_ANCHORS = (
    (1970.0, 40.18),
    (1975.0, 45.48),
    (1980.0, 50.54),
    (1985.0, 54.34),
    (1990.0, 56.86),
    (1995.0, 60.79),
    (2000.0, 63.83),
    (2001.0, 64.09),
    (2002.0, 64.30),
    (2003.0, 64.47),
    (2004.0, 64.57),
    (2005.0, 64.69),
    (2006.0, 64.85),
    (2007.0, 65.15),
)

#: скорость экстраполяции после последнего якоря, с/год (2005→2007)
_DELTA_T_RATE = 0.23


def delta_t_seconds(year: float) -> float:
    """ΔT = TT − UT1 в секундах для года (дробный).

    Линейная интерполяция по наблюдаемым якорям NASA; после 2007 —
    линейная экстраполяция с последним наблюдаемым темпом (0.23 с/год).
    Неопределённость экстраполяции растёт со временем (~±1-2 с к 2030);
    для точной сверки с внешними источниками ΔT можно передать явно.
    """
    anchors = _DELTA_T_ANCHORS
    if year <= anchors[0][0]:
        return anchors[0][1]
    if year >= anchors[-1][0]:
        return anchors[-1][1] + _DELTA_T_RATE * (year - anchors[-1][0])
    for (y0, t0), (y1, t1) in zip(anchors, anchors[1:]):
        if y0 <= year <= y1:
            return t0 + (t1 - t0) * (year - y0) / (y1 - y0)
    raise AssertionError("недостижимо")  # pragma: no cover


def jd_tt_from_utc(
    year: int,
    month: int,
    day: int,
    hour: float = 0.0,
    minute: float = 0.0,
    second: float = 0.0,
    delta_t: float | None = None,
) -> float:
    """JD TT по календарным координатам UTC.

    :param delta_t: если None — оценка delta_t_seconds(year).
    """
    day_frac = (hour + minute / 60.0 + second / 3600.0) / 24.0
    jd_ut = jd_from_calendar(year, month, day + day_frac)
    if delta_t is None:
        delta_t = delta_t_seconds(year)
    return jd_ut + delta_t / 86400.0


def gmst_deg(jd_ut: float) -> float:
    """Звёздное время Гринвича, градусы, [0, 360). Аргумент — JD UT."""
    d = jd_ut - _J2000
    t = d / 36525.0
    g = 280.46061837 + 360.98564736629 * d + 0.000387933 * t * t
    g -= t * t * t / 38710000.0
    return g % 360.0


# ---------------------------------------------------------------------------
# Нутация и наклонение (Meeus, глава 22)
# ---------------------------------------------------------------------------


def mean_obliquity_deg(jd_tt: float) -> float:
    """Средное наклонение эклиптики ε₀, градусы (IAU 1980, формула 22.2)."""
    t = (jd_tt - _J2000) / 36525.0
    # 23°26′21.448″ в угловых секундах
    sec = 84381.448 + t * (-46.815 + t * (-0.00059 + t * 0.001813))
    return sec / 3600.0


def approx_nutation_deg(jd_tt: float) -> tuple[float, float]:
    """Упрощённая нутация: (Δψ, Δε), градусы. Точность ~0.5″ по Δψ.

    Аргументы: Ω — долгота восходящего узла Средней Луны, L — средняя
    долгота Солнца, N — средняя долгота Луны.
    """
    t = (jd_tt - _J2000) / 36525.0
    omega = math.radians(125.04452 - 1934.136261 * t)
    sun_l = math.radians(280.4665 + 36000.7698 * t)
    moon_l = math.radians(218.3165 + 481267.8813 * t)
    dpsi_sec = (
        -17.2 * math.sin(omega)
        - 1.32 * math.sin(2 * sun_l)
        - 0.23 * math.sin(2 * moon_l)
        + 0.21 * math.sin(2 * omega)
    )
    deps_sec = (
        9.2 * math.cos(omega)
        + 0.57 * math.cos(2 * sun_l)
        + 0.1 * math.cos(2 * moon_l)
        - 0.09 * math.cos(2 * omega)
    )
    return dpsi_sec / 3600.0, deps_sec / 3600.0


# ---------------------------------------------------------------------------
# Солнце (Meeus, глава 25, точность ~0.01°)
# ---------------------------------------------------------------------------


def sun_geocentric(jd_tt: float) -> dict:
    """Видимое геоцентрическое положение Солнца (кажущееся, истинный
    экватор на дату; включает поправки −0.00569° − 0.00478°·sin Ω).

    :return: {"ra_deg", "dec_deg", "lon_deg", "dist_au"}
    """
    t = (jd_tt - _J2000) / 36525.0
    l0 = 280.46646 + t * (36000.76983 + t * 0.0003032)  # средняя долгота
    m = math.radians(357.52911 + t * (35999.05029 - t * 0.0001537))
    e = 0.016708634 + t * (-0.000042037 - t * 0.0000001267)
    # уравнение центра, градусы (формула 25.2)
    c = (
        (1.914602 - t * (0.004817 + t * 0.000014)) * math.sin(m)
        + (0.019993 - 0.000101 * t) * math.sin(2 * m)
        + 0.000289 * math.sin(3 * m)
    )
    true_lon = l0 + c
    nu = m + math.radians(c)
    # расстояние, а.е. (формула 25.5)
    dist_au = 1.000001018 * (1 - e * e) / (1 + e * math.cos(nu))
    # кажущаяся долгота (поправки нутации и аберрации, формула 25.9)
    omega = math.radians(125.04 - 1934.136 * t)
    lon = true_lon - 0.00569 - 0.00478 * math.sin(omega)
    # истинный экватор на дату
    eps = mean_obliquity_deg(jd_tt) + 0.00256 * math.cos(omega)
    lon_r, eps_r = math.radians(lon), math.radians(eps)
    ra = math.degrees(
        math.atan2(math.cos(eps_r) * math.sin(lon_r), math.cos(lon_r))
    ) % 360.0
    dec = math.degrees(math.asin(math.sin(eps_r) * math.sin(lon_r)))
    return {"ra_deg": ra, "dec_deg": dec, "lon_deg": lon % 360.0, "dist_au": dist_au}


def sun_semidiam_deg(dist_km: float) -> float:
    """Угловой радиус Солнца, градусы, по топоцентрическому расстоянию."""
    return math.degrees(math.asin(SUN_RADIUS_KM / dist_km))


# ---------------------------------------------------------------------------
# Луна (Meeus, глава 47, усечённый ряд до 10″)
# ---------------------------------------------------------------------------

#: аргументы D, M, M', F: (D, M, Mp, F, сумма по долготе 1e-6°, сумма по
#: расстоянию 1e-3 км). Множитель экцентриситета E применяется по |M|:
#: 0 → 1, 1 → E, 2 → E². Таблицы транскрипированы по soniakeys/meeus (MIT).
_MOON_L_TABLE = (
    (0, 0, 1, 0, 6288774, -20905355),
    (2, 0, -1, 0, 1274027, -3699111),
    (2, 0, 0, 0, 658314, -2955968),
    (0, 0, 2, 0, 213618, -569925),
    (0, 1, 0, 0, -185116, 48888),
    (0, 0, 0, 2, -114332, -3149),
    (2, 0, -2, 0, 58793, 246158),
    (2, -1, -1, 0, 57066, -152138),
    (2, 0, 1, 0, 53322, -170733),
    (2, -1, 0, 0, 45758, -204586),
    (0, 1, -1, 0, -40923, -129620),
    (1, 0, 0, 0, -34720, 108743),
    (0, 1, 1, 0, -30383, 104755),
    (2, 0, 0, -2, 15327, 10321),
    (0, 0, 1, 2, -12528, 0),
    (0, 0, 1, -2, 10980, 79661),
    (4, 0, -1, 0, 10675, -34782),
    (0, 0, 3, 0, 10034, -23210),
    (4, 0, -2, 0, 8548, -21636),
    (2, 1, -1, 0, -7888, 24208),
    (2, 1, 0, 0, -6766, 30824),
    (1, 0, -1, 0, -5163, -8379),
    (1, 1, 0, 0, 4987, -16675),
    (2, -1, 1, 0, 4036, -12831),
    (2, 0, 2, 0, 3994, -10445),
    (4, 0, 0, 0, 3861, -11650),
    (2, 0, -3, 0, 3665, 14403),
    (0, 1, -2, 0, -2689, -7003),
    (2, 0, -1, 2, -2602, 0),
    (2, -1, -2, 0, 2390, 10056),
    (1, 0, 1, 0, -2348, 6322),
    (2, -2, 0, 0, 2236, -9884),
    (0, 1, 2, 0, -2120, 5751),
    (0, 2, 0, 0, -2069, 0),
    (2, -2, -1, 0, 2048, -4950),
    (2, 0, 1, -2, -1773, 4130),
    (2, 0, 0, 2, -1595, 0),
    (4, -1, -1, 0, 1215, -3958),
    (0, 0, 2, 2, -1110, 0),
    (3, 0, -1, 0, -892, 3258),
    (2, 1, 1, 0, -810, 2616),
    (4, -1, -2, 0, 759, -1897),
    (0, 2, -1, 0, -713, -2117),
    (2, 2, -1, 0, -700, 2354),
    (2, 1, -2, 0, 691, 0),
    (2, -1, 0, -2, 596, 0),
    (4, 0, 1, 0, 549, -1423),
    (0, 0, 4, 0, 537, -1117),
    (4, -1, 0, 0, 520, -1571),
    (1, 0, -2, 0, -487, -1739),
    (2, 1, 0, -2, -399, 0),
    (0, 0, 2, -2, -381, -4421),
    (1, 1, 1, 0, 351, 0),
    (3, 0, -2, 0, -340, 0),
    (4, 0, -3, 0, 330, 0),
    (2, -1, 2, 0, 327, 0),
    (0, 2, 1, 0, -323, 1165),
    (1, 1, -1, 0, 299, 0),
    (2, 0, 3, 0, 294, 0),
    (2, 0, -1, -2, 0, 8752),
)

#: члену таблицы по |M| соответствует множитель E^|M| (эксцентриситет)

#: таблица широты: (D, M, M', F, сумма по широте 1e-6°)
_MOON_B_TABLE = (
    (0, 0, 0, 1, 5128122),
    (0, 0, 1, 1, 280602),
    (0, 0, 1, -1, 277693),
    (2, 0, 0, -1, 173237),
    (2, 0, -1, 1, 55413),
    (2, 0, -1, -1, 46271),
    (2, 0, 0, 1, 32573),
    (0, 0, 2, 1, 17198),
    (2, 0, 1, -1, 9266),
    (0, 0, 2, -1, 8822),
    (2, -1, 0, -1, 8216),
    (2, 0, -2, -1, 4324),
    (2, 0, 1, 1, 4200),
    (2, 1, 0, -1, -3359),
    (2, -1, -1, 1, 2463),
    (2, -1, 0, 1, 2211),
    (2, -1, -1, -1, 2065),
    (0, 1, -1, -1, -1870),
    (4, 0, -1, -1, 1828),
    (0, 1, 0, 1, -1794),
    (0, 0, 0, 3, -1749),
    (0, 1, -1, 1, -1565),
    (1, 0, 0, 1, -1491),
    (0, 1, 1, 1, -1475),
    (0, 1, 1, -1, -1410),
    (0, 1, 0, -1, -1344),
    (1, 0, 0, -1, -1335),
    (0, 0, 3, 1, 1107),
    (4, 0, 0, -1, 1021),
    (4, 0, -1, 1, 833),
    (0, 0, 1, -3, 777),
    (4, 0, -2, 1, 671),
    (2, 0, 0, -3, 607),
    (2, 0, 2, -1, 596),
    (2, -1, 1, -1, 491),
    (2, 0, -2, 1, -451),
    (0, 0, 3, -1, 439),
    (2, 0, 2, 1, 422),
    (2, 0, -3, -1, 421),
    (2, 1, -1, 1, -366),
    (2, 1, 0, 1, -351),
    (4, 0, 0, 1, 331),
    (2, -1, 1, 1, 315),
    (2, -2, 0, -1, 302),
    (0, 0, 1, 3, -283),
    (2, 1, 1, -1, -229),
    (1, 1, 0, -1, 223),
    (1, 1, 0, 1, 223),
    (0, 1, -2, -1, -220),
    (2, 1, -1, -1, -220),
    (1, 0, 1, 1, -185),
    (2, -1, -2, -1, 181),
    (0, 1, 2, 1, -177),
    (4, 0, -2, -1, 176),
    (4, -1, -1, -1, 166),
    (1, 0, 1, -1, -164),
    (4, 0, 1, -1, 132),
    (1, 0, -1, -1, -119),
    (4, -1, 0, -1, 115),
    (2, -2, 0, 1, 107),
)


def moon_geocentric(jd_tt: float) -> dict:
    """Геоцентрическое положение Луны, среднее равноденствие на дату,
    БЕЗ нутации (Meeus, глава 47; точность ~10″).

    :return: {"lon_deg", "lat_deg", "dist_km"} — эклиптические координаты.
    """
    t = (jd_tt - _J2000) / 36525.0

    def horner(*coeffs: float) -> float:
        r = coeffs[-1]
        for c in reversed(coeffs[:-1]):
            r = c + t * r
        return r

    # большие аргументы (формулы 47.1)
    big_d = math.radians(horner(297.8501921, 445267.1114034, -0.0018819,
                                 1 / 545868, -1 / 113065000))
    big_m = math.radians(horner(357.5291092, 35999.0502909, -0.0001535,
                                1 / 24490000))
    big_mp = math.radians(horner(134.9633964, 477198.8675055, 0.0087414,
                                 1 / 69699, -1 / 14712000))
    big_f = math.radians(horner(93.272095, 483202.0175233, -0.0036539,
                                -1 / 3526000, 1 / 863310000))
    # средняя долгота Луны L'
    mean_lon = horner(218.3164477, 481267.88123421, -0.0015786,
                      1 / 538841, -1 / 65194000)
    # дополнительные члены A1, A2, A3 (формула 47.3)
    a1 = math.radians(119.75 + 131.849 * t)
    a2 = math.radians(53.09 + 479264.29 * t)
    a3 = math.radians(313.45 + 481266.484 * t)
    # эксцентриситет и его степени
    e = horner(1.0, -0.002516, -0.0000074)
    e2 = e * e

    sum_l = (
        3958 * math.sin(a1)
        + 1962 * math.sin(math.radians(mean_lon) - big_f)
        + 318 * math.sin(a2)
    )
    sum_r = 0.0
    sum_b = (
        -2235 * math.sin(math.radians(mean_lon))
        + 382 * math.sin(a3)
        + 175 * math.sin(a1 - big_f)
        + 175 * math.sin(a1 + big_f)
        + 127 * math.sin(math.radians(mean_lon) - big_mp)
        - 115 * math.sin(math.radians(mean_lon) + big_mp)
    )

    for d, m, mp, f, sl, sr in _MOON_L_TABLE:
        arg = d * big_d + m * big_m + mp * big_mp + f * big_f
        s, c = math.sin(arg), math.cos(arg)
        factor = 1.0 if m == 0 else (e if abs(m) == 1 else e2)
        sum_l += sl * s * factor
        sum_r += sr * c * factor

    for d, m, mp, f, sb in _MOON_B_TABLE:
        arg = d * big_d + m * big_m + mp * big_mp + f * big_f
        s = math.sin(arg)
        factor = 1.0 if m == 0 else (e if abs(m) == 1 else e2)
        sum_b += sb * s * factor

    lon = (mean_lon + sum_l * 1e-6) % 360.0
    lat = sum_b * 1e-6
    dist_km = 385000.56 + sum_r * 1e-3
    return {"lon_deg": lon, "lat_deg": lat, "dist_km": dist_km}


def moon_apparent(jd_tt: float) -> dict:
    """Видимое геоцентрическое положение Луны: + нутация, истинный
    экватор на дату (экваториальные координаты).

    :return: {"ra_deg", "dec_deg", "dist_km"}
    """
    geo = moon_geocentric(jd_tt)
    dpsi, deps = approx_nutation_deg(jd_tt)
    lon = math.radians(geo["lon_deg"] + dpsi)
    lat = math.radians(geo["lat_deg"])
    eps = math.radians(mean_obliquity_deg(jd_tt) + deps)
    sin_lat, cos_lat = math.sin(lat), math.cos(lat)
    sin_lon, cos_lon = math.sin(lon), math.cos(lon)
    dec = math.asin(sin_lat * math.cos(eps) + cos_lat * math.sin(eps) * sin_lon)
    ra = math.atan2(
        sin_lon * math.cos(eps) - math.tan(lat) * math.sin(eps), cos_lon
    )
    return {
        "ra_deg": math.degrees(ra) % 360.0,
        "dec_deg": math.degrees(dec),
        "dist_km": geo["dist_km"],
    }


def moon_parallax_deg(dist_km: float) -> float:
    """Экваториальный горизонтальный параллакс Луны, градусы (формула 47.7)."""
    return math.degrees(math.asin(EARTH_RADIUS_EQ_KM / dist_km))


# ---------------------------------------------------------------------------
# Топоцентрика (векторный метод, эллипсоид WGS-84)
# ---------------------------------------------------------------------------


def _observer_vector_km(
    lat_deg: float, lon_deg: float, theta_deg: float, elev_m: float = 0.0
) -> tuple[float, float, float]:
    """Вектор наблюдателя в геоцентрических экваториальных координатах, км.

    :param theta_deg: местное звёздное время (GMST + долгота), градусы.
    :param elev_m: высота над уровнем моря, метры (радиальное смещение).
    """
    phi = math.radians(lat_deg)
    f = EARTH_FLATTENING
    # приведённая широта: tan u = (1 − f)·tan φ
    u = math.atan((1.0 - f) * math.tan(phi))
    # точка на эллипсоиде: X = a·cos u, Z = a·(1 − f)·sin u
    x_merid = EARTH_RADIUS_EQ_KM * math.cos(u)
    z = EARTH_RADIUS_EQ_KM * (1.0 - f) * math.sin(u)
    if elev_m:
        r = math.hypot(x_merid, z)
        k = (r + elev_m / 1000.0) / r
        x_merid *= k
        z *= k
    theta = math.radians(theta_deg)
    return x_merid * math.cos(theta), x_merid * math.sin(theta), z


def topocentric_state(
    ra_deg: float,
    dec_deg: float,
    dist_km: float,
    jd_tt: float,
    lat_deg: float,
    lon_deg: float,
    elev_m: float = 0.0,
    delta_t: float | None = None,
) -> dict:
    """Топоцентрические координаты тела (геоцентрические RA/Dec/расстояние
    минус вектор наблюдателя на эллипсоиде).

    :param jd_tt: юлианская дата TT.
    :param lat_deg: геодетическая широта, градусы (север > 0).
    :param lon_deg: геодетическая долгота, градусы (восток > 0).
    :param delta_t: ΔT, с; если None — оценка delta_t_seconds().
    :return: {"ra_deg", "dec_deg", "dist_km"}
    """
    if delta_t is None:
        year = 2000.0 + (jd_tt - _J2000) / 365.25
        delta_t = delta_t_seconds(year)
    jd_ut = jd_tt - delta_t / 86400.0
    theta = gmst_deg(jd_ut) + lon_deg

    ra, dec = math.radians(ra_deg), math.radians(dec_deg)
    geo = (
        dist_km * math.cos(dec) * math.cos(ra),
        dist_km * math.cos(dec) * math.sin(ra),
        dist_km * math.sin(dec),
    )
    ox, oy, oz = _observer_vector_km(lat_deg, lon_deg, theta, elev_m)
    vx, vy, vz = geo[0] - ox, geo[1] - oy, geo[2] - oz
    d = math.sqrt(vx * vx + vy * vy + vz * vz)
    return {
        "ra_deg": math.degrees(math.atan2(vy, vx)) % 360.0,
        "dec_deg": math.degrees(math.asin(vz / d)),
        "dist_km": d,
    }


# ---------------------------------------------------------------------------
# Покрытие дисков и покрытие Солнца Луной
# ---------------------------------------------------------------------------


def coverage_fraction(
    sep_deg: float, r_sun_deg: float, r_moon_deg: float
) -> float:
    """Доля видимого диска Солнца, перекрытая диском Луны, 0..1.

    :param sep_deg: угльное расстояние между центрами, градусы.
    :param r_sun_deg: угловой радиус Солнца, градусы.
    :param r_moon_deg: угловой радиус Луны, градусы.

    Частные случаи: полное покрытие (d ≤ s − a) → 1.0; кольцеобразное
    (d ≤ a − s) → (s/a)²; отсутствие контакта (d ≥ a + s) → 0.
    """
    a = math.radians(r_sun_deg)
    s = math.radians(r_moon_deg)
    d = math.radians(sep_deg)
    if d >= a + s:
        return 0.0
    if d <= s - a:
        return 1.0  # Луна полностью закрывает Солнце
    if d <= a - s:
        # Солнце целиком вне Луны, но Луна внутри диска Солнца (кольцо)
        return (s / a) ** 2
    # пересечение двух кругов
    cos_alpha = (d * d + a * a - s * s) / (2.0 * d * a)
    cos_beta = (d * d + s * s - a * a) / (2.0 * d * s)
    alpha = math.acos(max(-1.0, min(1.0, cos_alpha)))
    beta = math.acos(max(-1.0, min(1.0, cos_beta)))
    area = (
        a * a * alpha
        + s * s * beta
        - 0.5 * math.sqrt(
            max(0.0, (-d + a + s) * (d + a - s) * (d - a + s) * (d + a + s))
        )
    )
    return area / (math.pi * a * a)


def bodies_geocentric_vectors(jd_tt: float) -> tuple[tuple, tuple]:
    """Геоцентрические экваториальные прямоугольные координаты (км) центров
    Солнца и Луны: (sun_vec, moon_vec); Луна — видимая позиция (с нутацией).

    Основа для быстрого расчёта поля покрытия на сетке (astro/maps.py).
    """
    sun = sun_geocentric(jd_tt)
    moon = moon_apparent(jd_tt)

    def vec(ra_deg, dec_deg, dist_km):
        ra, dec = math.radians(ra_deg), math.radians(dec_deg)
        return (
            dist_km * math.cos(dec) * math.cos(ra),
            dist_km * math.cos(dec) * math.sin(ra),
            dist_km * math.sin(dec),
        )

    sun_vec = vec(sun["ra_deg"], sun["dec_deg"], sun["dist_au"] * AU_KM)
    moon_vec = vec(moon["ra_deg"], moon["dec_deg"], moon["dist_km"])
    return sun_vec, moon_vec


def _shadow_axis_geometry(jd_tt: float) -> tuple[tuple, tuple]:
    """(позиция центра Луны, единичное направление Солнце→Луна), км.

    Осью тени называем прямую через центр Луны вдоль направления
    Солнце→Луна (тень направлена от Солнца через Луну к Земле).
    """
    sun_vec, moon_vec = bodies_geocentric_vectors(jd_tt)
    ux = moon_vec[0] - sun_vec[0]
    uy = moon_vec[1] - sun_vec[1]
    uz = moon_vec[2] - sun_vec[2]
    nu = math.sqrt(ux * ux + uy * uy + uz * uz)
    return moon_vec, (ux / nu, uy / nu, uz / nu)


def shadow_axis_distance_km(jd_tt: float) -> float:
    """Расстояние от центра Земли до оси тени, км.

    Минимум этой функции по времени — момент наибольшей фазы затмения
    (greatest eclipse): тень проходит ближе всего к центру Земли.
    Величина геоцентрическая, от наблюдателя не зависит.
    """
    (mx, my, mz), (ux, uy, uz) = _shadow_axis_geometry(jd_tt)
    # |P − (P·u)u| == |cross(P, u)| для единичного u
    cx = my * uz - mz * uy
    cy = mz * ux - mx * uz
    cz = mx * uy - my * ux
    return math.sqrt(cx * cx + cy * cy + cz * cz)


def shadow_axis_ground_point(
    jd_tt: float, delta_t: float | None = None
) -> dict | None:
    """Точка пересечения оси тени с поверхностью (сферической) Земли.

    :return: None, если ось не пересекает Землю; иначе {"lat_deg", "lon_deg"}
        (географические координаты, долгота восток > 0).
    """
    (mx, my, mz), (ux, uy, uz) = _shadow_axis_geometry(jd_tt)
    r = EARTH_RADIUS_EQ_KM
    b = mx * ux + my * uy + mz * uz
    c = mx * mx + my * my + mz * mz - r * r
    disc = b * b - c
    if disc < 0.0:
        return None
    # ближний корень (ось идёт от Луны к Земле, P·u < 0)
    s = -b - math.sqrt(disc)
    x, y, z = mx + s * ux, my + s * uy, mz + s * uz
    if delta_t is None:
        year = 2000.0 + (jd_tt - _J2000) / 365.25
        delta_t = delta_t_seconds(year)
    jd_ut = jd_tt - delta_t / 86400.0
    lon = (math.degrees(math.atan2(y, x)) - gmst_deg(jd_ut) + 180.0) % 360.0 - 180.0
    lat = math.degrees(math.asin(max(-1.0, min(1.0, z / r))))
    return {"lat_deg": lat, "lon_deg": lon}


def solar_coverage(
    jd_tt: float,
    lat_deg: float,
    lon_deg: float,
    elev_m: float = 0.0,
    delta_t: float | None = None,
) -> dict:
    """Покрытие Солнца Луной в момент jd_tt из точки (lat, lon).

    :return: {"coverage", "separation_deg", "sun_semidiam_deg",
              "moon_semidiam_deg"} — coverage 0..1 (доля площади диска).
    """
    sun_geo = sun_geocentric(jd_tt)
    sun_topo = topocentric_state(
        sun_geo["ra_deg"], sun_geo["dec_deg"],
        sun_geo["dist_au"] * AU_KM, jd_tt, lat_deg, lon_deg, elev_m, delta_t,
    )
    moon_geo_app = moon_apparent(jd_tt)
    moon_topo = topocentric_state(
        moon_geo_app["ra_deg"], moon_geo_app["dec_deg"], moon_geo_app["dist_km"],
        jd_tt, lat_deg, lon_deg, elev_m, delta_t,
    )
    # угловое расстояние между топоцентрическими позициями
    ra1, dec1 = math.radians(sun_topo["ra_deg"]), math.radians(sun_topo["dec_deg"])
    ra2, dec2 = math.radians(moon_topo["ra_deg"]), math.radians(moon_topo["dec_deg"])
    dot = (
        math.sin(dec1) * math.sin(dec2)
        + math.cos(dec1) * math.cos(dec2) * math.cos(ra1 - ra2)
    )
    sep = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
    r_sun = sun_semidiam_deg(sun_topo["dist_km"])
    r_moon = math.degrees(math.asin(MOON_RADIUS_KM / moon_topo["dist_km"]))
    return {
        "coverage": coverage_fraction(sep, r_sun, r_moon),
        "separation_deg": sep,
        "sun_semidiam_deg": r_sun,
        "moon_semidiam_deg": r_moon,
    }