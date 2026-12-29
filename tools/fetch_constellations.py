#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Скачивание и подготовка bundled-данных созвездий.

Два набора данных:

1. Границы созвездий IAU (88 областей) — VizieR VI/42 "Identification of
   a Constellation From Position" (Roman 1987, PASP 99, 695). Координаты
   эпохи B1875.0 (FK4): границы — прямые линии RA/Dec в этой системе.
   Таблица VI/42/data — горизонтальные сегменты (RA_low..RA_up при
   DE_low); метка сегмента = созвездие к СЕВЕРУ от сегмента.
   Тест принадлежности («scanline»): точка принадлежит созвездию
   сегмента с наибольшей DE_low, строго меньшей Dec точки и
   покрывающего её RA. Полюсные области замыкают два сегмента на
   всю шероту: DE=+88 (UMi) и DE=-90 (Oct). Тот же метод рекомендован
   в constbnd.txt Б. Грэя (github.com/Bill-Gray/constbnd).

2. Линии фигур созвездий (stick figures) — johanley/constellation-lines
   (https://github.com/johanley/constellation-lines), файл
   output/constellation-lines-hr.utf8, лицензия CC0 1.0. Ключи звёзд —
   номера HR (Yale BSC), напрямую совместимы с data/stars/bsc.json.
   В исходном наборе 86 созвездий: для Mensa (Men) и Sextans (Sex)
   общепринятой фигуры нет, поэтому они отсутствуют. Проект добавляет
   их самостоятельно (см. EXTRA_FIGURES ниже) — итого 88, как и границы.

Результат: data/constellations/boundaries.json и
data/constellations/lines.json (коммитятся в репозиторий).

Запуск из корня репозитория (нужен доступ в интернет):

    python3 tools/fetch_constellations.py

Основной сервер CDS может быть недоступен — скрипт перебирает зеркала
VizieR (CDS, CfA, IDIA, NAOJ, China-VO).
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_BOUNDARIES = ROOT / "data" / "constellations" / "boundaries.json"
OUT_LINES = ROOT / "data" / "constellations" / "lines.json"

VIZIER_QUERY_PATH = "/viz-bin/asu-tsv?-source=VI/42"
VIZIER_MIRRORS = (
    "https://vizier.cds.unistra.fr",
    "https://vizier.cfa.harvard.edu",
    "https://vizier.idia.ac.za",
    "http://vizier.nao.ac.jp",
    "https://vizier.china-vo.org",
)

LINES_URL = (
    "https://raw.githubusercontent.com/johanley/constellation-lines/"
    "master/output/constellation-lines-hr.utf8"
)

# Фигуры, добавленные проектом: в исходном CC0-наборе их нет (у Mensa
# и Sextans нет общепринятой stick-figure), но это полноценные созвездия
# IAU и астеризмы имеют другой стиль отображения. Решение grant, 2026-12-29:
#   Men: α Men — β Men
#   Sex: δ Sex — β Sex — α Sex — γ Sex
EXTRA_FIGURES = {
    "Men": [[2261, 1677]],
    "Sex": [[4116, 4119, 3981, 3909]],
}

_LINE_RE = re.compile(r"^([A-Za-z]{3})\s*=\s*(.+)$")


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


def fetch_lines() -> str:
    print(f"пробую {LINES_URL} ...")
    text = download(LINES_URL)
    if " = [" not in text:
        raise SystemExit("неожиданный ответ файла линий")
    print("OK")
    return text


def parse_lines(text: str) -> dict[str, list[list[int]]]:
    result: dict[str, list[list[int]]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _LINE_RE.match(line)
        if not match:
            raise SystemExit(f"нераспознанная строка в файле линий: {line!r}")
        abbrev = match.group(1)
        chains: list[list[int]] = []
        for part in match.group(2).split(";"):
            numbers = part.strip().strip("[]")
            hrs = [int(token) for token in numbers.split(",") if token.strip()]
            if len(hrs) < 2:
                raise SystemExit(f"слишком короткая цепочка в {abbrev}: {part!r}")
            chains.append(hrs)
        result[abbrev] = chains
    return result


def validate_lines(lines: dict[str, list[list[int]]], boundary_labels: set[str]) -> None:
    # 86 из источника + Men/Sex от проекта = 88 созвездий IAU
    if len(lines) != 88:
        raise SystemExit(
            f"ожидалось 88 созвездий (86 источника + Men/Sex проекта), "
            f"получено {len(lines)}"
        )
    unknown = set(lines) - boundary_labels
    if unknown:
        raise SystemExit(f"ключи вне набора IAU-88: {sorted(unknown)}")
    for abbrev, chains in lines.items():
        for chain in chains:
            for hr in chain:
                if not 1 <= hr <= 9110:
                    raise SystemExit(f"плохой HR в {abbrev}: {hr}")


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

    lines_text = fetch_lines()
    lines = parse_lines(lines_text)
    for abbrev, chains in EXTRA_FIGURES.items():
        if abbrev in lines:
            print(f"предупреждение: {abbrev} уже есть в исходных данных — пропускаю")
            continue
        lines[abbrev] = chains
    validate_lines(lines, {s[3] for s in segments})
    OUT_LINES.write_text(
        json.dumps(
            {
                "source": (
                    "johanley/constellation-lines, output/constellation-lines-hr.utf8 "
                    "(https://github.com/johanley/constellation-lines)"
                ),
                "license": "CC0-1.0 (https://creativecommons.org/publicdomain/zero/1.0/)",
                "identifier": "HR (Yale Bright Star Catalogue)",
                "count": len(lines),
                "added_by_project": sorted(EXTRA_FIGURES),
                "constellations": lines,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"записано {len(lines)} созвездий с линиями в {OUT_LINES}")


if __name__ == "__main__":
    sys.exit(main())