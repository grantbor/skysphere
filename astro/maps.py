# SPDX-License-Identifier: GPL-3.0-or-later
"""Генератор карт затмений: поле покрытия в equirectangular и изолинии.

Чистый Python (без bpy) — тестируется вне Blender. Проекция —
equirectangular (решение grant: универсальна для 2D и 3D):
    u = (lon + 180) / 360,  v = (90 − lat) / 180  (v = 0 — северный край).

Изолинии — marching squares по регулярной сетке lat/lon; узлы с
φ ≥ уровня считаются «внутри» (для уровня 0.0 — строго φ > 0, иначе
вся область «нет затмения» оказалась бы внутри и контур исчез).
Седловые точки (cases 5/10) разрешаются средним по ячейке.

Ограничения (задокументированы осознанно):
    - датайная линия (lon ±180) не склеивается: контуры, пересекающие
        её, обрываются на краях сетки (открытые цепочки);
    - интерполяция на ребре линейна по lat/lon — для equirect-параметров
        это точно; погрешность изолиний ~шаг сетки.
"""

from __future__ import annotations

import math

from .eclipse import (
    EARTH_FLATTENING,
    EARTH_RADIUS_EQ_KM,
    MOON_RADIUS_KM,
    coverage_fraction,
    delta_t_seconds,
    gmst_deg,
    sun_semidiam_deg,
)
from .eclipse import bodies_geocentric_vectors as _bodies_vectors

_J2000 = 2451545.0


# ---------------------------------------------------------------------------
# Проекция
# ---------------------------------------------------------------------------


