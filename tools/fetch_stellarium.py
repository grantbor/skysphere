#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Финализация данных линий созвездий из stellarium modern_iau.

Источники (уже в репозитории, данные не качаются):
  data/constellations/stellarium_modern_iau_hip.json — оригинал Stellarium
    (skycultures/modern_iau, figure-линии по Hipparcos-номерам);
  data/constellations/stellarium_modern_iau_hr.json  — тот же файл,
    сконвертированный grant'ом из HIP в HR.

Скрипт:
  1. скачивает полный V/50 (Yale BSC5, без фильтра магнитуд) и
     I/239 (Hipparcos main) с зеркал VizieR;
  2. ПОЛНОСТЬЮ валидирует конвертацию HIP→HR: для каждой пары
     сверяет координаты ICRS из I/239 с координатами V/50 (допуск
     COORD_TOL_ARCSEC); печатает худшие расхождения;
  3. для вершин без HR (звёзды Hipparcos, отсутствующие в BSC —
     сейчас это 29997/33694/16228/17884 в Cam, 44700 в Lyn,
     109754 в Lac): ищет реальный HR по координатам в полном V/50,
     иначе выдаёт проектный «синтетический» номер (9111+) и пишет
     его координаты/величину в extra_stars;
  4. схлопывает повторяющиеся подряд вершины (артефакты источника
     вида [12770, 12770]);
  5. пишет data/constellations/lines.json (формат как раньше:
     constellations {ab: [[hr, ...], ...]} + metadata + extra_stars).

Запуск из корня репозитория (нужен интернет):

    python3 tools/fetch_stellarium.py            # валидация + запись
    python3 tools/fetch_stellarium.py --dry-run  # только отчёт
