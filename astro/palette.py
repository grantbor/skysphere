# SPDX-License-Identifier: GPL-3.0-or-later
"""Разбор цветов палитры эмиссионных материалов (чистый код).

Формат: "#RRGGBB" или "#RRGGBBAA" (альфа игнорируется — материалы
непрозрачные). Тестируется из корня репозитория.
"""

from __future__ import annotations


def hex_to_rgb(value: str) -> tuple[float, float, float]:
    """"#RRGGBB[AA]" → (r, g, b), компоненты 0..1.

    :raises ValueError: если строка не шестнадцатеричная или неверной
        длины.
    """
    s = value.strip().lstrip('#')
    if len(s) == 8:
        s = s[:6]  # альфа отбрасывается
    if len(s) != 6:
        raise ValueError(f"ожидался цвет #RRGGBB, получено {value!r}")
    try:
        parts = [int(s[i:i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        raise ValueError(f"ожидался цвет #RRGGBB, получено {value!r}")
    return (parts[0] / 255.0, parts[1] / 255.0, parts[2] / 255.0)