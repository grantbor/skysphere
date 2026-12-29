# SPDX-License-Identifier: GPL-3.0-or-later
"""Астрономическое время и звёздное время.

Формулы: Meeus, "Astronomical Algorithms" (2nd ed.);
GMST — определение МАК 1982 г. Чистая stdlib, без зависимостей.
"""

from __future__ import annotations

from datetime import datetime, timezone

#: Юлианская дата эпохи J2000.0 (2000-01-01 12:00 TT, ≈ UT)
JD_J2000 = 2451545.0


def julian_date(dt: datetime) -> float:
    """Юлианская дата для UTC-datetime.

    Наивный datetime трактуется как UTC. Дробная часть считается по UT;
    поправка TT−UT (високосные секунды) на этапе 1 не вводится: её вклад
    < 1' по времени и будет учтён при верификации против JPL.
    """
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    year, month = dt.year, dt.month
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4  # поправка григорианского календаря
    jd = (
        int(365.25 * (year + 4716))
        + int(30.6001 * (month + 1))
        + dt.day
        + b
        - 1524.5
    )
    day_fraction = (
        dt.hour
        + dt.minute / 60.0
        + dt.second / 3600.0
        + dt.microsecond / 3.6e9
    ) / 24.0
    return jd + day_fraction


def gmst_degrees(jd: float) -> float:
    """Среднее звёздное время Гринвича в градусах, [0, 360).

    Определение МАК 1982, валидно на веки вокруг J2000 с точностью << 1'.
    """
    t = (jd - JD_J2000) / 36525.0
    g = (
        280.46061837
        + 360.98564736629 * (jd - JD_J2000)
        + 0.000387933 * t * t
        - t * t * t / 38710000.0
    )
    return g % 360.0


def lst_degrees(jd: float, lon_east_deg: float) -> float:
    """Местное звёздное время в градусах, [0, 360).

    :param jd: юлианская дата (UT)
    :param lon_east_deg: долгота, положительная к востоку
    """
    return (gmst_degrees(jd) + lon_east_deg) % 360.0


#: Поддерживаемые ISO-форматы строки даты/времени из UI
_DATE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")


def parse_utc(value: str) -> datetime:
    """Разбор ISO-строки «YYYY-MM-DD HH:MM[:SS]» в datetime (UTC).

    Иначе бросает ValueError (оператор UI репортит это как ERROR).
    В Blender 5.3 IntProperty subtype='DATE_TIME' не регистрируется,
    поэтому в настройках используется строка.
    """
    text = value.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(
        f"не удалось разобрать дату/время UTC: {value!r} "
        "(ожидается формат YYYY-MM-DD HH:MM:SS)"
    )