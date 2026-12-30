# SPDX-License-Identifier: GPL-3.0-or-later
"""Cosmos — набор астрономических инструментов для Blender.

Четыре модуля в одном расширении, единая N-панель (вкладка «Cosmos»):

    Night Sky Sphere (astro/, gen/, nodes/, ui/, anim/, data/)
        Модель небесной сферы: звёзды до 6.5m, созвездия IAU,
        астеризмы, планеты, Луна с фазами, Солнце, эклиптика, горизонт;
        анимация по таймлайну.

    Solar System + Satellites (solarsystem/)
        Анимированный генератор Солнечной системы (эфемериды skyfield)
        и спутниковые группировки из TLE (Celestrak).

    Label Generator (labels/)
        Динамические текстовые метки объектов с постоянным визуальным
        размером.

Метаданные расширения — в blender_manifest.toml; bl_info сохранён для
совместимости с legacy-установкой (zip → scripts/addons).
"""

bl_info = {
    "name": "Cosmos",
    "author": "Grant",
    "version": (0, 2, 0),
    "blender": (5, 3, 0),
    "location": "View3D > Sidebar (N) > Cosmos",
    "description": (
        "Astronomy toolkit: celestial sphere model (stars, IAU "
        "constellations, planets, Moon and Sun), animated solar system, "
        "satellite constellations from TLE, dynamic object labels"
    ),
    "category": "3D View",
}


def register():
    from . import ui
    ui.register()
    from . import anim
    anim.register_handlers()
    from . import labels
    labels.register()
    from . import solarsystem
    solarsystem.register()


def unregister():
    from . import solarsystem
    solarsystem.unregister()
    from . import labels
    labels.unregister()
    from . import anim
    anim.unregister_handlers()
    from . import ui
    ui.unregister()


if __name__ == "__main__":
    register()