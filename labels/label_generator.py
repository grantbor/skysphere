# SPDX-License-Identifier: GPL-3.0-or-later
"""Модуль Cosmos — Label Generator.

Динамические текстовые метки объектов коллекции с постоянным визуальным
размером: Empty-родитель с ограничениями (следование за объектом, поворот
к камере) + дочерний текст со scale-драйверами по расстоянию до камеры.

Исходник: отдельный аддон grantbor «Text Label Generator» 1.2.0
(Blender 5.0.1); упакован в подпакет Cosmos, bl_info удалён
(метаданные — в blender_manifest.toml).
"""

import bpy
import os
import math
from mathutils import Vector 
from bpy.types import Panel, Operator, PropertyGroup
from bpy.props import (
    StringProperty, FloatProperty, PointerProperty, 
    BoolProperty, FloatVectorProperty, EnumProperty  # <-- Добавлен EnumProperty
)

# ==================== PROPERTIES ====================
class LabelGeneratorProperties(PropertyGroup):
    """Properties for label generator"""
    
    target_collection: PointerProperty(
        name="Target Collection",
        description="Collection containing objects to label",
        type=bpy.types.Collection
    )
    
    suffix: StringProperty(
        name="Suffix to Remove",
        description="Text to remove from end of object names",
        default="_Planet",
        maxlen=32
    )
    
    base_scale: FloatProperty(
        name="Base Scale",
        description="Scale at reference distance",
        default=1.0,
        min=0.1,
        max=10.0,
        precision=2
    )
    
    reference_distance: FloatProperty(
        name="Reference Distance",
        description="Distance at which scale = base scale",
        default=10.0,
        min=1.0,
        max=100.0,
        precision=1
    )
    
    font_path: StringProperty(
        name="Font Path",
        description="Path to font file",
        subtype='FILE_PATH',
        default=""
    )
    
    text_color: FloatVectorProperty(
        name="Text Color",
        subtype='COLOR',
        default=(1.0, 1.0, 1.0, 1.0),
        size=4,
        min=0.0,
        max=1.0
    )
    
    # Horizontal alignment
    align_x_items = [
        ('LEFT', 'Left', 'Align text left'),
        ('CENTER', 'Center', 'Align text center'),
        ('RIGHT', 'Right', 'Align text right'),
    ]
    
    align_x: EnumProperty(
        name="Align X",
        description="Horizontal text alignment",
        items=align_x_items,
        default='CENTER'
    )
    
    # Vertical alignment
    align_y_items = [
        ('TOP', 'Top', 'Align text top'),
        ('CENTER', 'Center', 'Align text center'),
        ('BOTTOM', 'Bottom', 'Align text bottom'),
    ]
    
    align_y: EnumProperty(
        name="Align Y",
        description="Vertical text alignment",
        items=align_y_items,
        default='CENTER'
    )
    
    use_materials: BoolProperty(
        name="Create Materials",
        description="Create materials for text objects",
        default=True
    )
    
    create_collection: BoolProperty(
        name="Create Labels Collection",
        description="Create a separate collection for labels",
        default=True
    )
    
    offset_x: FloatProperty(
        name="Offset X",
        description="X offset in local space (relative to Empty)",
        default=0.0,
        min=-10.0,
        max=10.0,
        precision=2
    )
    
    offset_y: FloatProperty(
        name="Offset Y",
        description="Y offset in local space (relative to Empty)",
        default=1.5,
        min=-10.0,
        max=10.0,
        precision=2
    )
    
    offset_z: FloatProperty(
        name="Offset Z",
        description="Z offset in local space (relative to Empty)",
        default=0.0,
        min=-10.0,
        max=10.0,
        precision=2
    )
    
    use_dimensions: BoolProperty(
        name="Auto Offset",
        description="Automatically offset based on object dimensions",
        default=True
    )

