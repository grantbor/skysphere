# SPDX-License-Identifier: GPL-3.0-or-later
"""Meteor Showers — модуль Cosmos: облака частиц метеорных потоков.

Референс: meteorshowers.org (Ian Webster; орбиты — NASA CAMS /
Peter Jenniskens). Bundled-каталог — data/meteors/showers.json
(astro/meteor_streams.load_showers); недостающий поток догружается
по родительскому телу через MPC (этап 4c).

Модель: частицы сэмплируются вокруг кеплеровой орбиты родителя
(стратифицированные фазы + гауссова дисперсия в (a, q) — см.
astro/meteor_streams.StreamSpread) и propagируются независимо по
своим орбитам frame-хэндлером. Скорость анимации партиклов
(days_per_frame) НЕ связана со скоростью анимации планет Solar
System — регулируется отдельно (решение grant).

Совпадение координат с Solar System гарантировано структурно:
transform (1 а.е. = 1 юнит, z × z_scale, поворот эклиптики) берётся
из scene.solar_system_props и astro/meteor_streams.to_scene — тот
же конвейер, что и для комет Solar System.

Рендер частиц — GN NSS_Meteors (nodes/nss_meteors.py): вершины mesh
→ Instance on Points; объект-инстанс пользователя со своим материалом
или дефолтная икосфера. Камера НЕ создаётся (решение grant): сцена
строится пользователем поверх уже сгенерированной Solar System.
"""

from __future__ import annotations

from dataclasses import dataclass

import bpy
from bpy.types import Panel, Operator, PropertyGroup
from bpy.props import (
    StringProperty, FloatProperty, IntProperty, BoolProperty,
    PointerProperty, EnumProperty,
)

from ..astro import meteor_streams as MS
from ..astro.input_parsing import parse_date
from ..astro.time_sideral import julian_date
from ..gen.materials import make_emission_material, set_group_material_default
from ..nodes.nss_meteors import build_meteor_node_group

COLLECTION_NAME = "Meteor_Streams"
GENERATED_TAG = "nightsky_generated"
#: имя объекта потока (mesh-вершины = частицы)
STREAM_OBJECT_PREFIX = "MeteorStream_"
#: имя объекта кривой орбиты родителя
PARENT_ORBIT_PREFIX = "MeteorOrbit_"

METEOR_DEFAULT_DATE = "20260101"
METEOR_DEFAULT_COUNT = 3000
METEOR_DEFAULT_DAYS_PER_FRAME = 1.0
METEOR_DEFAULT_INSTANCE_SIZE = 0.02
METEOR_ORBIT_POINTS = 2048

#: каталог потоков (кэш на время сессии)
_showers_cache: list[MS.ShowerEntry] | None = None


def get_showers() -> list[MS.ShowerEntry]:
    global _showers_cache
    if _showers_cache is None:
        _showers_cache = MS.load_showers()
    return _showers_cache


def _shower_enum_items(self, context) -> list[tuple[str, str, str]]:
    return [
        (
            str(s.iau_number),
            s.name,
            f"IAU {s.iau_number} · пик {s.peak} · родитель {s.source_name}",
        )
        for s in get_showers()
    ]


class MeteorSystemProperties(PropertyGroup):
    """Настройки генератора метеорных потоков."""

    shower: EnumProperty(
        name="Поток",
        description="Метеорный поток из bundled-каталога",
        items=_shower_enum_items,
    )
    date: StringProperty(
        name="Эпоха",
        description="Дата эпохи потока (YYYYMMDD, UTC)",
        default=METEOR_DEFAULT_DATE,
        maxlen=8,
    )
    count: IntProperty(
        name="Частиц",
        description="Количество частиц в потоке",
        default=METEOR_DEFAULT_COUNT,
        min=1,
        max=200000,
    )
    spread_a_rel: FloatProperty(
        name="Spread a (rel)",
        description="σ относительного разброса большой полуоси — "
                    "растекание потока вдоль орбиты (phase mixing)",
        default=0.01, min=0.0, soft_max=0.1,
    )
    spread_q_rel: FloatProperty(
        name="Spread q (rel)",
        description="σ относительного разброса перигелия",
        default=0.005, min=0.0, soft_max=0.1,
    )
    spread_angle_deg: FloatProperty(
        name="Spread Angle (°)",
        description="σ углового разброса (i, Ω, ω) — толщина трубки",
        default=1.0, min=0.0, soft_max=30.0,
    )
    seed: IntProperty(
        name="Seed",
        description="Seed детерминированного сэмплирования",
        default=0,
    )
    days_per_frame: FloatProperty(
        name="Дней/кадр",
        description="Скорость анимации частиц (НЕ связана со "
                    "скоростью анимации планет Solar System)",
        default=METEOR_DEFAULT_DAYS_PER_FRAME,
        min=0.0, soft_max=60.0,
    )
    use_instance_object: BoolProperty(
        name="Свой объект-инстанс",
        description="Рендерить частицы объектом из поля ниже "
                    "(с его материалами) вместо дефолтной икосферы",
        default=False,
    )
    instance_object: PointerProperty(
        name="Объект-инстанс",
        description="Объект для рендера всех частиц потока",
        type=bpy.types.Object,
    )
    instance_size: FloatProperty(
        name="Размер инстанса",
        description="Масштаб инстанса частицы",
        default=METEOR_DEFAULT_INSTANCE_SIZE,
        min=0.00001, soft_max=10.0,
    )
    show_parent_orbit: BoolProperty(
        name="Орбита родителя",
        description="Показывать кривую орбиты родительского тела",
        default=True,
    )
    fetch_from_mpc: BoolProperty(
        name="Дозагрузка по MPC URL",
        description="Потока нет в каталоге? Укажите MPC-страницу "
                    "родительского тела — поток будет смоделирован "
                    "вокруг его орбиты (approximation по родителю)",
        default=False,
    )
    mpc_url: StringProperty(
        name="MPC URL",
        description="Ссылка на MPC-страницу родительского тела "
                    "(например, кометы)",
        default="",
    )
    custom_name: StringProperty(
        name="Имя потока",
        description="Имя дозагруженного потока для имён объектов "
                    "(пусто — имя родительского тела)",
        default="",
    )


