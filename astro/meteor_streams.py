# SPDX-License-Identifier: GPL-3.0-or-later
"""Метеорные потоки: каталог и кеплерова механика частиц (модуль Meteor Showers).

Референс-визуализация: meteorshowers.org (Ian Webster; орбиты — NASA CAMS /
Peter Jenniskens, SETI Institute). bundled-каталог: data/meteors/showers.json
(12 главных потоков; регенерация — tools/fetch_meteor_showers.py).

Модель потока (как на референсе): орбита родителя (кометы/астероида)
трактуется как CometOrbit (astro/ephemeris — та же кеплерова механика,
что и для комет Solar System). Частицы — стратифицированные по средней
аномалии M0 (равномерно по орбите) с гауссовой дисперсией элементов
(a_rel — тянет «растекание» потока вдоль орбиты при эволюции, т.к. у
частиц с разным a разные периоды; e_abs, угловая — «толщину трубки»).
Каждая частица дальше propagируется НЕЗАВИСИМО по своей кеплеровой
орбите — физически честно, без отдельной логики.

Совпадение координат с Solar System гарантировано структурно: поток
проходит тот же конвейер, что и комета (CometOrbit → comet_heliocentric
→ ecliptic_rotation_matrix → z_scale). Матрица поворота эклиптики —
здесь в чистом Python (единственный источник правды; solarsystem
обёртывает её в numpy — см. этап 4b).

Чистый Python без bpy — тестируется из корня репозитория.
"""

from __future__ import annotations

import json
import math
import os
import random
from dataclasses import dataclass

from .ephemeris import K_GAUSS, CometOrbit, comet_heliocentric

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOWERS_JSON = os.path.join(_REPO_ROOT, "data", "meteors", "showers.json")

#: Наклонение эклиптики, градусы (та же константа, что в
#: solarsystem/solar_system.py: solar_get_ecliptic_rotation_matrix).
OBLIQUITY_DEG = 23.4392911


# ==================== КАТАЛОГ ПОТОКОВ ====================


@dataclass(frozen=True)
class ShowerEntry:
    """Один метеорный поток из data/meteors/showers.json.

    :param date: дата пика «MMDD» (единый формат Cosmos, как YYYYMMDD
        без года — пика достаточно месяц+день).
    :param orbit: орбита родительского тела с tp_jd, выведенной из
        (epoch, ma) каталога: M(epoch) = ma  ⇒
        tp = epoch − ma_rad·|a|^1.5 / K_GAUSS.
    """

    name: str
    iau_number: int
    peak: str
    date: str
    source_type: str
    source_name: str
    orbit: CometOrbit


def _catalog_orbit_to_comet_orbit(raw: dict) -> CometOrbit:
    """Элементы каталога (JPL-стиль) → CometOrbit с tp из (epoch, ma)."""
    a = float(raw["a"])
    e = float(raw["e"])
    epoch = float(raw["epoch"])
    ma_deg = float(raw["ma"])
    if a <= 0.0:
        raise ValueError(f"отрицательная/нулевая большая полуось: {a}")
    if e >= 1.0:
        raise ValueError(f"поток должен быть связан (e < 1), получено e={e}")
    tp_jd = epoch - math.radians(ma_deg) * abs(a) ** 1.5 / K_GAUSS
    return CometOrbit(
        e=e,
        q=float(raw["q"]),
        i_deg=float(raw["i"]),
        node_deg=float(raw["om"]),
        peri_deg=float(raw["w"]),
        tp_jd=tp_jd,
    )


