# SPDX-License-Identifier: GPL-3.0-or-later
"""UI аддона: панель параметров в N-sidebar View3D.

Этап скаффолда: панель с параметрами сцены и оператор-заглушка генерации.
Полноценная генерация геометрии — этап 3.
"""

import bpy
from bpy.props import (
    BoolProperty,
    FloatProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

from ..astro.input_parsing import compose_utc, parse_location


def _apply_location(self, context) -> None:
    """Update-колбэк поля «Широта°, Долгота» → канонические lat/lon.

    При некорректном вводе канонические значения не трогаются
    (генерация продолжит работать со старыми координатами).
    """
    try:
        lat, lon = parse_location(self.location)
    except ValueError:
        return
    self.latitude = lat
    self.longitude = lon


def _apply_date(self, context) -> None:
    """Update-колбэк полей дата/время → каноническая ISO-строка UTC.

    Читаются оба поля: если любое не разобрано, каноническое значение
    date_time_utc остаётся прежним.
    """
    try:
        utc = compose_utc(self.date, self.time)
    except ValueError:
        return
    self.date_time_utc = utc


class NightSkySettings(PropertyGroup):
    """Параметры модели неба (хранятся на сцене).

    Пользовательский ввод — поля location/date/time (форматы Google/Yandex
    и YYYYMMDD/HHMMSS); канонические latitude/longitude/date_time_utc
    заполняются их update-колбэками и читаются генератором/анимацией.
    """

    sphere_radius: FloatProperty(
        name="Радиус сферы, м",
        default=100.0,
        min=0.001,
        soft_max=100000.0,
    )

    # --- пользовательский ввод ---
    location: StringProperty(
        name="",
        default="55.7558, 37.6173",
        description=(
            "Широта и долгота в формате Google/Yandex: "
            "«55.018069, 82.944806» или то же без запятой "
            "«55.018069 82.944806». Широта ±90°, долгота ±180°."
        ),
        update=_apply_location,
    )
    date: StringProperty(
        name="Дата",
        default="20000101",
        description="Момент наблюдения в UTC, формат YYYYMMDD (год/месяц/день)",
        update=_apply_date,
    )
    time: StringProperty(
        name="Время",
        default="000000",
        description=(
            "Время в UTC, формат HHMMSS (часы/минуты/секунды); "
            "допустимо HHMM (секунды = 00)"
        ),
        update=_apply_date,
    )

    # --- канонические значения (читает gen/ и anim/) ---
    latitude: FloatProperty(
        name="Широта, °",
        default=55.7558,
        min=-90.0,
        max=90.0,
        description="Каноническое значение; заполняется из поля «Широта°, Долгота»",
    )
    longitude: FloatProperty(
        name="Долгота (вост.), °",
        default=37.6173,
        min=-180.0,
        max=180.0,
        description="Каноническое значение; заполняется из поля «Широта°, Долгота»",
    )
    date_time_utc: StringProperty(
        name="Дата/время (UTC)",
        default="2000-01-01 00:00:00",
        description=(
            "Каноническое значение «YYYY-MM-DD HH:MM:SS»; заполняется из "
            "полей Дата/Время. IntProperty subtype='DATE_TIME' не "
            "поддерживается в Blender 5.3 — отсюда строка."
        ),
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
    show_sun: BoolProperty(name="Солнце", default=True)
    sun_visual_scale: FloatProperty(
        name="Масштаб Солнца",
        default=1.0,
        min=0.01,
        max=100.0,
        description="1.0 = реальный угловой размер (≈0.53°, зависит от расстояния)",
    )
    show_ecliptic: BoolProperty(name="Эклиптика", default=False)
    show_horizon: BoolProperty(
        name="Горизонт",
        default=True,
        description=(
            "Слой горизонта; режим «линия ↔ земля» переключается входом "
            "Ground в GN-модификаторе NSS_Horizon"
        ),
    )
    sky_rotation_period_s: FloatProperty(
        name="Период вращения, с",
        default=0.0,
        min=0.0,
        soft_max=3600.0,
        description=(
            "Секунд на один полный оборот неба при текущем fps (управляется"
            " таймлайном); 0 = без вращения. Планеты и Луна движутся по"
            " собственным эфемеридам синхронно с этим временем."
        ),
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
            import traceback
            tb_text = traceback.format_exc()
            # полная трассировка — в консоль Blender (Window > Toggle
            # System Console); в репорт — исключение и место в коде
            print("[Night Sky] Ошибка генерации:\n" + tb_text)
            file_lines = [
                line.strip()
                for line in tb_text.splitlines()
                if line.strip().startswith('File "')
            ]
            where = file_lines[-1] if file_lines else ""
            self.report(
                {"ERROR"},
                f"Ошибка генерации: {exc} | {where}"
                if where else f"Ошибка генерации: {exc}",
            )
            return {"CANCELLED"}
        self.report({"INFO"}, "Модель неба построена")
        return {"FINISHED"}


class NIGHTSKY_PT_main(Panel):
    """Панель параметров Night Sky в N-sidebar View3D."""

    bl_idname = "VIEW3D_PT_nightsky"
    bl_label = "Night Sky"

    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    # N-вкладка Cosmos (решение grant, 2026-06): панель пока одна —
    # Night Sky; остальные разделы Cosmos добавятся по мере портирования
    bl_category = 'Cosmos'

    def draw(self, context):
        layout = self.layout
        settings = context.scene.night_sky

        box = layout.box()
        box.label(text="Точка наблюдения", icon='EMPTY_AXIS')
        box.label(text="Широта°, Долгота°")
        box.prop(settings, "location", text="")
        row = box.row(align=True)
        row.prop(settings, "date")
        row.prop(settings, "time")
        box.prop(settings, "sphere_radius")

        box = layout.box()
        box.label(text="Небо", icon='MAT_SPHERE_SKY')
        box.prop(settings, "show_constellations")
        box.prop(settings, "show_asterisms")
        box.prop(settings, "show_planets")
        box.prop(settings, "show_ecliptic")
        box.prop(settings, "show_horizon")

        box = layout.box()
        box.label(text="Луна", icon='SPHERE')
        box.prop(settings, "show_moon")
        if settings.show_moon:
            box.prop(settings, "moon_visual_scale")

        box = layout.box()
        box.label(text="Солнце", icon='LIGHT_SUN')
        box.prop(settings, "show_sun")
        if settings.show_sun:
            box.prop(settings, "sun_visual_scale")

        box = layout.box()
        box.label(text="Окружение", icon='WORLD')
        box.prop(settings, "sky_rotation_period_s")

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