# ==================== FUNCTIONS ====================
def load_font_from_file(filepath):
    """Load a font from file path and return the font datablock"""
    if not filepath or not os.path.exists(filepath):
        return None
    
    for font in bpy.data.fonts:
        if font.filepath == filepath:
            return font
    
    try:
        bpy.ops.font.open(filepath=filepath)
        return bpy.data.fonts[-1]
    except Exception as e:
        print(f"Error loading font {filepath}: {e}")
        return None

def create_text_material(text_obj, color):
    """Create and assign material for text object"""
    
    mat_name = f"Mat_{text_obj.name}"
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    mat.diffuse_color = color
    
    if mat.node_tree:
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        principled = nodes.new(type='ShaderNodeBsdfPrincipled')
        principled.inputs['Base Color'].default_value = color
        principled.inputs['Metallic'].default_value = 0.0
        principled.inputs['Roughness'].default_value = 0.4
        principled.location = (0, 0)
        
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (200, 0)
        
        links.new(principled.outputs['BSDF'], output.inputs['Surface'])
    
    if text_obj.data.materials:
        text_obj.data.materials[0] = mat
    else:
        text_obj.data.materials.append(mat)
    
    return mat

def add_scale_drivers(obj, camera_obj, base_scale, ref_distance):
    """Add drivers to maintain constant visual size on Empty"""
    
    for axis_idx in range(3):
        fcurve = obj.driver_add('scale', axis_idx)
        driver = fcurve.driver
        driver.type = 'SCRIPTED'
        
        # Camera position variables
        for coord, name in enumerate(['x', 'y', 'z']):
            var = driver.variables.new()
            var.name = f'cam{name}'
            var.type = 'TRANSFORMS'
            var.targets[0].id = camera_obj
            var.targets[0].transform_type = f'LOC_{name.upper()}'
            var.targets[0].transform_space = 'WORLD_SPACE'
        
        # Empty position variables
        for coord, name in enumerate(['x', 'y', 'z']):
            var = driver.variables.new()
            var.name = f'obj{name}'
            var.type = 'TRANSFORMS'
            var.targets[0].id = obj
            var.targets[0].transform_type = f'LOC_{name.upper()}'
            var.targets[0].transform_space = 'WORLD_SPACE'
        
        # Formula: scale = base_scale * distance / ref_distance
        driver.expression = (
            f"{base_scale} * "
            f"sqrt((camx - objx)**2 + (camy - objy)**2 + (camz - objz)**2) / "
            f"{ref_distance}"
        )

def calculate_offset(obj, props):
    """Calculate offset vector based on properties"""
    
    if props.use_dimensions:
        dimensions = obj.dimensions
        if dimensions.length_squared < 0.0001:
            return Vector((0, 2, 0))
        else:
            return Vector((
                dimensions.x * props.offset_x,
                dimensions.y * props.offset_y,
                dimensions.z * props.offset_z
            ))
    else:
        return Vector((props.offset_x, props.offset_y, props.offset_z))

def create_label_with_empty(clean_name, target_obj, camera_obj, offset, base_scale, font_path, text_color, use_materials, align_x, align_y, ref_distance=10.0):
    """Create label using Empty parent with all constraints on Empty"""
    
    # 1. Create Empty at target position
    bpy.ops.object.empty_add(type='PLAIN_AXES', location=target_obj.location)
    empty = bpy.context.active_object
    empty.name = f"Empty_{clean_name}"
    empty.empty_display_size = 0.2
    
    # 2. Copy Location on Empty
    loc_constraint = empty.constraints.new(type='COPY_LOCATION')
    loc_constraint.name = "Follow Object"
    loc_constraint.target = target_obj
    loc_constraint.use_offset = False
    
    # 3. Copy Rotation on Empty (from camera)
    rot_constraint = empty.constraints.new(type='COPY_ROTATION')
    rot_constraint.name = "Face Camera"
    rot_constraint.target = camera_obj
    rot_constraint.use_x = True
    rot_constraint.use_y = True
    rot_constraint.use_z = True
    
    # 4. Create text as child of Empty
    bpy.ops.object.text_add(location=offset)  # Local coordinates!
    text_obj = bpy.context.active_object
    text_obj.name = f"Label_{clean_name}"
    text_obj.data.body = clean_name
    text_obj.data.size = base_scale  # Базовый размер
    text_obj.data.align_x = align_x
    text_obj.data.align_y = align_y
    
    # 5. Parent text to Empty
    text_obj.parent = empty
    
    # 6. Load font
    if font_path:
        font = load_font_from_file(font_path)
        if font:
            text_obj.data.font = font
    
    # 7. Create material
    if use_materials:
        create_text_material(text_obj, text_color)
    
    # 8. 🔥 ВАЖНО: Scale drivers на текст, а не на Empty!
    add_scale_drivers(text_obj, camera_obj, 1.0, ref_distance)
    # Заметка: используем base_scale = 1.0, потому что размер уже задан в data.size
    
    return empty, text_obj

