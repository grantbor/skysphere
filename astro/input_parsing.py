# SPDX-License-Identifier: GPL-3.0-or-later
"""Разбор пользовательского ввода панели: координаты, дата, время.

Чистый код (без bpy), тестируется из корня репозитория.

Форматы (решение grant, 2026-06):
    координаты — «широта, долгота» как в Google/Yandex:
        "55.018069, 82.944806" или то же без запятой
        "55.018069 82.944806"; разделители — запятая / точка с запятой /
        пробелы; десятичный разделитель — точка;
    дата — YYYYMMDD (8 цифр);
    время — HHMMSS (6 цифр); дополнительно принимается HHMM (секунды = 00).
"""

from __future__ import annotations

import datetime
import re


def parse_location(text: str) -> tuple[float, float]:
    """«55.018069, 82.944806» → (lat, lon) в градусах.

    :raises ValueError: если не ровно два числа или значения вне
        диапазонов (lat ±90°, lon ±180°).
    """
    parts = [p for p in re.split(r"[,;\s]+", text.strip()) if p]
    if len(parts) != 2:
        raise ValueError(
            f"ожидался формат «широта, долгота» (напр. 55.018069, 82.944806), "
            f"получено {text!r}"
        )
    try:
        lat, lon = float(parts[0]), float(parts[1])
    except ValueError as exc:
        raise ValueError(
            f"координаты должны быть числами, получено {text!r}"
        ) from exc
    if not -90.0 <= lat <= 90.0:
        raise ValueError(f"широта {lat} вне диапазона ±90°")
    if not -180.0 <= lon <= 180.0:
        raise ValueError(f"долгота {lon} вне диапазона ±180°")
    return lat, lon


def parse_date(text: str) -> str:
    """YYYYMMDD → «YYYY-MM-DD».

    :raises ValueError: если не 8 цифр или дата не существует
        (напр. 32-го месяца / 29 февраля невисокосного года).
    """
    s = text.strip()
    if not re.fullmatch(r"\d{8}", s):
        raise ValueError(
            f"ожидался формат YYYYMMDD (напр. 20000101), получено {text!r}"
        )
    try:
        d = datetime.date(int(s[0:4]), int(s[4:6]), int(s[6:8]))
    except ValueError as exc:
        raise ValueError(f"некорректная дата {text!r}: {exc}") from exc
    return d.isoformat()


def parse_time(text: str) -> str:
    """HHMMSS (или HHMM) → «HH:MM:SS».

    :raises ValueError: если не 6 (или 4) цифр либо часы > 23,
        минуты/секунды > 59.
    """
    s = text.strip()
    if not re.fullmatch(r"\d{6}|\d{4}", s):
        raise ValueError(
            f"ожидался формат HHMMSS (напр. 123000), получено {text!r}"
        )
    hh, mm = int(s[0:2]), int(s[2:4])
    ss = int(s[4:6]) if len(s) == 6 else 0
    if hh > 23 or mm > 59 or ss > 59:
        raise ValueError(f"некорректное время {text!r}")
    return f"{hh:02d}:{mm:02d}:{ss:02d}"


def compose_utc(date_text: str, time_text: str) -> str:
    """«YYYY-MM-DD HH:MM:SS» из полей панели (совместимо с astro.time_sideral.parse_utc).

    :raises ValueError: если любое из полей не разобрано.
    """
    return f"{parse_date(date_text)} {parse_time(time_text)}"