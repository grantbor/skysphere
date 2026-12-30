# SPDX-License-Identifier: GPL-3.0-or-later
"""Генерация геометрии (bpy-слой, этап 3).

generate(context) строит модель по настройкам сцены (Scene.night_sky).
Сейчас: звёздное поле (этап 3b). Дальше: созвездия (пунктир),
астеризмы (кривые), эклиптика, горизонт, Луна.

Все созданные объекты помечаются тегом nightsky_generated и удаляются
при перестроении (идемпотентная генерация).
"""

from __future__ import annotations

#: тег на созданных аддоном объектах
GENERATED_TAG = "nightsky_generated"


def cleanup_generated() -> None:
    """Удалить объекты, созданные аддоном, и осиротевшие локальные данные."""
    import bpy

    for obj in list(bpy.data.objects):
        if obj.get(GENERATED_TAG):
            bpy.data.objects.remove(obj, do_unlink=True)
    # purge только локальных осиротевших блоков (mesh/material/node group);
    # linked-данные пользователя не трогаем
    bpy.data.orphans_purge(True, False, True)


def generate(context) -> None:
    """Перестроить всю модель неба (идемпотентно)."""
    from . import starfield

    cleanup_generated()
    settings = context.scene.night_sky
    starfield.build(context, settings)
    if settings.show_constellations:
        from . import constellations
        constellations.build(context, settings)
    if settings.show_asterisms:
        from . import asterisms
        asterisms.build(context, settings)
    if settings.show_planets:
        from . import planets
        planets.build(context, settings)
    if settings.show_ecliptic:
        from . import sky_layers
        sky_layers.build_ecliptic(context, settings)
    if settings.show_horizon:
        from . import sky_layers
        sky_layers.build_horizon(context, settings)
    if settings.show_moon:
        from . import moon
        moon.build(context, settings)