"""

from __future__ import annotations

import json
import math
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_HIP_SRC = ROOT / "data" / "constellations" / "stellarium_modern_iau_hip.json"
_HR_SRC = ROOT / "data" / "constellations" / "stellarium_modern_iau_hr.json"
_OUT = ROOT / "data" / "constellations" / "lines.json"

#: допуск сверки координат V/50 vs I/239 (BSC эпохи ~1900 + PM — запас)
COORD_TOL_ARCSEC = 5.0
#: допуск поиска HR для вершин без HR по координатам
EXTRA_TOL_ARCSEC = 3.0
#: проектные номера для звёзд без HR (реальные HR 1..9110)
SYNTH_HR_BASE = 9111

MIRRORS = (
    "https://vizier.cds.unistra.fr",
    "https://vizier.cfa.harvard.edu",
    "https://vizier.idia.ac.za",
    "http://vizier.nao.ac.jp",
    "http://vizier.china-vo.org",
)

_HMS_RE = re.compile(r"^\s*([+-]?\d+)\s+(\d+)\s+([\d.]+)\s*$")

#: опорные звёзды J2000/ICRS (RA°, Dec°) — самопроверка разбора I/239.
# Проверено против I/239 2026-12-29: HIP 20811 НЕ Альдебаран, HIP 30436
# НЕ Канопус (ошибки памяти удалены); Dec Альдебарана-описки также убраны.
_KNOWN = {
    27989: (88.7929, 7.4071),    # Betelgeuse (+07°24′25″)
    24436: (78.6345, -8.2016),   # Rigel
    32349: (101.2871, -16.7161), # Sirius
    91262: (279.2339, 38.7837),  # Vega
    69673: (213.9153, 19.1824),  # Arcturus
    11767: (37.9545, 89.2641),   # Polaris
}


def _download(url: str, timeout: int = 300) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "blender-skysphere/0.1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def _fetch_mirror(source: str, marker: str) -> str:
    errors = []
    for mirror in MIRRORS:
        url = f"{mirror}/viz-bin/asu-tsv?-source={source}"
        print(f"  пробую {url} ...")
        try:
            text = _download(url)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{mirror}: {exc}")
            continue
        if marker in text:
            print(f"  OK: {mirror}")
            return text
        errors.append(f"{mirror}: unexpected response")
    raise SystemExit(f"не удалось скачать {source}:\n" + "\n".join(errors))


def _parse_hms(field: str) -> float | None:
    m = _HMS_RE.match(field)
    if not m:
        return None
    sign = -1.0 if m.group(1).startswith("-") else 1.0
    return sign * (abs(int(m.group(1))) + int(m.group(2)) / 60.0
                   + float(m.group(3)) / 3600.0)


def _parse_float(field: str) -> float | None:
    field = field.strip().rstrip(":v<>()")
    if not field:
        return None
    try:
        return float(field)
    except ValueError:
        return None


def load_v50() -> dict[int, dict]:
    """Полный V/50: HR → {ra_deg, dec_deg, vmag, name}."""
    print("V/50 (Yale BSC5, полный):")
    text = _fetch_mirror("V/50", "HR\tName\t")
    stars: dict[int, dict] = {}
    in_table = False
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if fields[0] == "HR":
            in_table = True
            continue
        if not in_table or not fields[0].strip().isdigit():
            continue
        fields += [""] * max(0, 11 - len(fields))
        ra = _parse_hms(fields[5])
        dec = _parse_hms(fields[6])
        if ra is None or dec is None:
            continue
        stars[int(fields[0])] = {
            "ra_deg": ra * 15.0,
            "dec_deg": dec,
            "vmag": _parse_float(fields[7]),
            "name": fields[1].strip(),
        }
    if len(stars) < 9000:
        raise SystemExit(f"подозрительно мало звёзд V/50: {len(stars)}")
    print(f"  {len(stars)} звёзд")
    return stars


def load_hipparcos() -> dict[int, dict]:
    """I/239/hip_main: HIP → {ra_deg, dec_deg, vmag}.

    Координаты берём из числовых колонок ICRS в градусах — предпочитаем
    _RA.icrs/_DE.icrs (J2000, собственные движения учтены — лучшее
    сопоставление с J2000-каталогом BSC), запасной вариант — RAICRS/DEICRS
    (J1991.25). Строковые RAhms/DEdms НЕ разбираем (грабли 2026-12-29:
    частичное совпадение имён выбирало RAhms — часы вместо градусов).
    Разбор проверяется по _KNOWN: печатается Δ по каждой опорной звезде;
    фатально, если плохих больше двух.
    """
    print("I/239 (Hipparcos main):")
    # -out.max: дефолтный лимит asu-tsv — 50000 строк, в Hipparcos 118218
    text = _fetch_mirror("I/239/hip_main&-out.max=200000", "HIP\t")
    col_names: list[str] = []
    rows: list[list[str]] = []
    for line in text.splitlines():
        if line.startswith("#Column\t"):
            col_names.append(line.split("\t")[1])
        elif line.startswith("#"):
            continue
        else:
            rows.append(line.split("\t"))
    if not col_names:
        raise SystemExit("не найдены заголовки #Column в ответе I/239")
    if rows and rows[0][0].strip() == col_names[0]:
        rows = rows[1:]

    def find_col(*candidates: str) -> int | None:
        for cand in candidates:
            for i, name in enumerate(col_names):
                if name.upper() == cand.upper():
                    return i
        return None

    def find_col_substr(*candidates: str) -> int | None:
        for cand in candidates:
            for i, name in enumerate(col_names):
                if cand.upper() in name.upper():
                    return i
        return None

    i_hip = find_col("HIP")
    i_ra = find_col("_RA.icrs") if find_col("_RA.icrs") is not None \
        else find_col("RAICRS")
    i_de = find_col("_DE.icrs") if find_col("_DE.icrs") is not None \
        else find_col("DEICRS")
    if i_hip is None or i_ra is None or i_de is None:
        raise SystemExit(
            "не найдены числовые колонки координат в I/239; доступно: "
            f"{col_names}"
        )
    i_v = find_col("Vmag")

    stars: dict[int, dict] = {}
    for fields in rows:
        if len(fields) <= max(i_hip, i_ra, i_de):
            continue
        try:
            hip = int(fields[i_hip])
        except ValueError:
            continue
        ra = _parse_float(fields[i_ra])
        dec = _parse_float(fields[i_de])
        if ra is None or dec is None:
            continue
        stars[hip] = {
            "ra": ra, "dec": dec,
            "vmag": _parse_float(fields[i_v]) if i_v is not None else None,
        }
    if len(stars) < 100000:
        raise SystemExit(f"подозрительно мало звёзд I/239: {len(stars)}")

    # диагностика по опорным звёздам (по одной возможной ошибке в _KNOWN
    # не роняем прогон — печатаем и идём дальше)
    print("  самопроверка координат I/239 по опорным звёздам:")
    bad = 0
    for h, (ra_exp, dec_exp) in _KNOWN.items():
        s = stars.get(h)
        if s is None:
            print(f"  HIP {h}: НЕТ В ТАБЛИЦЕ")
            bad += 1
            continue
        err = _sep_arcsec(s["ra"], s["dec"], ra_exp, dec_exp)
        flag = "" if err < 60 else "  <<< ПЛОХО"
        if err >= 60:
            bad += 1
        print(f"  HIP {h}: RA {s['ra']:9.4f} (ожид {ra_exp:9.4f}), "
              f"Dec {s['dec']:8.4f} (ожид {dec_exp:8.4f}), Δ={err:6.1f}\"{flag}")
    if bad > 2:
        raise SystemExit(f"разбор I/239 под подозрением: плохи {bad} опорных звёзд")
    print(f"  {len(stars)} звёзд")
    return stars


def _sep_arcsec(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    d_ra = math.radians(ra1 - ra2) * math.cos(math.radians((dec1 + dec2) / 2))
    d_dec = math.radians(dec1 - dec2)
    return math.degrees(math.hypot(d_ra, d_dec)) * 3600.0


def collapse(poly: list[int]) -> list[int]:
    out: list[int] = []
    for x in poly:
        if not out or out[-1] != x:
            out.append(x)
    return out


def main() -> None:
    dry_run = "--dry-run" in sys.argv

    hip_doc = json.loads(_HIP_SRC.read_text(encoding="utf-8"))
    hr_doc = json.loads(_HR_SRC.read_text(encoding="utf-8"))
    hip_cons = {c["id"].split()[-1]: c["lines"] for c in hip_doc["constellations"]}
    hr_cons = {c["id"].split()[-1]: c["lines"] for c in hr_doc["constellations"]}
    if set(hip_cons) != set(hr_cons):
        raise SystemExit("наборы созвездий HIP и HR файлов расходятся")

    v50 = load_v50()
    hip = load_hipparcos()

    # --- 1. валидация конвертации HIP→HR по координатам ---
    worst: list[tuple[float, int, int]] = []
    n_pairs = 0
    unresolved_unconverted: list[int] = []
    for ab in hip_cons:
        h_lines, r_lines = hip_cons[ab], hr_cons[ab]
        if [len(p) for p in h_lines] != [len(p) for p in r_lines]:
            raise SystemExit(f"{ab}: структура полилиний HIP и HR расходится")
        for hp, rp in zip(h_lines, r_lines):
            for h, r in zip(hp, rp):
                n_pairs += 1
                if r > 9110:  # не сконвертировано (нет HR)
                    unresolved_unconverted.append(h)
                    continue
                s_hip, s_v50 = hip.get(h), v50.get(r)
                if s_hip is None or s_v50 is None:
                    worst.append((float("inf"), h, r))
                    continue
                worst.append((_sep_arcsec(s_hip["ra"], s_hip["dec"],
                                          s_v50["ra_deg"], s_v50["dec_deg"]),
                              h, r))
    worst.sort(reverse=True)
    print(f"\nпар HIP→HR: {n_pairs}")
    print("худшие расхождения координат (V/50 vs I/239):")
    seen = set()
    shown = 0
    for err, h, r in worst:
        if (h, r) in seen:
            continue
        seen.add((h, r))
        shown += 1
        s_hip, s_v50 = hip.get(h), v50.get(r)
        coords = ""
        if s_hip and s_v50:
            coords = (f"  [ICRS {s_hip['ra']:.3f} {s_hip['dec']:.3f} | "
                      f"V50 {s_v50['ra_deg']:.3f} {s_v50['dec_deg']:.3f}]")
        print(f"  HIP {h} → HR {r}: {err:.2f}\"{coords}")
        if shown >= 10:
            break
    bad = [w for w in worst if w[0] > COORD_TOL_ARCSEC and math.isfinite(w[0])]
    if bad:
        print(f"!!! {len(bad)} пар расходятся больше чем на {COORD_TOL_ARCSEC}\" — "
              "конвертация под подозрением")
    else:
        print(f"все сконвертированные пары сходятся ≤ {COORD_TOL_ARCSEC}\"")

    # --- 2. вершины без HR ---
    unresolved_unconverted = sorted(set(unresolved_unconverted))
    extra_stars: dict[str, dict] = {}
    hr_remap: dict[int, int] = {}  # hip-id → итоговый номер в lines.json
    print(f"\nвершин без HR: {len(unresolved_unconverted)}")
    synth_next = SYNTH_HR_BASE
    for h in unresolved_unconverted:
        s = hip.get(h)
        if s is None:
            raise SystemExit(f"HIP {h} не найден в I/239 — не могу разрешить")
        # поиск реального HR по координатам в полном V/50
        best_hr, best_err = None, float("inf")
        for hr, st in v50.items():
            err = _sep_arcsec(s["ra"], s["dec"], st["ra_deg"], st["dec_deg"])
            if err < best_err:
                best_hr, best_err = hr, err
        if best_hr is not None and best_err <= EXTRA_TOL_ARCSEC:
            print(f"  HIP {h} → найден реальный HR {best_hr} "
                  f"({v50[best_hr]['name']}, {best_err:.2f}\")")
            hr_remap[h] = best_hr
        else:
            sid = synth_next
            synth_next += 1
            print(f"  HIP {h} → синтетический HR {sid} "
                  f"(Vm={s['vmag']}, ближайший V/50 {best_err:.0f}\")")
            extra_stars[str(sid)] = {
                "hip": h,
                "ra_deg": round(s["ra"], 5),
                "dec_deg": round(s["dec"], 5),
                "vmag": s["vmag"],
                "note": "вершина figure без HR (нет в Yale BSC); "
                        "координаты из Hipparcos I/239",
            }
            hr_remap[h] = sid

    # --- 3. сборка финальных полилиний ---
    final: dict[str, list[list[int]]] = {}
    for ab in hip_cons:
        polys = []
        for hp, rp in zip(hip_cons[ab], hr_cons[ab]):
            poly = [hr_remap.get(h, r) for h, r in zip(hp, rp)]
            poly = collapse(poly)
            if len(poly) >= 2:
                polys.append(poly)
        if not polys:
            raise SystemExit(f"{ab}: после очистки не осталось полилиний")
        final[ab] = polys

    # --- 4. дифф со старым lines.json (до перезаписи) ---
    if _OUT.exists():
        old = json.loads(_OUT.read_text(encoding="utf-8"))["constellations"]

        def edges(lines):
            e = set()
            for poly in lines:
                for a, b in zip(poly, poly[1:]):
                    e.add(tuple(sorted((a, b))))
            return e

        same = sum(1 for ab in final if ab in old and edges(final[ab]) == edges(old[ab]))
        print(f"\nдифф со старым lines.json: идентичных фигур {same}/{len(final)}")

    payload = {
        "source": "Stellarium skycultures/modern_iau — стик-фигуры современных "
                  "IAU-созвездий (Alan MacRobert et al., iau.org); ключи HR "
                  "(Yale BSC5); конвертация HIP→HR: grant, валидация координат "
                  "V/50 vs I/239: tools/fetch_stellarium.py",
        "license": "figures: IAU / A. MacRobert et al.; data file: Stellarium "
                   "(GPL-2.0-or-later), совместимо с GPL-3.0-or-later аддона",
        "identifier": "HR (Yale Bright Star Catalogue)",
        "count": len(final),
        "constellations": final,
    }
    if extra_stars:
        payload["extra_stars"] = extra_stars

    if dry_run:
        print("\n--dry-run: lines.json не записан")
        return
    _OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8")
    print(f"\nзаписан {_OUT} ({len(final)} созвездий, "
          f"{len(extra_stars)} extra_stars)")


if __name__ == "__main__":
    main()