def ensure_camera():
    """Get or create active camera"""
    camera = bpy.context.scene.camera
    if not camera:
        bpy.ops.object.camera_add(location=(5, -5, 5))
        camera = bpy.context.active_object
        camera.name = "LabelCamera"
        bpy.context.scene.camera = camera
        print("  ✅ Created new camera: LabelCamera")
    else:
        print(f"  ✅ Using existing camera: {camera.name}")
    return camera

def ensure_labels_collection():
    """Get or create labels collection as direct child of Scene Collection"""
    
    if "Labels" in bpy.data.collections:
        return bpy.data.collections["Labels"]
    else:
        # Создаем коллекцию
        labels_collection = bpy.data.collections.new("Labels")
        
        # Явно добавляем в Scene Collection (корень)
        bpy.context.scene.collection.children.link(labels_collection)
        
        return labels_collection

# ==================== OPERATORS ====================
class LABEL_OT_generate(Operator):
    """Generate text labels for objects in collection"""
    bl_idname = "label.generate"
    bl_label = "Generate Labels"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.label_props
        
        if not props.target_collection:
            self.report({'ERROR'}, "No target collection specified")
            return {'CANCELLED'}
        
        target_collection = props.target_collection
        
        if len(target_collection.objects) == 0:
            self.report({'ERROR'}, "Target collection is empty")
            return {'CANCELLED'}
        
        camera = ensure_camera()
        
        # Получаем или создаем коллекцию ДО цикла
        if props.create_collection:
            labels_collection = ensure_labels_collection()
        
        created = 0
        for obj in target_collection.objects:
            # Skip if object is hidden or not renderable
            if obj.hide_get() or obj.hide_viewport:
                continue
            
            # Skip already created empties and labels
            if obj.type == 'EMPTY' and obj.name.startswith("Empty_"):
                continue
            if obj.type == 'FONT' and obj.name.startswith("Label_"):
                continue
            
            clean_name = obj.name
            if props.suffix and clean_name.endswith(props.suffix):
                clean_name = clean_name[:-len(props.suffix)]
            
            # Calculate offset
            offset = calculate_offset(obj, props)
            
            # 1. СНАЧАЛА создаем объекты
            empty, text_obj = create_label_with_empty(
                clean_name=clean_name,
                target_obj=obj,
                camera_obj=camera,
                offset=offset,
                base_scale=props.base_scale,
                font_path=props.font_path,
                text_color=props.text_color,
                use_materials=props.use_materials,
                align_x=props.align_x,
                align_y=props.align_y,
                ref_distance=props.reference_distance
            )
            
            # 2. ПОТОМ работаем с ними
            if props.create_collection:
                # Перемещаем Empty
                for col in empty.users_collection:
                    col.objects.unlink(empty)
                labels_collection.objects.link(empty)
                
                # 🔥 Явно перемещаем дочерний текст
                for col in text_obj.users_collection:
                    col.objects.unlink(text_obj)
                labels_collection.objects.link(text_obj)
            
            created += 1
            print(f"  ✅ Created: '{clean_name}' with offset {offset}")
        
        self.report({'INFO'}, f"Created {created} labels")
        return {'FINISHED'}

