#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Скачивание и подготовка bundled-данных созвездий.

Границы созвездий IAU (88 областей) — VizieR VI/42 "Identification of
a Constellation From Position" (Roman 1987, PASP 99, 695). Координаты
эпохи B1875.0 (FK4): границы — прямые линии RA/Dec в этой системе.
Таблица VI/42/data — горизонтальные сегменты (RA_low..RA_up при
DE_low); метка сегмента = созвездие к СЕВЕРУ от сегмента.
Тест принадлежности («scanline»): точка принадлежит созвездию
сегмента с наибольшей DE_low, строго меньшей Dec точки и
покрывающего её RA. Полюсные области замыкают два сегмента на
всю шероту: DE=+88 (UMi) и DE=-90 (Oct). Тот же метод рекомендован
в constbnd.txt Б. Грэя (github.com/Bill-Gray/constbnd).

Линии фигур созвездий здесь БОЛЬШЕ НЕ скачиваются: с 2026-12 стик-фигуры
берутся из stellarium modern_iau (фигуры IAU, Alan MacRobert et al.) и
готовятся скриптом tools/fetch_stellarium.py из
data/constellations/stellarium_modern_iau_{hip,hr}.json →
data/constellations/lines.json. (Прежний источник johanley/constellation-lines
заменён: топология фигур не совпадала с эталонной отрисовкой IAU/Stellarium.)

Результат: data/constellations/boundaries.json (коммитится в репозиторий).

Запуск из корня репозитория (нужен доступ в интернет):

    python3 tools/fetch_constellations.py

Основной сервер CDS может быть недоступен — скрипт перебирает зеркала
VizieR (CDS, CfA, IDIA, NAOJ, China-VO).
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_BOUNDARIES = ROOT / "data" / "constellations" / "boundaries.json"

VIZIER_QUERY_PATH = "/viz-bin/asu-tsv?-source=VI/42"
VIZIER_MIRRORS = (
    "https://vizier.cds.unistra.fr",
    "https://vizier.cfa.harvard.edu",
    "https://vizier.idia.ac.za",
    "http://vizier.nao.ac.jp",
    "https://vizier.china-vo.org",
)


def download(url: str, timeout: int = 120) -> str:
    request = urllib.request.Request(
        url, headers={"User-Agent": "blender-skysphere/0.1"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def fetch_boundaries_tsv() -> str:
    errors = []
    for mirror in VIZIER_MIRRORS:
        url = mirror + VIZIER_QUERY_PATH
        print(f"пробую {url} ...")
        try:
            text = download(url)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{mirror}: {exc}")
            continue
        if "VI_42_data" in text and "RA_low\tRA_up\tDE_low\tconst" in text:
            print(f"OK: {mirror}")
            return text
        errors.append(f"{mirror}: неожиданный ответ")
    raise SystemExit(
        "не удалось скачать VI/42 ни с одного зеркала:\n" + "\n".join(errors)
    )


def parse_boundaries(text: str) -> list[tuple[float, float, float, str]]:
    """Разбор таблицы VI/42/data (сегменты границ, B1875).

    В ответе две таблицы (out и data); берём только data — по заголовку
    'RA_low\\tRA_up\\tDE_low\\tconst'. Строки единиц ('h', 'deg') и
    разделители ('-------') пропускаются.
    """
    segments: list[tuple[float, float, float, str]] = []
    in_data = False
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if not in_data:
            if fields and fields[0] == "RA_low":
                in_data = True
            continue
        first = fields[0].strip()
        if first in ("h", "") or first.strip("-") == "":
            continue  # строка единиц или разделитель
        if len(fields) < 4:
            break
        try:
            ra_low = float(fields[0])
            ra_up = float(fields[1])
            de_low = float(fields[2])
        except ValueError:
            break
        segments.append((ra_low, ra_up, de_low, fields[3].strip()))
    return segments


def validate_boundaries(segments: list[tuple[float, float, float, str]]) -> None:
    if not 300 <= len(segments) <= 500:
        raise SystemExit(f"подозрительное число сегментов: {len(segments)}")
    labels = {s[3] for s in segments}
    if len(labels) != 88:
        raise SystemExit(f"ожидалось 88 созвездий, получено {len(labels)}")
    for ra_low, ra_up, de_low, const in segments:
        if not 0.0 <= ra_low <= ra_up <= 24.0:
            raise SystemExit(f"плохой сегмент RA: {(ra_low, ra_up, de_low, const)}")
        if not -90.0 <= de_low <= 88.0:
            raise SystemExit(f"плохая Dec: {(ra_low, ra_up, de_low, const)}")
    # полюсные «замки»
    if (0.0, 24.0, 88.0, "UMi") not in segments:
        raise SystemExit("отсутствует сегмент DE=+88 UMi")
    if (0.0, 24.0, -90.0, "Oct") not in segments:
        raise SystemExit("отсутствует сегмент DE=-90 Oct")


def main() -> None:
    boundaries_text = fetch_boundaries_tsv()
    segments = parse_boundaries(boundaries_text)
    validate_boundaries(segments)
    OUT_BOUNDARIES.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": (
            "VizieR VI/42 — Identification of a Constellation From Position "
            "(Roman 1987, PASP 99, 695); координаты границ IAU — фактические "
            "данные, эпоха B1875.0 (FK4)"
        ),
        "epoch": "B1875.0",
        "frame": "FK4",
        "count": len(segments),
        # [RA_low (часы), RA_up (часы), DE_low (градусы), созвездие]
        "segments": [list(s) for s in segments],
    }
    OUT_BOUNDARIES.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"записано {len(segments)} сегментов границ в {OUT_BOUNDARIES}")


if __name__ == "__main__":
    sys.exit(main())