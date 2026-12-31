# SPDX-License-Identifier: GPL-3.0-or-later
"""Анимация (этап 5, bpy-слой): хэндлер обновления планет и Луны.

Жёсткое вращение неба (звёзды/созвездия/астеризмы/эклиптика) делает
драйвер на empty NightSkyCelestial (см. gen/__init__) — это дёшево и
надёжно на рендере (depsgraph). Этот хэндлер дополняет его только для
телец с независимым движением: NightSkyPlanets (вершины mesh) и
NightSkyMoon (позиция + фаза — поворот градиента шейдера).

Модельное время: t = base + (frame − base_frame) × hours_per_frame;
base_frame хранится в кастомной проперти сцены "nightsky_base_frame"
(выставляется при генерации). period_s = 0 → dt = 0 (статичное небо).

Луна (рефактор grant, 2026-12): кроме позиции каждый кадр обновляются
ориентация (базис +X → центр мира, +Z → северный полюс Луны; заменил
Damped Track-констрейгент) и SunDir шейдера фазы (направление на
Солнце в локальной системе Луны).

Регистрация: register_handlers()/unregister_handlers() из register()/
unregister() аддона; хэндлер идемпотентен и молчит при отсутствии
объектов/пропертей (кадры без сгенерированной сцены не должны спамить).
"""

from __future__ import annotations

import bpy

from ..astro.anim import hours_per_frame
from ..astro.layout import celestial_to_position
from ..astro.moon import (
    moon_geocentric_state,
    moon_orientation_basis,
    sun_direction_object_frame,
)
from ..astro.planets import (
    PLANETS,
    planet_geocentric_radec_deg,
    sun_geocentric_state,
)
from ..astro.time_sideral import julian_date, lst_degrees, parse_utc
from ..gen.moon import basis_to_euler

PLANETS_OBJECT_PREFIX = "NightSkyPlanet_"
MOON_OBJECT_NAME = "NightSkyMoon"
MOON_MATERIAL_NAME = "NSS_Moon"
SUN_OBJECT_NAME = "NightSkySun"

_handlers_installed = False
#: уже показанные ошибки frame-хэндлера (чтобы не спамить консоль)
_reported_errors: set[str] = set()
_zero_period_reported = False


def _model_time_hours(scene, settings) -> float:
    """Смещение модельного времени (часы) от момента генерации."""
    period = getattr(settings, "sky_rotation_period_s", 0.0)
    if not period or period <= 0.0:
        return 0.0
    base_frame = scene.get("nightsky_base_frame", scene.frame_start)
    return (scene.frame_current - base_frame) * hours_per_frame(
        period, scene.render.fps
    )


def update_planets(settings, jd_anim: float) -> None:
    """Переместить объекты планет (NightSkyPlanet_<name>) на момент jd_anim.

    Каждая планета — отдельный объект с одновершинным mesh в локальном
    начале координат: позиция задаётся location объекта, mesh не меняется.
    """
    lst = lst_degrees(jd_anim, settings.longitude)
    for name in PLANETS:
        obj = bpy.data.objects.get(f"{PLANETS_OBJECT_PREFIX}{name}")
        if obj is None:
            continue
        ra, dec = planet_geocentric_radec_deg(jd_anim, name)
        obj.location = celestial_to_position(
            ra, dec, lst, settings.latitude, settings.sphere_radius
        )


def update_moon(settings, jd_anim: float) -> None:
    """Обновить позицию, ориентацию и фазу NightSkyMoon.

    Ориентация — свой базис (без констрейгентов): +X из Луны в центр
    мира, +Z на северный полюс Луны (доворот диска физически корректен
    для точки наблюдения и времени). Фаза — вход SunDir шейдера
    NSS_Moon_Shader: направление на Солнце в локальной системе Луны
    (полная Луна = SunDir ≈ +X, новая = −X).
    """
    obj = bpy.data.objects.get(MOON_OBJECT_NAME)
    if obj is None:
        return
    lst = lst_degrees(jd_anim, settings.longitude)

    state = moon_geocentric_state(jd_anim)
    basis = moon_orientation_basis(
        state["ra_deg"], state["dec_deg"], lst, settings.latitude, jd_anim
    )
    position = celestial_to_position(
        state["ra_deg"], state["dec_deg"], lst,
        settings.latitude, settings.sphere_radius,
    )

    obj.location = position
    obj.rotation_euler = basis_to_euler(basis)

    sun_dir_obj = sun_direction_object_frame(
        jd_anim, lst, settings.latitude, basis,
    )
    mat = bpy.data.materials.get(MOON_MATERIAL_NAME)
    if mat is not None and mat.use_nodes:
        shader_node = mat.node_tree.nodes.get("MoonShader")
        if shader_node is not None:
            shader_node.inputs["SunDir"].default_value = sun_dir_obj


