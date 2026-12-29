# SPDX-License-Identifier: GPL-3.0-or-later
"""Границы созвездий IAU: тест принадлежности «точка → созвездие».

Данные: data/constellations/boundaries.json (VizieR VI/42, Roman 1987,
границы в координатах B1875.0/FK4).

Метод — «scanline» по горизонтальным сегментам в B1875: точка (RA, Dec)
принадлежит созвездию сегмента с наибольшей DE_low, строго меньшей Dec
точки и покрывающего её RA (метка сегмента — созвездие к северу от него).
Полюсные области замыкают два сегмента на всю шероту: DE=+88 (UMi)
и DE=-90 (Oct). Метод верифицирован по 8 опорным точкам таблицы 'out'
VI/42 и описан в constbnd.txt Б. Грэя.

Координаты J2000 переводятся в B1875 через astro.precess (приближённая
модель, точность ~0.1′ — на порядок меньше шага границ).
"""

from __future__ import annotations

import json
import os

from .precess import j2000_to_b1875

_DATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "constellations", "boundaries.json",
)
_LINES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "constellations", "lines.json",
)

_segments: list[tuple[float, float, float, str]] | None = None
_lines_doc_cache: dict | None = None


def _load_lines_doc() -> dict:
    global _lines_doc_cache
    if _lines_doc_cache is None:
        with open(_LINES_PATH, encoding="utf-8") as fh:
            _lines_doc_cache = json.load(fh)
    return _lines_doc_cache


def load_lines() -> dict[str, list[list[int]]]:
    """Стик-фигуры: аббревиатура → список полилиний из HR-номеров.

    Данные: data/constellations/lines.json (figury stellarium
    modern_iau / IAU, ключи HR). Кэш в памяти процесса.
    """
    return _load_lines_doc()["constellations"]


def load_extra_stars() -> dict[str, dict]:
    """Звёзды фигур без HR (синтетические номера 9111+).

    Ключи — строковые номера; значения: hip, ra_deg, dec_deg, vmag.
    Пустой словарь, если в данных таких звёзд нет.
    """
    return _load_lines_doc().get("extra_stars", {})


def build_edge_mesh_data(
    polylines: list[list[int]],
    hr_to_position: dict[int, tuple[float, float, float]],
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    """Полилинии (HR-номера) → вершины и рёбра mesh.

    :param polylines: список полилиний из HR-номеров (последовательные
        вершины ломаной).
    :param hr_to_position: HR-номер → позиция (x, y, z).
    :returns: (verts, edges) — уникальные вершины (порядок детерминирован)
        и пары индексов рёбер.

    Вершины дедуплицируются по HR-номеру (звезда может входить в несколько
    фигур). Сегменты с отсутствующей звездой пропускаются и разрывают
    полилинию; одноэлементные полилинии игнорируются.

    Чистая функция — тестируется без bpy.
    """
    verts: list[tuple[float, float, float]] = []
    hr_index: dict[int, int] = {}
    edges: list[tuple[int, int]] = []

    def index_of(hr: int) -> int | None:
        if hr not in hr_to_position:
            return None
        if hr not in hr_index:
            hr_index[hr] = len(verts)
            verts.append(hr_to_position[hr])
        return hr_index[hr]

    for poly in polylines:
        prev: int | None = None
        for hr in poly:
            cur = index_of(hr)
            if cur is None:
                prev = None  # разрыв: пропущенная звезда
                continue
            if prev is not None:
                edges.append((prev, cur))
            prev = cur
    return verts, edges


def _load() -> list[tuple[float, float, float, str]]:
    global _segments
    if _segments is None:
        with open(_DATA_PATH, encoding="utf-8") as fh:
            payload = json.load(fh)
        _segments = [
            (float(s[0]), float(s[1]), float(s[2]), str(s[3]))
            for s in payload["segments"]
        ]
    return _segments


def constellation_of_b1875(ra_deg: float, dec_deg: float) -> str | None:
    """Аббревиатура созвездия (3 буквы) для позиции B1875.0 (градусы).

    None только если точка ниже всех сегментов (недостижимо: сегмент
    DE=-90 покрывает всю шероту) — на всякий случай.
    """
    ra_hours = (ra_deg / 15.0) % 24.0
    best_dec: float | None = None
    best_const: str | None = None
    for ra_low, ra_up, de_low, const in _load():
        if de_low < dec_deg and ra_low <= ra_hours <= ra_up:
            if best_dec is None or de_low > best_dec:
                best_dec = de_low
                best_const = const
    return best_const


def constellation_of_j2000(ra_deg: float, dec_deg: float) -> str | None:
    """Аббревиатура созвездия для позиции J2000/ICRS (градусы)."""
    ra_b1875, dec_b1875 = j2000_to_b1875(ra_deg, dec_deg)
    return constellation_of_b1875(ra_b1875, dec_b1875)