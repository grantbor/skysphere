# SPDX-License-Identifier: GPL-3.0-or-later
"""Генерация геометрии (bpy-слой).

generate(context) строит модель по настройкам сцены (Scene.night_sky):
звёздное поле, созвездия, астеризмы, планеты, эклиптика, горизонт, Луна.
Жёстко вращающаяся часть (звёзды/созвездия/астеризмы/эклиптика)
парентуется к empty-ригу вращения (этап 5): NightSkyPole (выравнен на
полюс мира) → NightSkyCelestial (драйвер по локальной Z). Горизонт
(наблюдатель-фиксированный), планеты и Луна (независимое движение,
обновляет хэндлер anim/) остаются в мировых координатах.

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
    # дефолтные материалы аддона: по префиксу имени (Material в Blender
    # 5.3 не поддерживает ID-проперти — тег поставить нельзя)
    from .materials import MATERIAL_NAME_PREFIX
    for mat in list(bpy.data.materials):
        if mat.name.startswith(MATERIAL_NAME_PREFIX):
            bpy.data.materials.remove(mat)
    # purge только локальных осиротевших блоков (mesh/material/node group);
    # linked-данные пользователя не трогаем
    bpy.data.orphans_purge(True, False, True)


def _build_rotation_rig(context, settings):
    """Empty-риг вращения: NightSkyPole → NightSkyCelestial + драйвер.

    NightSkyPole статично выравнен так, что его локальная Z направлена
    на северный полюс мира (az = 0, alt = широта). NightSkyCelestial —
    его дочерний empty, вращающийся вокруг локальной Z драйвером:
    период = scene.night_sky.sky_rotation_period_s (секунды при текущем
    fps; 0 = нет вращения), fps = scene.render.fps.

    Момент генерации запоминается в кастомной проперти сцены
    "nightsky_base_frame" — от него драйвер и хэндлер anim/ отсчитывают
    модельное время.

    Возвращает (pole, celestial, inverse_alignment): матрица, обратная
    матрице выравнивания полюса (для matrix_parent_inverse дочерних
    объектов — см. _parent_celestial).
    """
    import bpy
    from mathutils import Vector

    from ..astro.anim import pole_axis_enu

    axis = Vector(pole_axis_enu(settings.latitude))
    quat = axis.to_track_quat('Z', 'Y')
    alignment = quat.to_matrix().to_4x4()

    pole = bpy.data.objects.new("NightSkyPole", None)
    pole[GENERATED_TAG] = True
    pole.empty_display_type = 'PLAIN_AXES'
    pole.empty_display_size = max(settings.sphere_radius * 0.05, 0.1)
    pole.rotation_euler = quat.to_euler()
    context.collection.objects.link(pole)

    celestial = bpy.data.objects.new("NightSkyCelestial", None)
    celestial[GENERATED_TAG] = True
    celestial.empty_display_type = 'SPHERE'
    celestial.empty_display_size = max(settings.sphere_radius * 0.02, 0.05)
    celestial.parent = pole
    context.collection.objects.link(celestial)

    base_frame = context.scene.frame_current
    context.scene["nightsky_base_frame"] = base_frame

    # Драйвер-переменные в Blender 5.3 могут целить только в Object
    # (DriverTarget.id не принимает Scene) — period/fps хранятся
    # кастомными пропертями на самом empty; хэндлер anim/ синхронизирует
    # их с пропертями сцены каждый кадр (допустима задержка в один кадр).
    celestial["nightsky_period_s"] = float(settings.sky_rotation_period_s)
    celestial["nightsky_fps"] = float(context.scene.render.fps)

    fcurve = celestial.driver_add("rotation_euler", 2)
    drv = fcurve.driver
    drv.type = 'SCRIPTED'
    var_period = drv.variables.new()
    var_period.name = "period"
    var_period.type = 'SINGLE_PROP'
    var_period.targets[0].id = celestial
    var_period.targets[0].data_path = '["nightsky_period_s"]'
    var_fps = drv.variables.new()
    var_fps.name = "fps"
    var_fps.type = 'SINGLE_PROP'
    var_fps.targets[0].id = celestial
    var_fps.targets[0].data_path = '["nightsky_fps"]'
    # Знак проверен эмпирически (Blender 5.3): положительный поворот
    # вокруг оси полюса даёт звёздам обратное движение — инвертирован.
    drv.expression = (
        f"-(frame - {base_frame}) * 2*pi / (period * fps)"
        " if period > 0.0 and fps > 0.0 else 0.0"
    )
    return pole, celestial, alignment.inverted()


def _parent_celestial(obj, celestial, inverse_alignment) -> None:
    """Родить объект к NightSkyCelestial, сохранив мировую позицию.

    world = A · R_z(θ) · matrix_parent_inverse · basis, где A —
    выравнивание полюса NightSkyPole. При matrix_parent_inverse = A⁻¹
    и basis = I: при θ = 0 world = I (позиции как сгенерированы), при
    θ ≠ 0 — поворот вокруг оси полюса мира.
    """
    obj.parent = celestial
    obj.matrix_parent_inverse = inverse_alignment


def generate(context) -> None:
    """Перестроить всю модель неба (идемпотентно)."""
    from . import starfield

    cleanup_generated()
    # Указанная дата приходится на ПЕРВЫЙ кадр сцены (решение grant,
    # 2026-12-31): иначе она «сажалась» на кадр с курсором, и анимация
    # отсчитывалась от него — сбивало с толку. base_frame в риге
    # (_build_rotation_rig) затем равен frame_start.
    context.scene.frame_set(context.scene.frame_start)
    settings = context.scene.night_sky

    celestial_objs = []

    celestial_objs.append(starfield.build(context, settings))
    if settings.show_constellations:
        from . import constellations
        celestial_objs.append(constellations.build(context, settings))
    if settings.show_asterisms:
        from . import asterisms
        celestial_objs.extend(asterisms.build(context, settings))
    if settings.show_planets:
        from . import planets
        planets.build(context, settings)
    if settings.show_sun:
        from . import sun
        sun.build(context, settings)
    if settings.show_ecliptic:
        from . import sky_layers
        celestial_objs.append(sky_layers.build_ecliptic(context, settings))
    if settings.show_horizon:
        from . import sky_layers
        sky_layers.build_horizon(context, settings)
    if settings.show_moon:
        from . import moon
        moon.build(context, settings)

    # риг вращения и парентинг жёстко связанной части (этап 5)
    _pole, celestial, inverse_alignment = _build_rotation_rig(
        context, settings
    )
    for obj in celestial_objs:
        if obj is not None:
            _parent_celestial(obj, celestial, inverse_alignment)