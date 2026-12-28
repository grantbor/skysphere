# SPDX-License-Identifier: GPL-3.0-or-later
"""UI аддона: панель параметров в N-sidebar View3D.

Этап скаффолда: панель с параметрами сцены и оператор-заглушка генерации.
Полноценная генерация геометрии — этап 3.
"""

from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
)
from bpy.types import Operator, Panel, PropertyGroup


class NightSkySettings(PropertyGroup):
    """Параметры модели неба (хранятся на сцене)."""

    sphere_radius: FloatProperty(
        name="Радиус сферы, м",
        default=100.0,
        min=0.001,
        soft_max=100000.0,
    )
    latitude: FloatProperty(
        name="Широта, °",
        default=55.7558,
        min=-90.0,
        max=90.0,
    )
    longitude: FloatProperty(
        name="Долгота (вост.), °",
        default=37.6173,
        min=-180.0,
        max=180.0,
    )
    date_time_utc: IntProperty(
        name="Дата/время (UTC)",
        subtype="DATE_TIME",
        default=946684800,  # 2000-01-01 00:00 UTC
    )
    star_size_mode: EnumProperty(
        name="Размер звёзд",
        items=(
            ("MAGNITUDE", "Реальная магнитуда", "Радиус диска пропорционален яркости"),
            ("UNIFORM", "Единый размер", "Один размер для всех звёзд"),
            ("UNIFORM_PLUS", "Единый + выбранные", "Увеличенные звёзды помечаются весами вершин"),
        ),
        default="MAGNITUDE",
    )
    show_constellations: BoolProperty(name="Созвездия", default=True)
    show_asterisms: BoolProperty(name="Астеризмы", default=False)
    show_planets: BoolProperty(name="Планеты", default=True)
    show_moon: BoolProperty(name="Луна", default=True)
    moon_visual_scale: FloatProperty(
        name="Масштаб Луны",
        default=1.0,
        min=0.01,
        max=100.0,
        description="1.0 = реальный угловой размер",
    )
    show_ecliptic: BoolProperty(name="Эклиптика", default=False)
    horizon_mode: EnumProperty(
        name="Горизонт",
        items=(
            ("NONE", "Нет", ""),
            ("LINE", "Линия", "Кривая по alt = 0"),
            ("GROUND", "Земля", "Непрозрачная нижняя полусфера"),
        ),
        default="LINE",
    )
    sky_rotation_speed: FloatProperty(
        name="Скорость вращения неба",
        default=0.0,
        description="Множитель угловой скорости вращения небесной сферы "
                    "(1.0 = звёздные сутки за 24 часа анимации)",
    )


class NIGHTSKY_OT_generate(Operator):
    """Построить/перестроить модель неба (заглушка этапа 1)"""

    bl_idname = "nightsky.generate"
    bl_label = "Сгенерировать небо"

    def execute(self, context):
        self.report({"WARNING"}, "Генерация будет реализована на этапе 3")
        return {"CANCELLED"}


classes = (
    NightSkySettings,
    NIGHTSKY_OT_generate,
)


def register():
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)
    from bpy.types import Scene
    Scene.night_sky = PointerProperty(type=NightSkySettings)


def unregister():
    from bpy.utils import unregister_class
    del Scene.night_sky
    for cls in reversed(classes):
        unregister_class(cls)