def load_showers(path: str = SHOWERS_JSON) -> list[ShowerEntry]:
    """Загрузка bundled-каталога потоков (отсортирован по iau_number)."""
    with open(path, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    entries = []
    for raw in doc["showers"]:
        entries.append(
            ShowerEntry(
                name=raw["name"],
                iau_number=int(raw["iau_number"]),
                peak=raw.get("peak", ""),
                date=raw.get("date", ""),
                source_type=raw.get("source_type", ""),
                source_name=raw.get("source_name", ""),
                orbit=_catalog_orbit_to_comet_orbit(raw["orbit"]),
            )
        )
    entries.sort(key=lambda s: s.iau_number)
    return entries


# ==================== СЦЕННЫЙ TRANSFORM (общий с Solar System) ====================


def ecliptic_rotation_matrix() -> tuple[float, ...]:
    """Поворот J2000 → эклиптика «на дату» (Rx(−ε)), 3×3 по строкам.

    Побайтово та же матрица, что solar_get_ecliptic_rotation_matrix()
    в solarsystem/solar_system.py (единственный источник правды —
    solarsystem импортирует эту функцию и оборачивает в numpy).
    """
    obliq = math.radians(OBLIQUITY_DEG)
    c, s = math.cos(-obliq), math.sin(-obliq)
    return (1.0, 0.0, 0.0, 0.0, c, -s, 0.0, s, c)


def rotate_ecliptic(
    pos: tuple[float, float, float],
    matrix: tuple[float, ...],
) -> tuple[float, float, float]:
    """Умножение вектора на матрицу поворота (строки 3×3)."""
    x, y, z = pos
    m = matrix
    return (
        m[0] * x + m[1] * y + m[2] * z,
        m[3] * x + m[4] * y + m[5] * z,
        m[6] * x + m[7] * y + m[8] * z,
    )


def to_scene(
    pos: tuple[float, float, float],
    z_scale: float,
    rot_matrix: tuple[float, ...] | None = None,
) -> tuple[float, float, float]:
    """Гелиоцентрическая позиция (а.е.) → координаты сцены Blender.

    Ровно тот же transform, что в Solar System (solar_setup_animation /
    solar_create_3d_orbit): 1 а.е. = 1 юнит Blender, z × z_scale,
    опциональный поворот эклиптики. Совпадение систем координат
    модулей гарантировано общим кодом, а не дублированием.
    """
    if rot_matrix is not None:
        pos = rotate_ecliptic(pos, rot_matrix)
    x, y, z = pos
    return (x, y, z * z_scale)


# ==================== ЧАСТИЦЫ ПОТОКА ====================


@dataclass(frozen=True)
class StreamSpread:
    """Дисперсия элементов частиц вокруг орбиты родителя.

    Дисперсия задаётся в (a, q) — а не в (a, e): скорость выброса
    метеороида мала сравнительно с орбитальной, поэтому перигелий q
    частиц почти совпадает с родительским (абсолютная дисперсия e
    уничтожала q у высоконаклонённых/высокоэксцентриситетных потоков:
    e₀=0.963 + 2σ → q схлопывался до 0.13 а.е. — грабли 2026-12-31).
    Эксцентриситет частицы производна: e = 1 − q/a.

    :param a_rel: σ относительного отклонения большой полуоси (безразм.).
        Главная причина «растекания» потока ВДОЛЬ орбиты: частицы с
        разным a имеют разные периоды и разбегаются по фазе со временем
        (phase mixing) — именно этот эффект показывает референс.
    :param q_rel: σ относительного отклонения перигелия (безразм.).
    :param angle_deg: σ отклонения угловых элементов (i, Ω, ω), градусы
        — «толщина трубки» потока.
    """

    a_rel: float = 0.01
    q_rel: float = 0.005
    angle_deg: float = 1.0


def mean_anomaly_deg(orbit: CometOrbit, jd: float) -> float:
    """Средняя аномалия частицы, градусы [0, 360)."""
    n = K_GAUSS / abs(orbit.a) ** 1.5  # рад/сут
    return math.degrees((n * (jd - orbit.tp_jd)) % (2.0 * math.pi))


def sample_particles(
    orbit: CometOrbit,
    count: int,
    spread: StreamSpread = StreamSpread(),
    seed: int = 0,
) -> list[CometOrbit]:
    """Сэмплировать частицы потока вокруг орбиты родителя.

    Фаза M0 стратифицирована (равномерные ячейки 360°/count — без RNG,
    без скученностей); дисперсия элементов — гауссова, детерминированная
    seed'ом (random.Random). эксцентриситет частиц удерживается в
    [0, 0.995] (связанные орбиты, сходимость решателя Кеплера).

    :return: список CometOrbit; tp_jd каждой частицы сдвинут так, что
        M(tp_i) = M0_i — позиции дальше считаются тем же
        comet_heliocentric, что и для комет.
    """
    if count <= 0:
        return []
    if orbit.e >= 1.0:
        raise ValueError("поток строится только вокруг связанной орбиты")
    rng = random.Random(seed)
    a0, q0 = orbit.a, orbit.q
    particles: list[CometOrbit] = []
    for k in range(count):
        m0_deg = 360.0 * (k + 0.5) / count
        a = a0 * (1.0 + spread.a_rel * rng.gauss(0.0, 1.0))
        q = q0 * (1.0 + spread.q_rel * rng.gauss(0.0, 1.0))
        a = max(a, q * 1.0001)  # защита: a ≥ q (e ≥ 0)
        e = min(max(1.0 - q / a, 0.0), 0.995)
        i_deg = orbit.i_deg + spread.angle_deg * rng.gauss(0.0, 1.0)
        node_deg = orbit.node_deg + spread.angle_deg * rng.gauss(0.0, 1.0)
        peri_deg = orbit.peri_deg + spread.angle_deg * rng.gauss(0.0, 1.0)
        tp_jd = orbit.tp_jd - math.radians(m0_deg) * abs(a) ** 1.5 / K_GAUSS
        particles.append(
            CometOrbit(
                e=e, q=q, i_deg=i_deg,
                node_deg=node_deg, peri_deg=peri_deg, tp_jd=tp_jd,
            )
        )
    return particles


def particle_positions(
    particles: list[CometOrbit], jd: float
) -> list[tuple[float, float, float]]:
    """Гелиоцентрические позиции частиц (а.е., эклиптика) на дату jd."""
    return [comet_heliocentric(p, jd) for p in particles]


def stream_bounds(particles: list[CometOrbit]) -> tuple[float, float]:
    """(мин, макс) Periapsis-расстояний частиц, а.е. — для масштабирования камеры."""
    qs = [p.q for p in particles]
    return (min(qs), max(qs)) if qs else (0.0, 0.0)