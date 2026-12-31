#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Скачивание каталога метеорных потоков с meteorshowers.org.

Сайт (Ian Webster; орбитальные элементы — Peter Jenniskens / NASA CAMS,
SETI Institute) встраивает каталог напрямую в HTML как
``window.METEOR_CLOUD_DATA = {...};`` — парсим его регуляркой и
конвертируем в формат data/meteors/showers.json (сортировка по
IAU-номеру; поля орбит: epoch JD, a/q в а.е., e, i, om (Ω), w (ω),
ma — средняя аномалия на эпоху, градусы).

Скрытые потоки сайта (orbit_data_path — CAMS-файлы /js/data/*.json)
пропускаются: у них нет source_orbit.

Запуск из корня репозитория (нужен доступ в интернет):

    python3 tools/fetch_meteor_showers.py
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "meteors" / "showers.json"
URL = "https://www.meteorshowers.org/"

_DATA_RE = re.compile(r"window\.METEOR_CLOUD_DATA\s*=\s*(\{.*?\})\s*;", re.S)


def fetch_catalog() -> dict:
    req = urllib.request.Request(URL, headers={"User-Agent": "cosmos-blender"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    m = _DATA_RE.search(html)
    if not m:
        raise RuntimeError(
            "window.METEOR_CLOUD_DATA не найден в HTML — структура "
            "сайта изменилась, парсер нужно обновить"
        )
    return json.loads(m.group(1))


def convert(catalog: dict) -> dict:
    showers = []
    for key, raw in catalog.items():
        orbit = raw.get("source_orbit")
        if orbit is None:
            print(f"  пропуск {key!r}: нет source_orbit "
                  f"(orbit_data_path={raw.get('orbit_data_path')!r})")
            continue
        showers.append({
            "name": raw["name"],
            "iau_number": int(raw["iau_number"]),
            "peak": raw.get("peak", ""),
            "date": raw.get("date", "").replace("/", "").zfill(4),
            "source_type": raw.get("source_type", ""),
            "source_name": raw.get("source_name", ""),
            "orbit": {
                "epoch": orbit["epoch"],
                "a": orbit["a"],
                "e": orbit["e"],
                "q": orbit["q"],
                "i": orbit["i"],
                "om": orbit["om"],
                "w": orbit["w"],
                "ma": orbit["ma"],
            },
        })
    showers.sort(key=lambda s: s["iau_number"])
    return {
        "_meta": {
            "description": (
                "Каталог метеорных потоков для модуля Meteor Showers. "
                "Орбиты родительских тел (JPL-стиль): a, q в а.е.; e "
                "безразмерна; i, om (Ω), w (ω), ma (средняя аномалия на "
                "эпоху) в градусах; epoch в JD."
            ),
            "source": (
                "meteorshowers.org (Ian Webster); орбитальные элементы: "
                "Peter Jenniskens / NASA CAMS (SETI Institute)"
            ),
            "retrieved": date.today().isoformat(),
            "regenerate": "tools/fetch_meteor_showers.py (требует интернет)",
            "note": (
                "Скрытые потоки сайта (orbit_data_path — CAMS-файлы "
                "/js/data/*.json) не включены: у них нет source_orbit."
            ),
        },
        "showers": showers,
    }


def main() -> int:
    print(f"Загрузка каталога: {URL}")
    try:
        catalog = fetch_catalog()
    except Exception as exc:  # noqa: BLE001
        print(f"  ❌ Ошибка загрузки: {exc}")
        return 1
    doc = convert(catalog)
    print(f"  потоков с орбитами: {len(doc['showers'])}")
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"  записано: {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())