def equirect_uv(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Географические координаты → параметры equirect-развёртки (u, v).

    u: 0 — западный край (lon −180), 1 — восточный (lon +180);
    v: 0 — северный полюс (lat +90), 1 — южный (lat −90).
    """
    return (lon_deg + 180.0) / 360.0, (90.0 - lat_deg) / 180.0


def uv_to_equirect(u: float, v: float) -> tuple[float, float]:
    """Обратная развёртка: (u, v) → (lat_deg, lon_deg)."""
    return 90.0 - 180.0 * v, 360.0 * u - 180.0


# ---------------------------------------------------------------------------
# Поле покрытия на сетке
# ---------------------------------------------------------------------------


def coverage_grid(
    jd_tt: float,
    step_deg: float = 0.5,
    delta_t: float | None = None,
) -> dict:
    """Глобальное поле покрытия Солнца Луной на equirect-сетке.

    Сетка: lat от +90 до −90 включительно, lon от −180 до +180 включительно,
    шаг step_deg; значения — доля диска Солнца, перекрытая Луной (0..1).

    :return: {"values": плоский список nlat×nlon (строки сверху вниз,
        строка = lat, столбец = lon), "nlat", "nlon", "step_deg",
        "jd_tt", "delta_t"}.

    Производительность: геоцентрические позиции тел и столбцовые
    тригонометрические константы GMST предвычислены; на точку — только
    топоцентрические векторы и формула перекрытия кругов.
    """
    if delta_t is None:
        year = 2000.0 + (jd_tt - _J2000) / 365.25
        delta_t = delta_t_seconds(year)
    jd_ut = jd_tt - delta_t / 86400.0
    theta_g = gmst_deg(jd_ut)

    sun_vec, moon_vec = _bodies_vectors(jd_tt)
    sx, sy, sz = sun_vec
    mx, my, mz = moon_vec

    nlon = int(round(360.0 / step_deg)) + 1
    nlat = int(round(180.0 / step_deg)) + 1

    # столбцы: местный звёздный угол θ = GMST + lon
    cos_t = [0.0] * nlon
    sin_t = [0.0] * nlon
    for j in range(nlon):
        th = math.radians(theta_g - 180.0 + j * step_deg)
        cos_t[j] = math.cos(th)
        sin_t[j] = math.sin(th)

    f1 = 1.0 - EARTH_FLATTENING
    a = EARTH_RADIUS_EQ_KM

    values: list[float] = []
    extend = values.extend
    for i in range(nlat):
        lat = 90.0 - i * step_deg
        # приведённая широта (эллипсоид WGS-84)
        u = math.atan(f1 * math.tan(math.radians(lat)))
        ox_base = a * math.cos(u)
        oz = a * f1 * math.sin(u)
        for j in range(nlon):
            ox = ox_base * cos_t[j]
            oy = ox_base * sin_t[j]
            # топоцентрические векторы Луны и Солнца
            vx = mx - ox
            vy = my - oy
            vz = mz - oz
            wx = sx - ox
            wy = sy - oy
            wz = sz - oz
            dm = math.sqrt(vx * vx + vy * vy + vz * vz)
            ds = math.sqrt(wx * wx + wy * wy + wz * wz)
            dot = (vx * wx + vy * wy + vz * wz) / (dm * ds)
            sep = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
            r_sun = sun_semidiam_deg(ds)
            r_moon = math.degrees(math.asin(MOON_RADIUS_KM / dm))
            extend((coverage_fraction(sep, r_sun, r_moon),))
    return {
        "values": values,
        "nlat": nlat,
        "nlon": nlon,
        "step_deg": step_deg,
        "jd_tt": jd_tt,
        "delta_t": delta_t,
    }


def grid_value(grid: dict, lat_deg: float, lon_deg: float) -> float:
    """Значение поля в ближайшем узле сетки (для проверок/выборки)."""
    step = grid["step_deg"]
    nlat, nlon = grid["nlat"], grid["nlon"]
    i = int(round((90.0 - lat_deg) / step))
    j = int(round((lon_deg + 180.0) / step))
    i = max(0, min(nlat - 1, i))
    j = max(0, min(nlon - 1, j))
    return grid["values"][i * nlon + j]


# ---------------------------------------------------------------------------
# Marching squares
# ---------------------------------------------------------------------------


def marching_squares(grid: dict, level: float) -> list[tuple]:
    """Изолинии φ = level как список сегментов ((lat1, lon1), (lat2, lon2)).

    Узлы со значением ≥ level «внутри» (для level == 0.0 — строго >).
    Седловые ячейки (cases 5 и 10) разрешаются средним по четырём углам.
    Вырожденные сегдеры (оба конца в одном узле, возможно на плато φ=1.0)
    отбрасываются.
    """
    values = grid["values"]
    nlat, nlon = grid["nlat"], grid["nlon"]
    step = grid["step_deg"]

    inside = (lambda v: v >= level) if level != 0.0 else (lambda v: v > level)

    def interp(v0: float, v1: float) -> float:
        # доля от v0 к v1, где поле пересекает level
        dv = v1 - v0
        if dv == 0.0:
            return 0.0
        t = (level - v0) / dv
        return 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)

    segments: list[tuple] = []
    for i in range(nlat - 1):
        lat0 = 90.0 - i * step
        lat1 = lat0 - step
        base = i * nlon
        for j in range(nlon - 1):
            va = values[base + j]
            vb = values[base + j + 1]
            vc = values[base + nlon + j + 1]
            vd = values[base + nlon + j]
            lon0 = -180.0 + j * step
            lon1 = lon0 + step
            case = (
                (1 if inside(va) else 0)
                | (2 if inside(vb) else 0)
                | (4 if inside(vc) else 0)
                | (8 if inside(vd) else 0)
            )
            if case == 0 or case == 15:
                continue
            # точки на рёбрах (линейная интерполяция по lat/lon)
            def top():
                t = interp(va, vb)
                return lat0, lon0 + t * step

            def right():
                t = interp(vb, vc)
                return lat0 - t * step, lon1

            def bottom():
                t = interp(vd, vc)
                return lat1, lon0 + t * step

            def left():
                t = interp(va, vd)
                return lat0 - t * step, lon0

            if case in (5, 10):
                # седло: решение по среднему
                center_inside = (va + vb + vc + vd) * 0.25 >= level
                if case == 5:
                    pairs = (
                        ((top, right), (bottom, left))
                        if center_inside
                        else ((top, left), (right, bottom))
                    )
                else:
                    pairs = (
                        ((top, left), (right, bottom))
                        if center_inside
                        else ((top, right), (bottom, left))
                    )
            else:
                table = {
                    1: ((top, left),),
                    2: ((top, right),),
                    3: ((left, right),),
                    4: ((right, bottom),),
                    6: ((top, bottom),),
                    7: ((left, bottom),),
                    8: ((left, bottom),),
                    9: ((top, bottom),),
                    11: ((right, bottom),),
                    12: ((left, right),),
                    13: ((top, right),),
                    14: ((top, left),),
                }
                pairs = table[case]
            for f1, f2 in pairs:
                p0, p1 = f1(), f2()
                # отбросить вырожденные сегменты (оба конца в одном узле)
                if abs(p0[0] - p1[0]) < 1e-12 and abs(p0[1] - p1[1]) < 1e-12:
                    continue
                segments.append((p0, p1))
    return segments


def assemble_loops(segments: list[tuple]) -> list[dict]:
    """Соединение сегментов изолиний в петли/цепочки.

    Концы сегментов на общем ребре ячеек вычисляются одинаково, поэтому
    сопоставление точное (с округлением ключей до 1e-9 для страховки).

    :return: список {"points": [(lat, lon), ...], "closed": bool};
        для замкнутых петель points[0] == points[-1].
    """
    eps = 1e-9

    def key(p: tuple) -> tuple:
        return (round(p[0] / eps), round(p[1] / eps))

    adj: dict[tuple, list] = {}
    for idx, (p0, p1) in enumerate(segments):
        adj.setdefault(key(p0), []).append((idx, 0))
        adj.setdefault(key(p1), []).append((idx, 1))

    used = [False] * len(segments)
    loops: list[dict] = []
    for start in range(len(segments)):
        if used[start]:
            continue
        used[start] = True
        p0, p1 = segments[start]
        chain = [p0, p1]
        # продолжение вперёд от последнего конца
        while True:
            nxt = None
            for idx, pos in adj.get(key(chain[-1]), ()):
                if not used[idx]:
                    nxt = (idx, pos)
                    break
            if nxt is None:
                break
            idx, pos = nxt
            used[idx] = True
            a, b = segments[idx]
            chain.append(b if pos == 0 else a)
        # продолжение назад от первого конца
        while True:
            nxt = None
            for idx, pos in adj.get(key(chain[0]), ()):
                if not used[idx]:
                    nxt = (idx, pos)
                    break
            if nxt is None:
                break
            idx, pos = nxt
            used[idx] = True
            a, b = segments[idx]
            chain.insert(0, a if pos == 0 else b)
        closed = key(chain[0]) == key(chain[-1])
        if closed:
            chain[-1] = chain[0]
        loops.append({"points": chain, "closed": closed})
    return loops


def contour_levels(levels: list[float] | None = None) -> list[float]:
    """Уровни изолиний по умолчанию: 1.0, 0.9, …, 0.1, 0.0 (доли диска)."""
    if levels is None:
        return [k / 10.0 for k in range(10, -1, -1)]
    return levels