# ==================== РЕЕСТР ПОТОКОВ И FRAME-ХЭНДЛЕР ====================


@dataclass
class _StreamState:
    """Состояние анимации одного потока (хранится в реестре модуля).

    ВАЖНО: mesh держим ТОЛЬКО по имени (mesh_name), никогда — сырой
    ссылкой: undo/redo освобождает/пересоздаёт datablocks, и запись в
    освобождённый mesh = SIGSEGV (боевой краш Ctrl-Z, 2027-01-01).
    Поля dataclass обязаны быть аннотированы ( NameError без аннотации).
    """

    particles: list
    epoch_jd: float
    days_per_frame: float
    z_scale: float
    rot: tuple | None
    mesh_name: str


_streams: dict[str, _StreamState] = {}
_reported_errors: set[str] = set()


def _resync_registry() -> None:
    """Убрать из реестра записи, чьи объекты/сети пережили undo/redo.

    Вызывается из frame_change_post (дешёво: только проверка имени) и
    из undo_post/redo_post-хэндлеров.
    """
    for name, state in list(_streams.items()):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'MESH':
            del _streams[name]
            continue
        mesh = bpy.data.meshes.get(state.mesh_name)
        # сеть должна существовать и совпадать по числу вершин с
        # реестром — иначе foreach_set запишет за пределы (SIGSEGV)
        if mesh is None or len(mesh.vertices) != len(state.particles):
            del _streams[name]


def update_stream(scene, state: _StreamState) -> None:
    """Пересчитать позиции вершин потока на текущий кадр."""
    mesh = bpy.data.meshes.get(state.mesh_name)
    if mesh is None or len(mesh.vertices) != len(state.particles):
        return
    dt_days = (scene.frame_current - scene.frame_start) * state.days_per_frame
    jd = state.epoch_jd + dt_days
    flat: list[float] = []
    for pos in MS.particle_positions(state.particles, jd):
        x, y, z = MS.to_scene(pos, state.z_scale, state.rot)
        flat.append(x)
        flat.append(y)
        flat.append(z)
    mesh.vertices.foreach_set("co", flat)
    mesh.update()


def _frame_handler(scene) -> None:
    """frame_change_post: обновление частиц всех сгенерированных потоков.

    Печатает ошибки по разу на тип (конвенция anim/ — не глотать
    молча); при отсутствии потоков молчит.
    """
    if not _streams:
        return
    try:
        _resync_registry()
        for name, state in list(_streams.items()):
            update_stream(scene, state)
    except Exception as exc:  # noqa: BLE001 — хэндлер не роняет Blender
        import traceback
        tb = traceback.format_exc()
        key = tb.splitlines()[-1] if tb.splitlines() else str(exc)
        if key not in _reported_errors:
            _reported_errors.add(key)
            print(
                "[Meteor Showers] Ошибка frame-хэндлера "
                f"(один раз на тип): {exc}\n{tb}"
            )


def _undo_handler() -> None:
    """undo_post/redo_post: синхронизировать реестр с состоянием bpy."""
    try:
        _resync_registry()
    except Exception:  # noqa: BLE001 — хэндлер не роняет Blender
        pass


