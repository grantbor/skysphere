# SPDX-License-Identifier: GPL-3.0-or-later
"""Астеризмы: загрузка data/asterisms/*.json (этап 3f).

Каждый астеризм — отдельный JSON-файл (bundled, редактируется
пользователем напрямую):

    {
      "name": "Человеческое имя",
      "description": "Произвольная заметка (необязательно)",
      "segments": [[HR, HR], ...]   — отрезки между звёздами каталога
    }

slug астеризма = имя файла без расширения (используется в именах
объектов Blender — только ASCII). Ключи — номера HR из data/stars/
bsc.json; звёзды вне каталога генератор пропускает (как в созвездиях:
цепь разрывается). Чистый код без bpy — тестируется из корня.
"""

from __future__ import annotations

import json
import os

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASTERISM_DIR = os.path.join(_REPO_ROOT, "data", "asterisms")


class AsterismDataError(ValueError):
    """Некорректная структура файла астеризма."""


def validate_asterism(data: object) -> dict:
    """Проверить и нормализовать распарсенный JSON астеризма.

    :raises AsterismDataError: при нарушении структуры.
    """
    if not isinstance(data, dict):
        raise AsterismDataError("корень файла должен быть объектом")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise AsterismDataError("поле 'name' должно быть непустой строкой")
    segments = data.get("segments")
    if not isinstance(segments, list) or not segments:
        raise AsterismDataError("поле 'segments' должно быть непустым списком")
    normalized: list[tuple[int, int]] = []
    for seg in segments:
        if (not isinstance(seg, (list, tuple)) or len(seg) != 2
                or not all(isinstance(hr, int) and hr > 0 for hr in seg)):
            raise AsterismDataError(
                f"сегмент {seg!r}: ожидается пара положительных HR-номеров"
            )
        normalized.append((seg[0], seg[1]))
    description = data.get("description", "")
    if not isinstance(description, str):
        raise AsterismDataError("поле 'description' должно быть строкой")
    return {
        "name": name,
        "description": description,
        "segments": normalized,
    }


def load_asterisms(directory: str = ASTERISM_DIR) -> dict[str, dict]:
    """Загрузить все астеризмы: slug -> нормализованные данные.

    Порядок файлов детерминирован (сортировка по slug).
    """
    result: dict[str, dict] = {}
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".json"):
            continue
        slug = filename[:-len(".json")]
        if not slug.isascii():
            raise AsterismDataError(
                f"имя файла астеризма {filename!r} должно быть ASCII "
                "(используется в именах объектов Blender)"
            )
        with open(os.path.join(directory, filename), encoding="utf-8") as fh:
            result[slug] = validate_asterism(json.load(fh))
    if not result:
        raise AsterismDataError(f"в {directory} нет ни одного астеризма")
    return result