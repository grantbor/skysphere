#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Скачивание и подготовка bundled-каталога звёзд.

Источник: Yale Bright Star Catalogue, 5th Revised Ed. (Hoffleit & Warren
1991), VizieR V/50 — public domain, 9110 звёзд всей видимой сферы.
Все звёзды BSC лежат внутри созвездий IAU (те покрывают всё небо),
поэтому отдельный фильтр по созвездиям не требуется.

Координаты J2000; собственные движения в этой таблице отсутствуют —
для цели аддона (сфера) пренебрежимо (максимум ~2' за полвека).

Фильтр: Vmag <= 6.5 (предел невооружённого глаза).
Результат: data/stars/bsc.json (коммитится в репозиторий).

Запуск из корня репозитория (нужен доступ в интернет):

    python3 tools/fetch_stars.py

Основной сервер CDS может быть недоступен — скрипт перебирает зеркала
VizieR (CfA, IDIA, NAOJ, China-VO).
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

VMAG_LIMIT = 6.5
QUERY_PATH = "/viz-bin/asu-tsv?-source=V/50"
MIRRORS = (
    "https://vizier.cds.unistra.fr",
    "https://vizier.cfa.harvard.edu",
    "https://vizier.idia.ac.za",
    "http://vizier.nao.ac.jp",
    "http://vizier.china-vo.org",
)
OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "stars" / "bsc.json"

_HMS_RE = re.compile(r"^\s*([+-]?\d+)\s+(\d+)\s+([\d.]+)\s*$")


def _parse_hms(field: str) -> float | None:
    """'hh mm ss.s' или '±dd mm ss' -> градусы (для RA: *15 не нужно,
    VizieR уже даёт RA в часах — умножаем на 15 отдельно)."""
    m = _HMS_RE.match(field)
    if not m:
        return None
    sign = -1.0 if m.group(1).startswith("-") else 1.0
    value = abs(int(m.group(1))) + int(m.group(2)) / 60.0 + float(m.group(3)) / 3600.0
    return sign * value


def _parse_vmag(field: str) -> float | None:
    """Vmag с возможными хвостами ':', 'v', '<' (переменные) -> float."""
    field = field.strip().rstrip(":v<>()")
    if not field:
        return None
    try:
        return float(field)
    except ValueError:
        return None


def download(url: str, timeout: int = 120) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "blender-skysphere/0.1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def fetch_catalog() -> str:
    errors = []
    for mirror in MIRRORS:
        url = mirror + QUERY_PATH
        print(f"пробую {url} ...")
        try:
            text = download(url)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{mirror}: {exc}")
            continue
        if "HR\tName\t" in text:
            print(f"OK: {mirror}")
            return text
        errors.append(f"{mirror}: unexpected response")
    raise SystemExit("не удалось скачать каталог ни с одного зеркала:\n" + "\n".join(errors))


def parse_tsv(text: str) -> list[dict]:
    stars: list[dict] = []
    in_table = False
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if fields[0] == "HR":  # строка заголовка таблицы
            in_table = True
            continue
        if not in_table or not fields[0].strip().isdigit():
            continue
        # хвостовые пустые колонки могут быть обрезаны — дополняем;
        # строки-мусор (другие таблицы в ответе) отсеивает _parse_hms.
        fields += [""] * max(0, 11 - len(fields))
        hr = int(fields[0])
        ra_hours = _parse_hms(fields[5])
        dec_deg = _parse_hms(fields[6])
        vmag = _parse_vmag(fields[7])
        if ra_hours is None or dec_deg is None or vmag is None:
            continue
        if vmag > VMAG_LIMIT:
            continue
        bv = _parse_vmag(fields[8])
        stars.append(
            {
                "hr": hr,
                "name": fields[1].strip(),
                "ra_deg": round(ra_hours * 15.0, 5),
                "dec_deg": round(dec_deg, 5),
                "vmag": vmag,
                "bv": bv,
            }
        )
    return stars


def main() -> None:
    text = fetch_catalog()
    stars = parse_tsv(text)
    if len(stars) < 8000:
        raise SystemExit(f"подозрительно мало звёзд: {len(stars)} (ожидалось ~9000)")
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": "Yale Bright Star Catalogue 5th Rev. (VizieR V/50), public domain",
        "epoch": 2000.0,
        "vmag_limit": VMAG_LIMIT,
        "count": len(stars),
        "stars": stars,
    }
    OUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"записано {len(stars)} звёзд (Vmag <= {VMAG_LIMIT}) в {OUT_PATH}")


if __name__ == "__main__":
    sys.exit(main())