def register_handlers() -> None:
    if _frame_handler not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(_frame_handler)
    for handlers in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _undo_handler not in handlers:
            handlers.append(_undo_handler)


def unregister_handlers() -> None:
    if _frame_handler in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(_frame_handler)
    for handlers in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _undo_handler in handlers:
            handlers.remove(_undo_handler)


# ==================== ГЕНЕРАЦИЯ ====================


def _create_parent_orbit(
    orbit,
    name: str,
    z_scale: float,
    rot,
    collection,
) -> bpy.types.Object | None:
    """Кривая орбиты родителя (один период, равномерно по времени)."""
    from ..astro.ephemeris import K_GAUSS, comet_heliocentric

    period = 2.0 * 3.141592653589793 * abs(orbit.a) ** 1.5 / K_GAUSS
    positions = []
    for i in range(METEOR_ORBIT_POINTS):
        jd = orbit.tp_jd + i * period / METEOR_ORBIT_POINTS
        positions.append(
            MS.to_scene(comet_heliocentric(orbit, jd), z_scale, rot)
        )

    curve = bpy.data.curves.new(
        f"{PARENT_ORBIT_PREFIX}{name}", type='CURVE'
    )
    curve.dimensions = '3D'
    curve.bevel_depth = 0.002
    spline = curve.splines.new('POLY')
    spline.points.add(len(positions) - 1)
    for i, (x, y, z) in enumerate(positions):
        spline.points[i].co = (x, y, z, 1.0)
    spline.use_cyclic_u = True

    obj = bpy.data.objects.new(curve.name, curve)
    obj[GENERATED_TAG] = True
    collection.objects.link(obj)

    mat = make_emission_material("MeteorOrbit")
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return obj


def _clear_stream_objects() -> None:
    """Удалить все объекты потока и орбиты родителя из коллекции."""
    _streams.clear()
    collection = bpy.data.collections.get(COLLECTION_NAME)
    if collection is None:
        return
    for obj in list(collection.objects):
        if obj.name.startswith((STREAM_OBJECT_PREFIX, PARENT_ORBIT_PREFIX)):
            bpy.data.objects.remove(obj, do_unlink=True)
    # уборка осиротевших ресурсов прошлых генераций (каждая генерация
    # создаёт новую GN-группу и материалы; без уборки накапливаются)
    for group in list(bpy.data.node_groups):
        if group.name.startswith("NSS_Meteors") and group.users == 0:
            bpy.data.node_groups.remove(group)
    for mat in list(bpy.data.materials):
        if mat.name in ("NSS_Meteors", "NSS_MeteorOrbit") and mat.users == 0:
            bpy.data.materials.remove(mat)


class METEORS_OT_generate(Operator):
    """Сгенерировать облако частиц выбранного метеорного потока."""

    bl_idname = "meteors.generate"
    bl_label = "Create Meteor Stream"

    def execute(self, context) -> set[str]:
        props = context.scene.meteor_props

        # источник орбиты: bundled-каталог или дозагрузка по MPC URL
        if props.fetch_from_mpc:
            from ..solarsystem.solar_system import solar_get_comet_from_mpc_url
            orbit, parent_name = solar_get_comet_from_mpc_url(props.mpc_url)
            if orbit is None:
                self.report(
                    {'ERROR'},
                    "Не удалось получить орбиту по MPC URL — проверьте "
                    "ссылку (страница должна содержать полные элементы "
                    "e/q/i/Tp)",
                )
                return {'CANCELLED'}
            stream_name = props.custom_name.strip() or parent_name
        else:
            showers = {str(s.iau_number): s for s in get_showers()}
            shower = showers.get(props.shower)
            if shower is None:
                self.report({'ERROR'}, f"поток не найден: {props.shower}")
                return {'CANCELLED'}
            orbit, stream_name = shower.orbit, shower.name

        # дата эпохи (единый парсер Cosmos, конвенция 3a)
        try:
            iso = parse_date(props.date)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        from datetime import datetime, timezone
        epoch_jd = julian_date(
            datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)
        )

        # transform — из пропертей Solar System (совпадение координат)
        solar_props = getattr(context.scene, "solar_system_props", None)
        if solar_props is not None:
            z_scale = solar_props.z_scale
            align = solar_props.align_to_ecliptic
        else:
            z_scale, align = 0.2, True  # дефолты Solar System
        rot = MS.ecliptic_rotation_matrix() if align else None

        spread = MS.StreamSpread(
            a_rel=props.spread_a_rel,
            q_rel=props.spread_q_rel,
            angle_deg=props.spread_angle_deg,
        )
        particles = MS.sample_particles(
            orbit, props.count, spread, props.seed
        )
        if not particles:
            self.report({'ERROR'}, "пустой поток (count=?)")
            return {'CANCELLED'}

        _clear_stream_objects()
        collection = bpy.data.collections.get(COLLECTION_NAME)
        if collection is None:
            collection = bpy.data.collections.new(COLLECTION_NAME)
            context.scene.collection.children.link(collection)

        # mesh частиц: вершины = позиции на эпоху
        positions = [
            MS.to_scene(p, z_scale, rot)
            for p in MS.particle_positions(particles, epoch_jd)
        ]
        mesh = bpy.data.meshes.new(
            f"{STREAM_OBJECT_PREFIX}{stream_name}"
        )
        mesh.from_pydata(positions, [], [])
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        obj[GENERATED_TAG] = True
        collection.objects.link(obj)

        # GN: дефолты сокета интерфейса выставляются до создания
        # модификатора (modifier[identifier] в 5.3 не поддерживается)
        group = build_meteor_node_group(
            use_object_instance=props.use_instance_object,
            instance_object=props.instance_object,
            instance_size=props.instance_size,
            ico_subdivisions=1,
        )
        mat = make_emission_material("Meteors")
        set_group_material_default(group, "Material", mat)
        modifier = obj.modifiers.new(name="NSS_Meteors", type='NODES')
        modifier.node_group = group

        if props.show_parent_orbit:
            _create_parent_orbit(orbit, stream_name, z_scale, rot,
                                 collection)

        _streams[obj.name] = _StreamState(
            particles=particles, epoch_jd=epoch_jd,
            days_per_frame=props.days_per_frame,
            z_scale=z_scale, rot=rot, mesh_name=mesh.name,
        )
        self.report(
            {'INFO'},
            f"Поток {stream_name}: {len(particles)} частиц, эпоха {iso}",
        )
        return {'FINISHED'}


