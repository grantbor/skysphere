# SPDX-License-Identifier: GPL-3.0-or-later
"""Cosmos — набор астрономических инструментов для Blender.

Четыре модуля в одном расширении, единая N-панель (вкладка «Cosmos»):

    Night Sky Sphere (astro/, gen/, nodes/, ui/, anim/, data/)
        Модель небесной сферы: звёзды до 6.5m, созвездия IAU,
        астеризмы, планеты, Луна с фазами, Солнце, эклиптика, горизонт;
        анимация по таймлайну.

    Solar System + Satellites (solarsystem/)
        Анимированный генератор Солнечной системы (собственное астро-ядро:
        Шлитер + кеплерова механика комет) и спутниковые группировки
        из TLE (Celestrak).

    Label Generator (labels/)
        Динамические текстовые метки объектов с постоянным визуальным
        размером.

Модули: Night Sky Sphere, Solar System + Satellites, Meteor Showers,
Label Generator. Метаданные расширения — в blender_manifest.toml
(bl_info удалён: legacy-совместимость не нужна, решение grant 2026-06).
"""


def register():
    from . import ui
    ui.register()
    from . import anim
    anim.register_handlers()
    from . import labels
    labels.register()
    from . import solarsystem
    solarsystem.register()
    from . import meteors
    meteors.register()


def unregister():
    from . import meteors
    meteors.unregister()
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