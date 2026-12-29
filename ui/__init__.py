# SPDX-License-Identifier: GPL-3.0-or-later
"""UI аддона: панель параметров в N-sidebar View3D.

Этап скаффолда: панель с параметрами сцены и оператор-заглушка генерации.
Полноценная генерация геометрии — этап 3.
"""

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    PointerProperty,
    StringProperty,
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
    date_time_utc: StringProperty(
        name="Дата/время (UTC)",
        default="2000-01-01 00:00:00",
        description=(
            "Момент наблюдения в формате YYYY-MM-DD HH:MM:SS (UTC). "
            "Примечание: IntProperty subtype='DATE_TIME' не поддерживается "
            "в Blender 5.3 — используем ISO-строку."
        ),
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
    """Построить/перестроить модель неба (этап 3b: звёздное поле)"""

    bl_idname = "nightsky.generate"
    bl_label = "Сгенерировать небо"

    def execute(self, context):
        from .. import gen
        try:
            gen.generate(context)
        except Exception as exc:  # noqa: BLE001
            self.report({"ERROR"}, f"Ошибка генерации: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, "Модель неба построена")
        return {"FINISHED"}


class NIGHTSKY_PT_main(Panel):
    """Панель параметров Night Sky в N-sidebar View3D."""

    bl_idname = "VIEW3D_PT_nightsky"
    bl_label = "Night Sky"

    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Night Sky'

    def draw(self, context):
        layout = self.layout
        settings = context.scene.night_sky

        box = layout.box()
        box.label(text="Точка наблюдения", icon='EMPTY_AXIS')
        box.prop(settings, "latitude")
        box.prop(settings, "longitude")
        box.prop(settings, "date_time_utc")
        box.prop(settings, "sphere_radius")

        box = layout.box()
        box.label(text="Небо", icon='MAT_SPHERE_SKY')
        box.prop(settings, "star_size_mode")
        box.prop(settings, "show_constellations")
        box.prop(settings, "show_asterisms")
        box.prop(settings, "show_planets")
        box.prop(settings, "show_ecliptic")

        box = layout.box()
        box.label(text="Луна", icon='SPHERE')
        box.prop(settings, "show_moon")
        if settings.show_moon:
            box.prop(settings, "moon_visual_scale")

        box = layout.box()
        box.label(text="Окружение", icon='WORLD')
        box.prop(settings, "horizon_mode")
        box.prop(settings, "sky_rotation_speed")

        layout.operator("nightsky.generate", icon='FILE_REFRESH')


classes = (
    NightSkySettings,
    NIGHTSKY_OT_generate,
    NIGHTSKY_PT_main,
)


def register():
    """Идемпотентная регистрация.

    Защита от 'register_class(...): already registered as a subclass':
    повторный register() того же модуля не дублирует классы, а старая копия
    аддона, оставшаяся в Blender, даёт внятную ошибку вместо RuntimeError.
    """
    from bpy.types import Scene
    for cls in classes:
        existing = getattr(bpy.types, cls.__name__, None)
        if existing is cls:
            continue  # уже зарегистрирован этим же классом
        if existing is not None:
            raise RuntimeError(
                f"{cls.__name__} уже зарегистрирован другим модулем — в Blender "
                "осталась старая копия аддона. Удалите/отключите её "
                "(Preferences → Add-ons) и перезапустите Blender."
            )
        bpy.utils.register_class(cls)
    if not hasattr(Scene, "night_sky"):
        Scene.night_sky = PointerProperty(type=NightSkySettings)


def unregister():
    from bpy.types import Scene
    if hasattr(Scene, "night_sky"):
        del Scene.night_sky
    for cls in reversed(classes):
        if getattr(bpy.types, cls.__name__, None) is cls:
            bpy.utils.unregister_class(cls)