class METEORS_OT_clear(Operator):
    """Удалить сгенерированный поток и орбиту родителя."""

    bl_idname = "meteors.clear"
    bl_label = "Clear Meteor Stream"

    def execute(self, context) -> set[str]:
        _clear_stream_objects()
        return {'FINISHED'}


# ==================== ПАНЕЛЬ ====================


class METEORS_PT_main(Panel):
    bl_label = "Meteor Showers"
    bl_idname = "METEORS_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cosmos"

    def draw(self, context):
        layout = self.layout
        props = context.scene.meteor_props

        layout.prop(props, "shower")
        layout.prop(props, "date")

        col = layout.column(align=True)
        col.prop(props, "count")
        col.prop(props, "seed")

        box = layout.box()
        box.label(text="Дисперсия потока", icon='MOD_PARTICLES')
        box.prop(props, "spread_a_rel")
        box.prop(props, "spread_q_rel")
        box.prop(props, "spread_angle_deg")

        layout.prop(props, "days_per_frame")
        layout.prop(props, "show_parent_orbit")

        box_mpc = layout.box()
        box_mpc.label(text="Нет в каталоге?", icon='INFO')
        box_mpc.prop(props, "fetch_from_mpc")
        if props.fetch_from_mpc:
            box_mpc.prop(props, "mpc_url")
            box_mpc.prop(props, "custom_name")

        box_inst = layout.box()
        box_inst.label(text="Рендер частиц", icon='OUTLINER_OB_MESH')
        box_inst.prop(props, "use_instance_object")
        if props.use_instance_object:
            box_inst.prop(props, "instance_object")
            box_inst.prop(props, "instance_size")

        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("meteors.generate", icon='PLAY')
        row.operator("meteors.clear", icon='TRASH', text="")


classes = (
    MeteorSystemProperties,
    METEORS_OT_generate,
    METEORS_OT_clear,
    METEORS_PT_main,
)


def register() -> None:
    """Идемпотентная регистрация (защита как в solarsystem/)."""
    for cls in classes:
        existing = getattr(bpy.types, cls.__name__, None)
        if existing is cls:
            continue
        if existing is not None:
            raise RuntimeError(
                f"{cls.__name__} уже зарегистрирован другим модулем — в "
                "Blender осталась старая копия аддона. Удалите/отключите "
                "её и перезапустите Blender."
            )
        bpy.utils.register_class(cls)
    if not hasattr(bpy.types.Scene, "meteor_props"):
        bpy.types.Scene.meteor_props = PointerProperty(
            type=MeteorSystemProperties
        )
    register_handlers()


def unregister() -> None:
    unregister_handlers()
    _streams.clear()
    if hasattr(bpy.types.Scene, "meteor_props"):
        del bpy.types.Scene.meteor_props
    for cls in reversed(classes):
        existing = getattr(bpy.types, cls.__name__, None)
        if existing is cls:
            bpy.utils.unregister_class(cls)