def update_sun(settings, jd_anim: float) -> None:
    """Переместить объект Солнца NightSkySun на момент jd_anim.

    Ориентация не обновляется: икосфера одинаково выглядит с любых
    ракурсов. Радиус (угловой размер) фиксируется при генерации —
    за анимацию расстояние Земля–Солнце меняется ничтожно.
    """
    obj = bpy.data.objects.get(SUN_OBJECT_NAME)
    if obj is None:
        return
    lst = lst_degrees(jd_anim, settings.longitude)
    state = sun_geocentric_state(jd_anim)
    obj.location = celestial_to_position(
        state["ra_deg"], state["dec_deg"], lst,
        settings.latitude, settings.sphere_radius,
    )


def _sync_driver_props(scene, settings) -> None:
    """Синхронизировать кастомные проперти драйвера на NightSkyCelestial.

    Драйвер-переменные в 5.3 читают только с Object, поэтому period/fps
    лежат кастомными пропертями на empty. Хэндлер срабатывает после
    оценки depsgraph — возможна задержка в один кадр после изменения
    пропертей в панели (несущественно для анимации).
    """
    celestial = bpy.data.objects.get("NightSkyCelestial")
    if celestial is None:
        return
    celestial["nightsky_period_s"] = float(
        getattr(settings, "sky_rotation_period_s", 0.0)
    )
    celestial["nightsky_fps"] = float(scene.render.fps)


def _frame_handler(scene) -> None:
    """frame_change_post: планетами, Луной и Солнцем — если сцена есть.

    Исключения не роняют Blender, но печатаются в системную консоль
    (Window > Toggle System Console) по одному разу на тип ошибки —
    прежнее молчание делало диагностику невозможной.
    """
    global _zero_period_reported
    try:
        settings = scene.night_sky
        if not hasattr(settings, "sky_rotation_period_s"):
            return
        _sync_driver_props(scene, settings)
        if not settings.sky_rotation_period_s or settings.sky_rotation_period_s <= 0.0:
            if not _zero_period_reported:
                _zero_period_reported = True
                print(
                    "[Night Sky] Период вращения = 0: планеты/Луна/Солнце "
                    "статичны (задай 'Период вращения, с' в панели)."
                )
            return
        _zero_period_reported = False
        base_jd = julian_date(parse_utc(settings.date_time_utc))
        dt_hours = _model_time_hours(scene, settings)
        jd_anim = base_jd + dt_hours / 24.0
        update_planets(settings, jd_anim)
        update_moon(settings, jd_anim)
        update_sun(settings, jd_anim)
    except Exception as exc:  # noqa: BLE001 — хэндлер не должен ронять Blender
        import traceback
        tb = traceback.format_exc()
        key = tb.splitlines()[-1] if tb.splitlines() else str(exc)
        if key not in _reported_errors:
            _reported_errors.add(key)
            print("[Night Sky] Ошибка frame-хэндлера (один раз на тип):\n" + tb)


def register_handlers() -> None:
    """Идемпотентная регистрация frame_change_post-хэндлера."""
    global _handlers_installed
    if _handlers_installed:
        return
    bpy.app.handlers.frame_change_post.append(_frame_handler)
    _handlers_installed = True


def unregister_handlers() -> None:
    """Снять хэндлер (идемпотентно)."""
    global _handlers_installed
    if _frame_handler in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(_frame_handler)
    _handlers_installed = False