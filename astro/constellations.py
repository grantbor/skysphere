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

_segments: list[tuple[float, float, float, str]] | None = None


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