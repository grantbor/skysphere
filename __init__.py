# SPDX-License-Identifier: GPL-3.0-or-later
"""Night Sky Sphere — модель небесной сферы для Blender.

Строит воображаемую сферу ночного неба для произвольной точки Земли
и произвольной даты/времени (UTC): звёзды до 6.5m, созвездия IAU,
астеризмы, планеты, Луна с фазами, эклиптика, горизонт.
"""

bl_info = {
    "name": "Night Sky Sphere",
    "author": "Grant",
    "version": (0, 1, 0),
    "blender": (5, 3, 0),
    "location": "View3D > Sidebar (N) > Night Sky",
    "description": (
        "Model the celestial sphere for any location on Earth and any "
        "UTC date/time: naked-eye stars, IAU constellations, asterisms, "
        "planets and the Moon with phases"
    ),
    "category": "3D View",
}


def register():
    from . import ui
    ui.register()
    from . import anim
    anim.register_handlers()


def unregister():
    from . import anim
    anim.unregister_handlers()
    from . import ui
    ui.unregister()


if __name__ == "__main__":
    register()