class LABEL_OT_clear(Operator):
    """Remove all generated labels"""
    bl_idname = "label.clear"
    bl_label = "Clear Labels"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        removed = 0
        
        # Находим все Empty, созданные аддоном
        empties = [obj for obj in bpy.data.objects if obj.name.startswith("Empty_")]
        
        for empty in empties:
            # Находим и удаляем дочерние текстовые объекты
            for child in empty.children:
                if child.type == 'FONT' and child.name.startswith("Label_"):
                    bpy.data.objects.remove(child, do_unlink=True)
                    removed += 1
            
            # Удаляем сам Empty
            bpy.data.objects.remove(empty, do_unlink=True)
            removed += 1
        
        # На всякий случай ищем потерянные текстовые объекты
        for obj in list(bpy.data.objects):
            if obj.type == 'FONT' and obj.name.startswith("Label_") and obj.parent is None:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
        
        self.report({'INFO'}, f"Removed {removed} objects")
        return {'FINISHED'}

# ==================== PANELS ====================
class LABEL_PT_main_panel(Panel):
    """Main panel for label generator"""
    bl_label = "Label Generator"
    bl_idname = "LABEL_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cosmos"
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.label_props
        
        # Target selection
        box = layout.box()
        box.label(text="Target", icon='OUTLINER_COLLECTION')
        box.prop(props, "target_collection")
        
        # Text settings
        box = layout.box()
        box.label(text="Text Settings", icon='FONT_DATA')
        box.prop(props, "suffix")
        box.prop(props, "font_path")
        box.prop(props, "text_color")
        
        # Alignment
        row = box.row(align=True)
        row.label(text="Align:")
        row.prop(props, "align_x", expand=True)
        row.prop(props, "align_y", expand=True)
        
        # Scale settings
        box = layout.box()
        box.label(text="Scale Settings", icon='FULLSCREEN_ENTER')
        box.prop(props, "base_scale")
        box.prop(props, "reference_distance")
        
        # Offset Settings
        box = layout.box()
        box.label(text="Offset Settings", icon='EMPTY_ARROWS')
        box.prop(props, "use_dimensions")
        
        if props.use_dimensions:
            col = box.column(align=True)
            col.label(text="Offset Multipliers (relative to object size):")
            col.prop(props, "offset_x", text="X")
            col.prop(props, "offset_y", text="Y")
            col.prop(props, "offset_z", text="Z")
        else:
            col = box.column(align=True)
            col.label(text="Local Offset:")
            col.prop(props, "offset_x", text="X")
            col.prop(props, "offset_y", text="Y")
            col.prop(props, "offset_z", text="Z")
        
        # Options
        box = layout.box()
        box.label(text="Options", icon='SETTINGS')
        box.prop(props, "use_materials")
        box.prop(props, "create_collection")
        
        # Buttons
        layout.separator()
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("label.generate", icon='TEXT')
        
        layout.separator()
        layout.operator("label.clear", icon='TRASH', text="Clear All Labels")

# ==================== REGISTRATION ====================
classes = [
    LabelGeneratorProperties,
    LABEL_OT_generate,
    LABEL_OT_clear,
    LABEL_PT_main_panel,
]

def register():
    """Идемпотентная регистрация (защита как в ui/ Night Sky:
    повторный register() того же модуля не дублирует классы, старая
    копия аддона в Blender даёт внятную ошибку вместо RuntimeError)."""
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
    if not hasattr(bpy.types.Scene, "label_props"):
        bpy.types.Scene.label_props = PointerProperty(type=LabelGeneratorProperties)


def unregister():
    if hasattr(bpy.types.Scene, "label_props"):
        del bpy.types.Scene.label_props
    for cls in reversed(classes):
        if getattr(bpy.types, cls.__name__, None) is cls:
            bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
