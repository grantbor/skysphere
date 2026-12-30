# SPDX-License-Identifier: GPL-3.0-or-later
"""Модуль Cosmos — Solar System + Satellites.

Генератор анимированной Солнечной системы (позиции планет через
skyfield-эфемериды, орбиты из кеплеровых элементов) и генератор
спутниковых группировок (TLE с Celestrak). pandas удалён из зависимостей
(разбор комет больше не требует pandas; данные кометы — обычный dict,
skyfield.mpc.comet_orbit принимает dict наравне с Series).

Исходник: отдельный аддон grantbor «Solar System Utils» 1.0.0
(Blender 5.0.1); упакован в подпакет Cosmos, bl_info удалён
(метаданные — в blender_manifest.toml).
"""

import bpy
import math
import numpy as np
import urllib.request
import urllib.parse
import re
import random
import time
from mathutils import Vector, Matrix
from math import radians, sin, cos, sqrt, atan2, pi, degrees, tan, asin
from datetime import datetime, timedelta, timezone
from bpy.types import Panel, Operator, PropertyGroup
from bpy.props import (StringProperty, FloatProperty, IntProperty, 
                      BoolProperty, PointerProperty, EnumProperty)
# pandas удалён (решение grant, 2026-06): данные кометы передаются
# обычным dict — skyfield.mpc.comet_orbit принимает dict наравне с Series.

# ==================== SKYFIELD CHECK ====================
try:
    from skyfield.api import load
    from skyfield.data import mpc
    from skyfield.constants import GM_SUN_Pitjeva_2005_km3_s2 as GM_SUN
    SKYFIELD_AVAILABLE = True
except ImportError:
    SKYFIELD_AVAILABLE = False
    print("\n⚠️  Skyfield not installed. Install with:")
    print("   pip install skyfield\n")

# ==================== SOLAR SYSTEM CONFIG ====================
SOLAR_DEFAULT_START_DATE = "2026-01-01"
SOLAR_DEFAULT_END_DATE = "2027-01-01"
SOLAR_DEFAULT_DAYS_PER_FRAME = 1
SOLAR_DEFAULT_ALIGN_TO_ECLIPTIC = True
SOLAR_DEFAULT_Z_SCALE = 0.2
SOLAR_DEFAULT_COMET_SIZE = 0.05

SOLAR_PLANET_DATA = [
    {"name": "Mercury", "color": (0.8, 0.77, 0.68, 1.0)},
    {"name": "Venus",   "color": (0.8, 0.5, 0.17, 1.0)},
    {"name": "Earth",   "color": (0.15, 0.3, 0.8, 1.0)},
    {"name": "Mars",    "color": (0.8, 0.05, 0.06, 1.0)},
    {"name": "Jupiter", "color": (0.8, 0.56, 0.15, 1.0)},
    {"name": "Saturn",  "color": (0.8, 0.79, 0.41, 1.0)},
    {"name": "Uranus",  "color": (0.19, 0.62, 0.8, 1.0)},
    {"name": "Neptune", "color": (0.1, 0.18, 0.8, 1.0)}
]

SOLAR_SKYFIELD_NAMES = {
    "Mercury": "MERCURY",
    "Venus": "VENUS", 
    "Earth": "EARTH",
    "Mars": "MARS",
    "Jupiter": "JUPITER BARYCENTER",
    "Saturn": "SATURN BARYCENTER",
    "Uranus": "URANUS BARYCENTER",
    "Neptune": "NEPTUNE BARYCENTER"
}

SOLAR_ORBIT_POINTS = 96
SOLAR_G = 0.000295912208

# ==================== SATELLITE CONFIG ====================
SATELLITE_GROUP_ITEMS = [
    ("starlink", "Starlink", "Starlink constellation"),
    ("gps", "GPS", "GPS constellation"),
    ("glonass", "GLONASS", "GLONASS constellation"),
    ("noaa", "NOAA", "NOAA weather satellites"),
    ("custom", "Custom URL", "Custom TLE URL"),
]

SATELLITE_TLE_URLS = {
    "starlink": "https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle",
    "gps": "https://celestrak.org/NORAD/elements/gp.php?GROUP=gps-ops&FORMAT=tle",
    "glonass": "https://celestrak.org/NORAD/elements/gp.php?GROUP=glo-ops&FORMAT=tle",
    "noaa": "https://celestrak.org/NORAD/elements/gp.php?GROUP=noaa&FORMAT=tle",
}

SATELLITE_DEFAULT_TOTAL_FRAMES = 1000
SATELLITE_DEFAULT_MINUTES_PER_FRAME = 1
SATELLITE_DEFAULT_EARTH_RADIUS = 1.0
SATELLITE_DEFAULT_SATELLITE_SIZE = 0.03
SATELLITE_DEFAULT_ICO_SPHERE_SUBDIVISIONS = 1
SATELLITE_DEFAULT_SHOW_ORBITS = True
SATELLITE_DEFAULT_ORBIT_THICKNESS = 0.005
SATELLITE_DEFAULT_PLANE_OPACITY = 0.2
SATELLITE_DEFAULT_MAX_SATELLITES = 500

# Гравитационный параметр Земли (GM) в км³/с²
GM_EARTH = 398600.4418
EARTH_RADIUS_KM = 6371.0

# ==================== SHARED UTILITIES ====================
def create_orbit_material(name, color, strength=2.0):
    """
    Create advanced material for orbits with emission and transparency for shadows.
    Based on the shader node structure you provided.
    """
    mat_name = f"Orbit_{name}_Mat"
    
    # Check if material already exists
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]
    
    # Create new material
    mat = bpy.data.materials.new(name=mat_name)
    
    # Enable nodes (for Blender 5.0+)
    mat.use_nodes = True
    
    # Clear default nodes
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    # Set material properties (from your script)
    mat.alpha_threshold = 0.5
    mat.line_priority = 0
    mat.max_vertex_displacement = 0.0
    mat.metallic = 0.0
    mat.paint_active_slot = 0
    mat.paint_clone_slot = 0
    mat.pass_index = 0
    mat.refraction_depth = 0.0
    mat.roughness = 0.4
    mat.show_transparent_back = True
    mat.specular_intensity = 0.5
    mat.use_backface_culling = False
    mat.use_backface_culling_lightprobe_volume = True
    mat.use_backface_culling_shadow = False
    mat.use_preview_world = False
    mat.use_raytrace_refraction = False
    mat.use_screen_refraction = False
    mat.use_sss_translucency = False
    mat.use_thickness_from_shadow = False
    mat.use_transparency_overlap = True
    mat.use_transparent_shadow = True
    mat.blend_method = 'HASHED'
    mat.displacement_method = 'BUMP'
    mat.preview_render_type = 'SPHERE'
    mat.surface_render_method = 'DITHERED'
    mat.thickness_mode = 'SPHERE'
    mat.volume_intersection_method = 'FAST'
    mat.specular_color = (1.0, 1.0, 1.0)
    mat.diffuse_color = (0.8, 0.8, 0.8, 1.0)
    mat.line_color = (0.0, 0.0, 0.0, 0.0)
    
    # Create nodes exactly as in your script
    
    # Node: Light Path (for shadow detection)
    light_path = nodes.new(type="ShaderNodeLightPath")
    light_path.location = (-181.28, 373.25)
    light_path.width = 140.0
    
    # Node: Emission
    emission = nodes.new(type="ShaderNodeEmission")
    emission.location = (-185.45, 5.37)
    emission.width = 140.0
    emission.inputs['Color'].default_value = color
    emission.inputs['Strength'].default_value = strength
    
    # Node: Transparent BSDF
    transparent = nodes.new(type="ShaderNodeBsdfTransparent")
    transparent.location = (-177.70, -130.58)
    transparent.width = 140.0
    transparent.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
    
    # Node: Mix Shader
    mix_shader = nodes.new(type="ShaderNodeMixShader")
    mix_shader.location = (16.10, 47.70)
    mix_shader.width = 140.0
    
    # Node: Material Output
    material_output = nodes.new(type="ShaderNodeOutputMaterial")
    material_output.location = (200.0, 0.0)
    material_output.width = 140.0
    material_output.hide = True
    material_output.is_active_output = True
    material_output.inputs[2].default_value = (0.0, 0.0, 0.0)  # Displacement
    material_output.inputs[3].default_value = 0.0  # Thickness
    
    # Create links
    # Light Path: Is Shadow Ray -> Mix Shader Factor
    links.new(light_path.outputs['Is Shadow Ray'], mix_shader.inputs['Factor'])
    
    # Emission -> Mix Shader (first shader)
    links.new(emission.outputs['Emission'], mix_shader.inputs[1])
    
    # Transparent BSDF -> Mix Shader (second shader)
    links.new(transparent.outputs['BSDF'], mix_shader.inputs[2])
    
    # Mix Shader -> Material Output Surface
    links.new(mix_shader.outputs['Shader'], material_output.inputs['Surface'])
    
    return mat

def clear_collection(name):
    """Clear all objects from a collection"""
    if name in bpy.data.collections:
        collection = bpy.data.collections[name]
        for obj in list(collection.objects):
            bpy.data.objects.remove(obj, do_unlink=True)

def ensure_collection(name):
    """Get or create collection WITHOUT clearing"""
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    else:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
        return collection

# ==================== SOLAR SYSTEM GENERATOR ====================
class SolarSystemProperties(PropertyGroup):
    """Property group for solar system add-on settings"""
    start_date: StringProperty(
        name="Start Date",
        description="Animation start date (YYYY-MM-DD)",
        default=SOLAR_DEFAULT_START_DATE,
        maxlen=10
    )
    end_date: StringProperty(
        name="End Date", 
        description="Animation end date (YYYY-MM-DD)",
        default=SOLAR_DEFAULT_END_DATE,
        maxlen=10
    )
    days_per_frame: IntProperty(
        name="Days/Frame",
        description="Number of days per animation frame",
        default=SOLAR_DEFAULT_DAYS_PER_FRAME,
        min=1,
        max=365
    )
    align_to_ecliptic: BoolProperty(
        name="Align to Ecliptic",
        description="Rotate coordinate system to make ecliptic lie in XY plane",
        default=SOLAR_DEFAULT_ALIGN_TO_ECLIPTIC
    )
    z_scale: FloatProperty(
        name="Z Scale",
        description="Scale factor for Z-axis (for visualization)",
        default=SOLAR_DEFAULT_Z_SCALE,
        min=0.0,
        max=1.0,
        precision=2
    )
    comet_url: StringProperty(
        name="MPC URL",
        description="MPC URL for comet/asteroid (optional)",
        default="",
        maxlen=256
    )
    planet_collection: StringProperty(
        name="Planet Collection",
        description="Name of collection containing pre-made planets",
        default="Planets",
        maxlen=64
    )
    use_existing_sun: BoolProperty(
        name="Use Existing Sun",
        description="Use existing Sun object (named 'Sun') for reference",
        default=True
    )

class KeplerianElements:
    """Store Keplerian orbital elements"""
    def __init__(self, a, e, i, Omega, omega, M):
        self.a = a
        self.e = e
        self.i = i
        self.Omega = Omega
        self.omega = omega
        self.M = M

def solar_get_ecliptic_rotation_matrix():
    """Convert from J2000.0 to ecliptic plane"""
    obliquity = math.radians(23.4392911)
    Rx = np.array([
        [1, 0, 0],
        [0, math.cos(-obliquity), -math.sin(-obliquity)],
        [0, math.sin(-obliquity), math.cos(-obliquity)]
    ])
    return Rx

def solar_find_planet_objects(collection_name):
    """Find planet objects in specified collection"""
    planet_objects = {}
    
    collection = bpy.data.collections.get(collection_name)
    if not collection:
        print(f"  ❌ Collection '{collection_name}' not found")
        return {}
    
    for planet_data in SOLAR_PLANET_DATA:
        name = planet_data["name"]
        obj = collection.objects.get(name)
        if obj:
            planet_objects[name] = obj
            print(f"  ✅ Found {name}")
        else:
            found = False
            for coll_obj in collection.objects:
                if coll_obj.name.lower() == name.lower():
                    planet_objects[name] = coll_obj
                    print(f"  ✅ Found {coll_obj.name} as {name}")
                    found = True
                    break
            if not found:
                print(f"  ⚠️  {name} not found")
    
    return planet_objects

def solar_find_sun_object():
    """Find existing Sun object"""
    sun = bpy.data.objects.get("Sun")
    if sun:
        print(f"  ✅ Using existing Sun object")
        return sun
    return None

def solar_state_to_keplerian(r, v, mu=SOLAR_G):
    """Convert state vectors to Keplerian elements"""
    r = np.array(r)
    v = np.array(v)
    
    h = np.cross(r, v)
    h_norm = np.linalg.norm(h)
    
    e_vec = (np.cross(v, h) / mu) - (r / np.linalg.norm(r))
    e = np.linalg.norm(e_vec)
    
    v2 = np.dot(v, v)
    r_norm = np.linalg.norm(r)
    E = v2/2 - mu/r_norm
    a = -mu / (2 * E)
    
    i = math.acos(h[2] / h_norm)
    
    n_vec = np.array([-h[1], h[0], 0])
    n_norm = np.linalg.norm(n_vec)
    
    if n_norm > 1e-10:
        Omega = math.acos(n_vec[0] / n_norm)
        if n_vec[1] < 0:
            Omega = 2*math.pi - Omega
    else:
        Omega = 0
    
    if n_norm > 1e-10 and e > 1e-10:
        cos_omega = np.dot(n_vec, e_vec) / (n_norm * e)
        cos_omega = np.clip(cos_omega, -1, 1)
        omega = math.acos(cos_omega)
        if e_vec[2] < 0:
            omega = 2*math.pi - omega
    else:
        omega = 0
    
    if e > 1e-10:
        cos_nu = np.dot(e_vec, r) / (e * r_norm)
        cos_nu = np.clip(cos_nu, -1, 1)
        nu = math.acos(cos_nu)
        if np.dot(r, v) < 0:
            nu = 2*math.pi - nu
    else:
        if n_norm > 1e-10:
            cos_nu = np.dot(n_vec, r) / (n_norm * r_norm)
            cos_nu = np.clip(cos_nu, -1, 1)
            nu = math.acos(cos_nu)
            if r[2] < 0:
                nu = 2*math.pi - nu
        else:
            nu = math.acos(r[0] / r_norm)
            if r[1] < 0:
                nu = 2*math.pi - nu
    
    M = nu - e * math.sin(nu)
    
    return KeplerianElements(a, e, i, Omega, omega, M)

def solar_keplerian_to_cartesian(elements, num_points=SOLAR_ORBIT_POINTS):
    """Generate orbit points from Keplerian elements"""
    positions = []
    
    for nu in np.linspace(0, 2*math.pi, num_points):
        r = elements.a * (1 - elements.e**2) / (1 + elements.e * math.cos(nu))
        x_orb = r * math.cos(nu)
        y_orb = r * math.sin(nu)
        z_orb = 0
        
        x1 = x_orb * math.cos(elements.omega) - y_orb * math.sin(elements.omega)
        y1 = x_orb * math.sin(elements.omega) + y_orb * math.cos(elements.omega)
        z1 = z_orb
        
        x2 = x1
        y2 = y1 * math.cos(elements.i)
        z2 = y1 * math.sin(elements.i)
        
        x = x2 * math.cos(elements.Omega) - y2 * math.sin(elements.Omega)
        y = x2 * math.sin(elements.Omega) + y2 * math.cos(elements.Omega)
        z = z2
        
        positions.append((x, y, z))
    
    # Отладка: показываем разброс координат (УБРАНО self)
    if positions:
        xs = [p[0] for p in positions]
        ys = [p[1] for p in positions]
        zs = [p[2] for p in positions]
        print(f"  Orbit range: X[{min(xs):.2f}..{max(xs):.2f}], Y[{min(ys):.2f}..{max(ys):.2f}], Z[{min(zs):.2f}..{max(zs):.2f}]")
    
    return positions

def solar_get_comet_from_mpc_url(url):
    """
    Получение данных кометы напрямую из URL страницы MPC.
    """
    import re
    from html.parser import HTMLParser
    
    class CometParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_table = False
            self.current_key = None
            self.data = {}
            self.td_count = 0
            self.in_orbit = False
            self.table_count = 0
            self.current_table = []
            
        def handle_starttag(self, tag, attrs):
            if tag == 'table':
                self.in_table = True
                self.td_count = 0
                self.table_count += 1
                self.current_table = []
            elif tag == 'td' and self.in_table:
                self.td_count += 1
                
        def handle_endtag(self, tag):
            if tag == 'table':
                self.in_table = False
                if self.current_table:
                    for key, value in self.current_table:
                        self.data[key] = value
                self.current_table = []
                
        def handle_data(self, data):
            if 'Orbit' in data:
                self.in_orbit = True
                
            if self.in_table and data.strip() and self.in_orbit:
                clean = ' '.join(data.strip().split())
                
                if self.td_count % 2 == 1:
                    self.current_key = clean.lower()
                else:
                    if self.current_key and clean:
                        try:
                            if re.match(r'^[+-]?\d*\.?\d+$', clean):
                                if '.' in clean:
                                    val = float(clean)
                                else:
                                    val = int(clean)
                            else:
                                val = clean
                            self.current_table.append((self.current_key, val))
                        except ValueError:
                            self.current_table.append((self.current_key, clean))
                        self.current_key = None
    
    try:
        print(f"\nFetching comet data from MPC URL...")
        headers = {'User-Agent': 'Mozilla/5.0'}
        req = urllib.request.Request(url, headers=headers)
        
        with urllib.request.urlopen(req, timeout=30) as response:
            html = response.read().decode('utf-8')
        
        parser = CometParser()
        parser.feed(html)
        
        name_match = re.search(r'<h3>([^<]+)</h3>', html)
        comet_name = name_match.group(1).strip() if name_match else "Unknown"
        
        comet_data = {}
        perihelion_jd = None
        
        for key, value in parser.data.items():
            if 'eccentricity' in key:
                comet_data['eccentricity'] = value
            elif 'perihelion distance' in key:
                comet_data['perihelion_distance_au'] = value
            elif 'inclination' in key:
                comet_data['inclination'] = value
            elif 'argument of perihelion' in key:
                comet_data['argument_of_perihelion_degrees'] = value
            elif 'ascending node' in key:
                comet_data['longitude_of_ascending_node_degrees'] = value
            elif 'perihelion jd' in key:
                perihelion_jd = value
        
        required = ['eccentricity', 'perihelion_distance_au', 'inclination']
        if all(r in comet_data for r in required) and perihelion_jd:
            print(f"\n  ✅ Found comet: {comet_name}")
            
            from skyfield.api import load
            ts = load.timescale()
            t = ts.tt(jd=perihelion_jd)
            
            mpc_data = {
                'designation': comet_name,
                'epoch': 'J2000',
                'perihelion_year': t.utc.year,
                'perihelion_month': t.utc.month,
                'perihelion_day': int(t.utc.day),
                'perihelion_distance_au': comet_data['perihelion_distance_au'],
                'eccentricity': comet_data['eccentricity'],
                'inclination_degrees': comet_data['inclination'],
                'argument_of_perihelion_degrees': comet_data.get('argument_of_perihelion_degrees', 0.0),
                'longitude_of_ascending_node_degrees': comet_data.get('longitude_of_ascending_node_degrees', 0.0),
                'ref': 'MPC',
            }
            
            # dict вместо pd.Series: consumer использует .get(), а
            # skyfield.mpc.comet_orbit принимает dict
            return mpc_data, comet_name
        
        return None, None
        
    except Exception as e:
        print(f"  ❌ Error: {str(e)}")
        return None, None

def solar_get_planet_position_at_date(planet_name, date_obj, planets, sun, ts, rot_matrix):
    """Get planet position at specific date"""
    skyfield_name = SOLAR_SKYFIELD_NAMES[planet_name]
    target = planets[skyfield_name]
    
    t = ts.utc(date_obj.year, date_obj.month, date_obj.day)
    astrometric = (target - sun).at(t)
    pos = astrometric.position.au
    
    if rot_matrix is not None:
        pos = np.dot(rot_matrix, pos)
    
    return pos

def solar_create_comet_orbit(comet_series, name, rot_matrix, z_scale):
    """Create comet orbit with appropriate number of revolutions"""
    if not SKYFIELD_AVAILABLE:
        return None
    
    eph = load('de421.bsp')
    sun = eph['sun']
    ts = load.timescale()
    
    try:
        comet_sky = sun + mpc.comet_orbit(comet_series, ts, GM_SUN)
        
        # Получаем дату перигелия
        perihelion_jd = comet_series.get('perihelion_jd', 
                         comet_series.get('t', 2456625.27905))
        t_peri = ts.tt(jd=perihelion_jd)
        peri_date = datetime(t_peri.utc.year, t_peri.utc.month, int(t_peri.utc.day))
        
        positions = []
        num_points = SOLAR_ORBIT_POINTS * 2
        e = comet_series.get('eccentricity', 1.0)
        
        # Определяем диапазон для орбиты
        if e < 1.0:
            # Периодическая комета - один оборот
            period_years = comet_series.get('period', 5.5)
            period_days = period_years * 365.25
            orbit_start = peri_date - timedelta(days=period_days/2)
            orbit_end = peri_date + timedelta(days=period_days/2)
        else:
            # Непериодическая - дуга 50 лет
            orbit_start = peri_date - timedelta(days=25*365.25)
            orbit_end = peri_date + timedelta(days=25*365.25)
        
        # Ограничиваем диапазон эфемеридами
        orbit_start = max(orbit_start, datetime(1900, 1, 1))
        orbit_end = min(orbit_end, datetime(2050, 1, 1))
        
        total_days = (orbit_end - orbit_start).days
        
        for i in range(num_points):
            t_date = orbit_start + timedelta(days=(i / (num_points-1)) * total_days)
            t = ts.utc(t_date.year, t_date.month, t_date.day)
            
            try:
                pos = (comet_sky - sun).at(t).position.au
                if rot_matrix is not None:
                    pos = np.dot(rot_matrix, pos)
                positions.append((pos[0], pos[1], pos[2]))
            except:
                continue
        
        if len(positions) >= 3:
            return solar_create_3d_orbit(positions, f"Comet_{name}", 
                                       color=(1.0, 0.8, 0.3, 1.0), 
                                       is_comet=True, z_scale=z_scale)
        else:
            print(f"  ⚠️ Not enough points for comet orbit")
            return None
            
    except Exception as e:
        print(f"  ❌ Error creating comet orbit: {str(e)}")
        return None

def solar_create_3d_orbit(positions, name, color=(0.3, 0.3, 0.8, 1.0), is_comet=False, z_scale=SOLAR_DEFAULT_Z_SCALE, strength=2.0):
    """Create smooth orbit curve from positions with advanced emission material"""
    if len(positions) < 3:
        return None
    
    # Create or get Orbits collection
    orbits_collection = ensure_collection("Solar_Orbits")
    
    # Create curve
    curve_data = bpy.data.curves.new(name=f"Orbit_{name}_Curve", type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.bevel_depth = 0.005 if is_comet else 0.002
    curve_data.resolution_u = 64
    
    # Poly spline
    spline = curve_data.splines.new('POLY')
    spline.points.add(len(positions) - 1)
    
    # ===== ИСПРАВЛЕНО: применяем z_scale к точкам орбиты =====
    for i, pos in enumerate(positions):
        spline.points[i].co = (pos[0], pos[1], pos[2] * z_scale, 1)
    
    # Create object
    orbit_obj = bpy.data.objects.new(f"Orbit_{name}", curve_data)
    
    # Link to Orbits collection
    orbits_collection.objects.link(orbit_obj)
    
    # Make active and select
    bpy.ops.object.select_all(action='DESELECT')
    orbit_obj.select_set(True)
    bpy.context.view_layer.objects.active = orbit_obj
    
    # Convert to Bezier
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.curve.select_all(action='SELECT')
    bpy.ops.curve.spline_type_set(type='BEZIER')
    bpy.ops.curve.handle_type_set(type='AUTOMATIC')
    bpy.ops.object.mode_set(mode='OBJECT')
    
    # Create advanced emission material with transparency for shadows
    mat = create_orbit_material(name, color, strength)
    
    # Assign material
    if orbit_obj.data.materials:
        orbit_obj.data.materials[0] = mat
    else:
        orbit_obj.data.materials.append(mat)
    
    return orbit_obj

def solar_setup_animation(planet_objects, comet_obj, comet_series, start_date, end_date, 
                         days_per_frame, align_to_ecliptic, z_scale):
    """Setup animation for planets and comet"""
    if not SKYFIELD_AVAILABLE:
        return 0
    
    eph = load('de421.bsp')
    sun = eph['sun']
    ts = load.timescale()
    rot_matrix = solar_get_ecliptic_rotation_matrix() if align_to_ecliptic else None
    
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")
    
    total_days = (end - start).days
    total_frames = total_days // days_per_frame
    
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = total_frames
    
    for planet_obj in planet_objects.values():
        planet_obj.animation_data_clear()
    
    for planet_name, planet_obj in planet_objects.items():
        print(f"\nAnimating {planet_name}...")
        for frame in range(1, total_frames + 1):
            current_date = start + timedelta(days=(frame-1) * days_per_frame)
            pos = solar_get_planet_position_at_date(planet_name, current_date, eph, sun, ts, rot_matrix)
            # ===== ВАЖНО: применяем z_scale к позиции планеты =====
            pos_scaled = (pos[0], pos[1], pos[2] * z_scale)
            planet_obj.location = pos_scaled
            planet_obj.keyframe_insert(data_path="location", frame=frame)
        print(f"  Created {total_frames} keyframes")
    
    
    if comet_obj and comet_series is not None:
        print(f"\nAnimating comet...")
        try:
            comet_sky = sun + mpc.comet_orbit(comet_series, ts, GM_SUN)
            for frame in range(1, total_frames + 1):
                current_date = start + timedelta(days=(frame-1) * days_per_frame)
                t = ts.utc(current_date.year, current_date.month, current_date.day)
                pos = (comet_sky - sun).at(t).position.au
                if rot_matrix is not None:
                    pos = np.dot(rot_matrix, pos)
                # Для кометы оставляем z_scale
                pos_scaled = (pos[0], pos[1], pos[2] * z_scale)
                comet_obj.location = pos_scaled
                comet_obj.keyframe_insert(data_path="location", frame=frame)
            print(f"  Created {total_frames} keyframes")
        except Exception as e:
            print(f"  ❌ Error animating comet: {str(e)}")
    
    return total_frames

class SOLARSYSTEM_OT_clear_orbits(Operator):
    """Clear previously generated solar system orbits"""
    bl_idname = "solarsystem.clear_orbits"
    bl_label = "Clear Orbits"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        if "Solar_Orbits" in bpy.data.collections:
            orbits_collection = bpy.data.collections["Solar_Orbits"]
            for obj in list(orbits_collection.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            self.report({'INFO'}, "Solar orbits cleared")
        else:
            self.report({'INFO'}, "No solar orbits to clear")
        return {'FINISHED'}

class SOLARSYSTEM_OT_generate(Operator):
    """Generate solar system animation"""
    bl_idname = "solarsystem.generate"
    bl_label = "Create Solar System"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.solar_system_props
        
        if not SKYFIELD_AVAILABLE:
            self.report({'ERROR'}, "Skyfield not installed. Run: pip install skyfield")
            return {'CANCELLED'}
        
        clear_collection("Solar_Orbits")
        clear_collection("Solar_Comets")
        
        planet_objects = solar_find_planet_objects(props.planet_collection)
        
        if not planet_objects:
            self.report({'ERROR'}, "No planets found in specified collection")
            return {'CANCELLED'}
        
        rot_matrix = solar_get_ecliptic_rotation_matrix() if props.align_to_ecliptic else None
        
        eph = load('de421.bsp')
        sun_eph = eph['sun']
        ts = load.timescale()
        start_obj = datetime.strptime(props.start_date, "%Y-%m-%d")
        t0 = ts.utc(start_obj.year, start_obj.month, start_obj.day)
        
        orbit_colors = [
            (0.8, 0.77, 0.68, 1.0), (0.8, 0.5, 0.17, 1.0), (0.15, 0.3, 0.8, 1.0),
            (0.8, 0.05, 0.06, 1.0), (0.8, 0.56, 0.15, 1.0), (0.8, 0.79, 0.41, 1.0),
            (0.19, 0.62, 0.8, 1.0), (0.1, 0.18, 0.8, 1.0)
        ]
        
        for i, (name, planet_obj) in enumerate(planet_objects.items()):
            try:
                target = eph[SOLAR_SKYFIELD_NAMES[name]]
                astrometric = (target - sun_eph).at(t0)
                pos = astrometric.position.au
                vel = astrometric.velocity.au_per_d
                
                if rot_matrix is not None:
                    pos = np.dot(rot_matrix, pos)
                    vel = np.dot(rot_matrix, vel)
                
                elements = solar_state_to_keplerian(pos, vel)
                points = solar_keplerian_to_cartesian(elements)
                
                solar_create_3d_orbit(points, name, orbit_colors[i % len(orbit_colors)], 
                                      z_scale=props.z_scale)
            except Exception as e:
                print(f"Error creating orbit for {name}: {e}")
        
        comet_obj = None
        comet_series = None
        
        if props.comet_url:
            comet_series, comet_name = solar_get_comet_from_mpc_url(props.comet_url)
            if comet_series is not None:
                solar_create_comet_orbit(comet_series, comet_name, rot_matrix, props.z_scale)
                
                comet_sky = sun_eph + mpc.comet_orbit(comet_series, ts, GM_SUN)
                t0_comet = ts.utc(start_obj.year, start_obj.month, start_obj.day)
                pos = (comet_sky - sun_eph).at(t0_comet).position.au
                
                if rot_matrix is not None:
                    pos = np.dot(rot_matrix, pos)
                
                pos_scaled = (pos[0], pos[1], pos[2] * props.z_scale)
                
                bpy.ops.object.empty_add(type='SPHERE', location=pos_scaled)
                comet_obj = bpy.context.active_object
                comet_obj.name = f"Comet_{comet_name}"
                comet_obj.empty_display_size = SOLAR_DEFAULT_COMET_SIZE
                
                comet_collection = ensure_collection("Solar_Comets")
                for col in comet_obj.users_collection:
                    col.objects.unlink(comet_obj)
                comet_collection.objects.link(comet_obj)
        
        solar_setup_animation(planet_objects, comet_obj, comet_series, 
                             props.start_date, props.end_date, 
                             props.days_per_frame, props.align_to_ecliptic, 
                             props.z_scale)
        
        self.report({'INFO'}, f"Solar system generated with {len(planet_objects)} planets")
        return {'FINISHED'}

# ==================== SATELLITE GENERATOR ====================
class SatelliteProperties(PropertyGroup):
    """Property group for satellite generator settings"""
    group_type: EnumProperty(
        name="Constellation",
        description="Satellite constellation type",
        items=SATELLITE_GROUP_ITEMS,
        default='gps'
    )
    custom_url: StringProperty(
        name="Custom URL",
        description="Custom TLE URL (for Custom URL type)",
        default="",
        maxlen=256
    )
    custom_name: StringProperty(
        name="Group Name",
        description="Custom name for the constellation",
        default="Satellites",
        maxlen=64
    )
    total_frames: IntProperty(
        name="Total Frames",
        description="Total number of animation frames",
        default=SATELLITE_DEFAULT_TOTAL_FRAMES,
        min=10,
        max=10000
    )
    minutes_per_frame: IntProperty(
        name="Minutes/Frame",
        description="Number of real minutes per animation frame",
        default=SATELLITE_DEFAULT_MINUTES_PER_FRAME,
        min=1,
        max=1440
    )
    satellite_size: FloatProperty(
        name="Satellite Size",
        description="Size of satellite Ico spheres",
        default=SATELLITE_DEFAULT_SATELLITE_SIZE,
        min=0.001,
        max=1.0,
        precision=3
    )
    ico_subdivisions: IntProperty(
        name="Ico Subdivisions",
        description="Subdivisions for Ico sphere satellites (1=low poly, 2=detailed)",
        default=SATELLITE_DEFAULT_ICO_SPHERE_SUBDIVISIONS,
        min=0,
        max=3
    )
    max_satellites: IntProperty(
        name="Max Satellites",
        description="Maximum number of satellites to create",
        default=SATELLITE_DEFAULT_MAX_SATELLITES,
        min=1,
        max=10000
    )
    show_orbits: BoolProperty(
        name="Show Orbits",
        description="Create orbital trajectory curves",
        default=SATELLITE_DEFAULT_SHOW_ORBITS
    )
    orbit_thickness: FloatProperty(
        name="Orbit Thickness",
        description="Thickness of orbit curves",
        default=SATELLITE_DEFAULT_ORBIT_THICKNESS,
        min=0.001,
        max=0.1,
        precision=3
    )
    earth_radius: FloatProperty(
        name="Earth Radius",
        description="Radius of Earth in Blender Units",
        default=SATELLITE_DEFAULT_EARTH_RADIUS,
        min=0.1,
        max=10.0
    )
    earth_obj_name: StringProperty(
        name="Earth Object",
        description="Name of Earth object (will be created if not exists)",
        default="Earth",
        maxlen=64
    )
    
    starlink_mode: EnumProperty(
            name="Starlink Model",
            description="Which Starlink model to visualize",
            items=[
                ('phase1', "Phase 1 (1584)", "First operational shell - 550km, 53°"),
                ('complete', "Complete (~8000)", "All planned shells"),
                ('real', "Real TLE", "Current real positions from Celestrak"),
            ],
            default='complete'
    )
    
    show_coverage: BoolProperty(
        name="Show Coverage",
        description="Display coverage cones for satellites",
        default=False
    )
    
    coverage_opacity: FloatProperty(
        name="Coverage Opacity",
        description="Opacity of coverage cones",
        default=0.3,
        min=0.0,
        max=1.0,
        precision=2
    )
    
    coverage_mode: EnumProperty(
        name="Coverage Mode",
        description="Type of coverage visualization",
        items=[
            ('full', "Full View", "Show complete field of view"),
            ('beam', "Real Beam", "Show actual antenna beam"),
        ],
        default='full'
    )

def create_emission_material(name, color, strength=1.0):
    """Create or update simple emission material"""
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        for node in nodes:
            if node.type == 'EMISSION':
                node.inputs['Color'].default_value = color
                node.inputs['Strength'].default_value = strength
        return mat
    
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    
    nodes.clear()
    
    emission = nodes.new('ShaderNodeEmission')
    emission.location = (0, 0)
    emission.inputs['Color'].default_value = color
    emission.inputs['Strength'].default_value = strength
    
    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (200, 0)
    links.new(emission.outputs['Emission'], output.inputs['Surface'])
    
    return mat

def get_coverage_angle(satellite_data, visualization_mode='full'):
    """
    Определяет угол раскрыва конуса для разных типов спутников
    
    Args:
        satellite_data: словарь с данными спутника
        visualization_mode: 'full' - полный охват, 'beam' - реальный луч
    
    Returns:
        угол в градусах
    """
    
    # Определяем тип по имени или высоте
    name = satellite_data.get('name', '').lower()
    height = satellite_data.get('height_km', 550)
    
    if 'starlink' in name or height < 1000:
        # Starlink и другие LEO
        if visualization_mode == 'full':
            return 55.0  # Полный угол обзора спутника
        else:
            return 1.5   # Реальный луч антенны
    
    elif 'gps' in name or (20000 > height > 15000):
        # GPS и подобные
        if visualization_mode == 'full':
            return 60.0  # Больший угол из-за высоты
        else:
            # Рассчитываем по формуле: угол = 2 * arcsin(R_earth / (R_earth + h))
            import math
            R_earth = 6371  # км
            angle = 2 * math.degrees(math.asin(R_earth / (R_earth + height)))
            return angle
    
    elif 'glonass' in name or 'глонасс' in name:
        # ГЛОНАСС
        if visualization_mode == 'full':
            return 60.0
        else:
            return 2.6  # Примерно как у GPS
    
    else:
        # Универсальный расчет
        R_earth = 6371
        angle = 2 * math.degrees(math.asin(R_earth / (R_earth + height)))
        return min(angle, 120)  # Ограничиваем сверху

def create_coverage_cone(satellite_obj, satellite_data, earth_radius=1.0, mode='full', opacity=0.3):
    """Создает конус покрытия с Origin в вершине"""
    
    # Позиция спутника
    sat_loc = satellite_obj.location
    earth_center = Vector((0, 0, 0))
    sat_to_earth = earth_center - sat_loc
    distance = sat_to_earth.length
    
    if mode == 'full':
        # ===== FULL BEAM: Конус, охватывающий всю Землю =====
        # Угол раскрыва рассчитывается так, чтобы конус касался краев Земли
        half_angle = asin(earth_radius / distance)
        
        # Высота конуса = расстояние от спутника до центра Земли
        cone_height = distance
        # Радиус основания = Earth_radius
        cone_radius = earth_radius
        
    else:  # 'real' mode
        # ===== REAL BEAM: Конус с реальным углом луча =====
        # Получаем реальный угол для данной группировки
        angle_deg = get_coverage_angle(satellite_data, mode)
        half_angle = radians(angle_deg / 2)
        
        # Высота конуса = расстояние от спутника до центра Земли
        cone_height = distance
        # Радиус основания = высота * tan(угол)
        cone_radius = cone_height * tan(half_angle)
    
    # Создаем конус
    bpy.ops.mesh.primitive_cone_add(
        vertices=32,
        radius1=cone_radius,
        radius2=0,
        depth=cone_height,
        location=(0, 0, 0)
    )
    cone = bpy.context.active_object
    cone.name = f"Cone_{satellite_obj.name}"
    
    # Перемещаем геометрию так, чтобы вершина конуса была в Origin
    bpy.ops.object.select_all(action='DESELECT')
    cone.select_set(True)
    bpy.context.view_layer.objects.active = cone
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    
    # Вершина конуса изначально в -cone_height/2
    # Смещаем на +cone_height/2, чтобы вершина оказалась в 0
    bpy.ops.transform.translate(value=(0, 0, -cone_height/2))
    bpy.ops.object.mode_set(mode='OBJECT')
    
    # Устанавливаем Origin в вершину
    bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='MEDIAN')
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    
    # Поворачиваем конус так, чтобы его ось Z смотрела на Землю
    direction_to_earth = sat_to_earth.normalized()
    rot_quat = direction_to_earth.to_track_quat('Z', 'Y')
    cone.rotation_mode = 'QUATERNION'
    cone.rotation_quaternion = rot_quat
    
    # Размещаем вершину конуса у спутника
    cone.location = sat_loc
    
    # Прозрачный материал
    if 'starlink' in satellite_data.get('name', '').lower():
        color = (0.2, 0.6, 1.0, opacity)
    elif 'gps' in satellite_data.get('name', '').lower():
        color = (0.3, 1.0, 0.3, opacity)
    elif 'glonass' in satellite_data.get('name', '').lower():
        color = (1.0, 0.3, 0.3, opacity)
    else:
        color = (1.0, 1.0, 1.0, opacity)
    
    mat = create_emission_material(f"ConeMat_{satellite_obj.name}", color, strength=0.3)
    if cone.data.materials:
        cone.data.materials[0] = mat
    else:
        cone.data.materials.append(mat)
    
    return cone

def animate_coverage_cones(satellite_pairs, cone_pairs, total_frames, minutes_per_frame, earth_radius_bu, start_date):
    """Анимирует конусы покрытия вместе со спутниками"""
    print("\nAnimating coverage cones...")
    
    keyframe_step = 5
    
    for frame in range(0, total_frames + 1, keyframe_step):
        bpy.context.scene.frame_set(frame)
        
        # Calculate current date for this frame
        current_date = start_date + timedelta(minutes=frame * minutes_per_frame)
        
        for (sat_obj, sat_data), (cone_obj, _) in zip(satellite_pairs, cone_pairs):
            # Обновляем позицию спутника
            pos = satellite_calculate_position_at_epoch(sat_data, current_date, earth_radius_bu)
            sat_obj.location = pos
            sat_obj.keyframe_insert(data_path="location", frame=frame)
            
            # Обновляем позицию конуса (вершина у спутника)
            cone_obj.location = pos
            cone_obj.keyframe_insert(data_path="location", frame=frame)
            
            # Поворачиваем конус к Земле
            earth_center = Vector((0, 0, 0))
            sat_to_earth = earth_center - pos
            direction = sat_to_earth.normalized()
            rot_quat = direction.to_track_quat('-Z', 'Y')
            cone_obj.rotation_mode = 'QUATERNION'
            cone_obj.rotation_quaternion = rot_quat
            cone_obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)
        
        if frame % 100 == 0:
            print(f"  Animation progress: {frame}/{total_frames}")
    
    print("Animation ready")


def satellite_calculate_orbit_parameters_from_tle(line1, line2):
    """Calculate orbit parameters from TLE"""
    mean_motion_str = line2[52:63].strip()
    if not mean_motion_str:
        mean_motion_str = line2[52:].split()[0]
    
    try:
        mean_motion = float(mean_motion_str)
    except:
        return None, None, None
    
    period_seconds = (24 * 3600) / mean_motion
    period_minutes = period_seconds / 60.0
    
    a_km = (GM_EARTH * period_seconds**2 / (4 * pi**2)) ** (1/3)
    height_km = a_km - EARTH_RADIUS_KM
    
    return a_km, period_minutes, height_km

def satellite_parse_tle(tle_text):
    """Parse TLE text and return satellite data with proper epoch handling"""
    lines = tle_text.strip().split('\n')
    satellites = []
    
    i = 0
    while i < len(lines) - 2:
        if not lines[i].strip():
            i += 1
            continue
            
        if i + 2 < len(lines):
            # Сохраняем оригинальное имя, очищая от лишних пробелов
            raw_name = lines[i].strip()
            # Очищаем имя для использования в Blender (заменяем недопустимые символы)
            clean_name = re.sub(r'[^a-zA-Z0-9\-\_\ ]', '', raw_name).strip()
            
            line1 = lines[i+1].strip()
            line2 = lines[i+2].strip()
            
            if line1.startswith('1 ') and line2.startswith('2 '):
                try:
                    norad_id = line1[2:7].strip()
                    
                    # Эпоха (правильный парсинг)
                    epoch_year = int(line1[18:20])
                    epoch_day = float(line1[20:32])
                    
                    # Правильное определение года
                    if epoch_year >= 57:  # 1957 - начало космической эры
                        full_year = 1900 + epoch_year
                    else:
                        full_year = 2000 + epoch_year
                    
                    # Создаем дату эпохи с правильным учетом дня
                    epoch_date = datetime(full_year, 1, 1, tzinfo=timezone.utc) + timedelta(days=epoch_day - 1)
                    
                    # Орбитальные параметры
                    inclination = float(line2[8:16].strip())
                    raan = float(line2[17:25].strip())
                    eccentricity = float('0.' + line2[26:34].strip())
                    arg_perigee = float(line2[34:42].strip())
                    mean_anomaly = float(line2[43:51].strip())
                    mean_motion = float(line2[52:63].strip())
                    
                    # Для Starlink нормализуем RAAN
                    if 'starlink' in raw_name.lower():
                        raan = raan % 360
                    
                    a_km, period_min, height_km = satellite_calculate_orbit_parameters_from_tle(line1, line2)
                    
                    if a_km is None:
                        continue
                    
                    satellites.append({
                        'name': raw_name,  # Оригинальное имя для отображения
                        'clean_name': clean_name,  # Очищенное имя для Blender
                        'norad_id': norad_id,
                        'inclination': inclination,
                        'raan': raan,
                        'eccentricity': eccentricity,
                        'arg_perigee': arg_perigee,
                        'mean_anomaly': mean_anomaly,
                        'mean_motion': mean_motion,
                        'a_km': a_km,
                        'period_minutes': period_min,
                        'height_km': height_km,
                        'epoch_date': epoch_date
                    })
                    
                except Exception as e:
                    print(f"Error parsing satellite: {e}")
            i += 3
        else:
            i += 1
    
    print(f"Found {len(satellites)} satellites")
    
    if satellites:
        heights = [s['height_km'] for s in satellites]
        print(f"  Orbit heights: min={min(heights):.0f} km, max={max(heights):.0f} km, "
              f"avg={sum(heights)/len(heights):.0f} km")
        
        # Для Starlink показываем распределение по плоскостям
        if any('starlink' in s['name'].lower() for s in satellites):
            raans = [s['raan'] for s in satellites]
            print(f"  RAAN distribution: min={min(raans):.1f}°, max={max(raans):.1f}°, "
                  f"std={np.std(raans):.1f}°")
    
    return satellites

def satellite_create_phase1_starlink(earth_radius_bu, start_date):
    """Create Phase 1 Starlink constellation (1584 satellites)"""
    
    print("\n" + "="*60)
    print("✨ Creating Phase 1 Starlink constellation")
    print("="*60)
    
    # Параметры Phase 1
    NUM_PLANES = 72
    SATS_PER_PLANE = 22
    HEIGHT = 550
    INCLINATION = 53.0
    
    return create_starlink_shell(
        num_planes=NUM_PLANES,
        sats_per_plane=SATS_PER_PLANE,
        height_km=HEIGHT,
        inclination=INCLINATION,
        shell_name="Phase1",
        earth_radius_bu=earth_radius_bu,
        start_date=start_date
    )

def satellite_create_complete_starlink(earth_radius_bu, start_date):
    """Create complete Starlink constellation with all shells"""
    
    print("\n" + "="*60)
    print("✨ Creating COMPLETE Starlink constellation")
    print("="*60)
    
    # Конфигурация всех орбитальных оболочек Starlink
    shells = [
        {"name": "Shell 1", "planes": 72, "sats": 22, "height": 550, "incl": 53.0},
        {"name": "Shell 2", "planes": 72, "sats": 22, "height": 540, "incl": 53.2},
        {"name": "Shell 3", "planes": 36, "sats": 20, "height": 570, "incl": 70.0},
        {"name": "Shell 4", "planes": 72, "sats": 22, "height": 560, "incl": 97.6},
        {"name": "Shell 5", "planes": 72, "sats": 22, "height": 560, "incl": 97.6},
        {"name": "Shell 6", "planes": 12, "sats": 12, "height": 335, "incl": 42.0},
        {"name": "Shell 7", "planes": 48, "sats": 12, "height": 345, "incl": 53.0},
    ]
    
    all_satellites = []
    total = 0
    
    for shell_idx, shell in enumerate(shells):
        shell_sats = create_starlink_shell(
            num_planes=shell['planes'],
            sats_per_plane=shell['sats'],
            height_km=shell['height'],
            inclination=shell['incl'],
            shell_name=f"Shell{shell_idx+1}",
            earth_radius_bu=earth_radius_bu,
            start_date=start_date,
            shell_index=shell_idx
        )
        all_satellites.extend(shell_sats)
        total += len(shell_sats)
    
    print(f"\n📊 COMPLETE STATISTICS:")
    print(f"  Total shells: {len(shells)}")
    print(f"  Total satellites: {total}")
    
    return all_satellites

def create_starlink_shell(num_planes, sats_per_plane, height_km, inclination, 
                          shell_name, earth_radius_bu, start_date, shell_index=0,
                          randomize_phase=True):
    """Create one Starlink orbital shell"""
    
    ECCENTRICITY = 0.0001
    ARG_PERIGEE = 0.0
    
    a_km = EARTH_RADIUS_KM + height_km
    period_seconds = 2 * pi * sqrt(a_km**3 / GM_EARTH)
    period_minutes = period_seconds / 60.0
    
    satellites = []
    
    print(f"\n  {shell_name}:")
    print(f"    Planes: {num_planes}")
    print(f"    Satellites per plane: {sats_per_plane}")
    
    # Сдвиг RAAN для разных оболочек
    raan_offset = shell_index * 0.1
    
    # Для рандомизации фаз
    import random
    random.seed(42 + shell_index)  # Для воспроизводимости
    
    for plane_idx in range(num_planes):
        raan = (plane_idx * 360.0 / num_planes + raan_offset) % 360
        
        for sat_idx in range(sats_per_plane):
            if randomize_phase:
                # Случайная фаза для каждого спутника
                mean_anomaly = random.uniform(0, 360)
            else:
                # Равномерное распределение
                mean_anomaly = (sat_idx * 360.0 / sats_per_plane) % 360
            
            # Случайная эпоха для каждого спутника (в пределах последних 10 дней)
            from datetime import timedelta
            epoch_offset = timedelta(days=random.uniform(-10, 10))
            sat_epoch = start_date + epoch_offset
            
            sat = {
                'name': f"Starlink-{shell_name}-P{plane_idx}-S{sat_idx}",
                'norad_id': f"{shell_name}_{plane_idx:02d}_{sat_idx:02d}",
                'inclination': inclination,
                'raan': raan,
                'eccentricity': ECCENTRICITY,
                'arg_perigee': ARG_PERIGEE,
                'mean_anomaly': mean_anomaly,
                'a_km': a_km,
                'period_minutes': period_minutes,
                'height_km': height_km,
                'epoch_date': sat_epoch,  # У каждого своя эпоха
                'shell_index': shell_index
            }
            
            satellites.append(sat)
    
    print(f"    → {len(satellites)} satellites created")
    return satellites

def satellite_select_satellites(all_satellites, max_count):
    """Select satellites maintaining distribution across all shells and planes"""
    
    # Если запрошено больше или столько же, сколько есть - возвращаем все
    if len(all_satellites) <= max_count:
        print(f"  Using all {len(all_satellites)} satellites")
        return all_satellites
    
    # Определяем, есть ли среди спутников Starlink с разными оболочками
    has_shells = any('shell_index' in s for s in all_satellites)
    
    if has_shells:
        # Группируем по оболочкам
        shells = {}
        for sat in all_satellites:
            shell_idx = sat.get('shell_index', 0)
            if shell_idx not in shells:
                shells[shell_idx] = []
            shells[shell_idx].append(sat)
        
        print(f"  Found {len(shells)} shells")
        
        # Равномерно распределяем выборку по оболочкам
        selected = []
        sats_per_shell = max(1, max_count // len(shells))
        
        for shell_idx, shell_sats in shells.items():
            if len(shell_sats) <= sats_per_shell:
                selected.extend(shell_sats)
            else:
                # Выбираем равномерно из этой оболочки
                # Сортируем по RAAN для равномерного распределения по плоскостям
                shell_sats.sort(key=lambda x: x['raan'])
                
                step = len(shell_sats) / sats_per_shell
                for i in range(sats_per_shell):
                    idx = min(int(i * step), len(shell_sats) - 1)
                    selected.append(shell_sats[idx])
        
        # Если не хватает, добираем из оставшихся
        if len(selected) < max_count:
            remaining = [s for s in all_satellites if s not in selected]
            additional = random.sample(remaining, max_count - len(selected))
            selected.extend(additional)
        
        print(f"  Selected {len(selected)} satellites across {len(shells)} shells")
        return selected
    
    else:
        # Для обычных группировок - равномерно по RAAN
        # Сортируем по RAAN
        sorted_sats = sorted(all_satellites, key=lambda x: x['raan'])
        
        # Выбираем равномерно
        step = len(sorted_sats) / max_count
        selected = []
        for i in range(max_count):
            idx = min(int(i * step), len(sorted_sats) - 1)
            selected.append(sorted_sats[idx])
        
        print(f"  Selected {len(selected)} satellites evenly by RAAN")
        return selected

def satellite_calculate_position_at_epoch(satellite, target_date, earth_radius_bu):
    """
    Calculate satellite position for a specific date
    target_date: datetime object for the desired time
    """
    # Время от эпохи спутника до целевой даты (в минутах)
    time_from_epoch = (target_date - satellite['epoch_date']).total_seconds() / 60.0
    
    # Количество оборотов от эпохи
    orbits_completed = time_from_epoch / satellite['period_minutes']
    
    # Текущая средняя аномалия
    current_ma = (satellite['mean_anomaly'] + 360 * orbits_completed) % 360
    
    a_bu = earth_radius_bu * (satellite['a_km'] / EARTH_RADIUS_KM)
    e = satellite['eccentricity']
    
    M = radians(current_ma)
    
    # Решение уравнения Кеплера для E (эксцентрическая аномалия)
    E = M
    for _ in range(10):
        E = E - (E - e * sin(E) - M) / (1 - e * cos(E))
    
    # Истинная аномалия
    nu = 2 * atan2(sqrt(1 + e) * sin(E/2), sqrt(1 - e) * cos(E/2))
    
    # Радиус с учетом эксцентриситета
    r = a_bu * (1 - e*e) / (1 + e * cos(nu))
    
    # ===== ИСПРАВЛЕНО: Позиция в орбитальной плоскости =====
    # В орбитальной плоскости: x вдоль линии узлов, y перпендикулярно
    x_orb = r * cos(nu)
    y_orb = r * sin(nu)
    z_orb = 0
    
    # Углы
    raan = radians(satellite['raan'])  # Долгота восходящего узла
    inc = radians(satellite['inclination'])  # Наклонение
    arg_per = radians(satellite['arg_perigee'])  # Аргумент перигея
    
    # ===== ИСПРАВЛЕНО: Правильный порядок поворотов =====
    # 1. Поворот в плоскости орбиты на аргумент перигея
    cos_ap = cos(arg_per)
    sin_ap = sin(arg_per)
    x1 = x_orb * cos_ap - y_orb * sin_ap
    y1 = x_orb * sin_ap + y_orb * cos_ap
    z1 = 0
    
    # 2. Поворот на наклонение вокруг оси X
    cos_i = cos(inc)
    sin_i = sin(inc)
    x2 = x1
    y2 = y1 * cos_i - z1 * sin_i
    z2 = y1 * sin_i + z1 * cos_i
    
    # 3. Поворот на RAAN вокруг оси Z
    cos_r = cos(raan)
    sin_r = sin(raan)
    x = x2 * cos_r - y2 * sin_r
    y = x2 * sin_r + y2 * cos_r
    z = z2
    
    return Vector((x, y, z))

def ensure_nested_collections(parent_name, child_names):
    """
    Создает или очищает иерархию коллекций:
    parent_name
    |-- child_name1
    |-- child_name2
    """
    # Создаем или очищаем родительскую коллекцию
    if parent_name in bpy.data.collections:
        parent_collection = bpy.data.collections[parent_name]
        # Удаляем все дочерние коллекции (они будут пересозданы)
        for child in list(parent_collection.children):
            bpy.data.collections.remove(child)
    else:
        parent_collection = bpy.data.collections.new(parent_name)
        bpy.context.scene.collection.children.link(parent_collection)
    
    # Создаем дочерние коллекции
    child_collections = {}
    for child_name in child_names:
        full_child_name = f"{parent_name}_{child_name}"
        child_collection = bpy.data.collections.new(full_child_name)
        parent_collection.children.link(child_collection)
        child_collections[child_name] = child_collection
    
    return parent_collection, child_collections

def satellite_create_ellipse_curve(satellite, earth_radius_bu, thickness, resolution=128):
    """Create ellipse curve for satellite orbit"""
    a_bu = earth_radius_bu * (satellite['a_km'] / EARTH_RADIUS_KM)
    e = satellite['eccentricity']
    
    inc_rad = radians(satellite['inclination'])
    raan_rad = radians(satellite['raan'])
    arg_per_rad = radians(satellite['arg_perigee'])
    
    curve_data = bpy.data.curves.new(name=f'OrbitCurve_{satellite["norad_id"]}', type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.bevel_depth = thickness
    curve_data.bevel_resolution = 4
    
    spline = curve_data.splines.new('BEZIER')
    spline.bezier_points.add(resolution - 1)
    
    points = []
    for i in range(resolution):
        # Истинная аномалия
        nu = 2 * pi * i / resolution
        
        # Радиус с учетом эксцентриситета
        r = a_bu * (1 - e*e) / (1 + e * cos(nu))
        
        # Позиция в орбитальной плоскости
        x_orb = r * cos(nu)
        y_orb = r * sin(nu)
        z_orb = 0
        
        # Те же повороты, что и для позиции
        cos_ap = cos(arg_per_rad)
        sin_ap = sin(arg_per_rad)
        x1 = x_orb * cos_ap - y_orb * sin_ap
        y1 = x_orb * sin_ap + y_orb * cos_ap
        z1 = 0
        
        cos_i = cos(inc_rad)
        sin_i = sin(inc_rad)
        x2 = x1
        y2 = y1 * cos_i - z1 * sin_i
        z2 = y1 * sin_i + z1 * cos_i
        
        cos_r = cos(raan_rad)
        sin_r = sin(raan_rad)
        x = x2 * cos_r - y2 * sin_r
        y = x2 * sin_r + y2 * cos_r
        z = z2
        
        points.append(Vector((x, y, z)))
    
    for i, point in enumerate(points):
        bezier = spline.bezier_points[i]
        bezier.co = point
        bezier.handle_left_type = 'AUTO'
        bezier.handle_right_type = 'AUTO'
    
    spline.use_cyclic_u = True
    
    return curve_data

def satellite_create_objects(satellites_data, group_name, earth_radius_bu, size, subdivisions, start_date, collection):
    """Create satellite instances at the start date"""
    print(f"\nCreating {len(satellites_data)} satellite instances...")
    
    sat_collection = collection
    
    # Determine color based on average height
    avg_height = sum(s['height_km'] for s in satellites_data) / len(satellites_data)
    
    if avg_height < 1000:
        sat_color = (0.5, 0.8, 1.0, 1.0)
    elif avg_height < 5000:
        sat_color = (0.3, 1.0, 0.3, 1.0)
    elif avg_height < 15000:
        sat_color = (1.0, 0.8, 0.3, 1.0)
    else:
        sat_color = (1.0, 0.3, 0.3, 1.0)
    
    print(f"  Satellite color: {sat_color}")
    
    # Create material
    satellite_material_name = f"{group_name}.satellites"
    satellite_material = create_emission_material(satellite_material_name, sat_color, strength=3.0)
    
    # CREATE SINGLE MESH DATA BLOCK
    bpy.ops.mesh.primitive_ico_sphere_add(
        subdivisions=subdivisions,
        radius=size,
        location=(0, 0, 0)
    )
    temp_obj = bpy.context.active_object
    mesh_data = temp_obj.data
    mesh_data.name = f"{group_name}_Satellite_Mesh"
    bpy.data.objects.remove(temp_obj, do_unlink=True)
    
    # CREATE INSTANCES
    satellite_pairs = []
    
    for i, sat_data in enumerate(satellites_data):
        # Calculate position at start date
        pos = satellite_calculate_position_at_epoch(sat_data, start_date, earth_radius_bu)
        
        # ИСПРАВЛЕНО: Используем очищенное имя для объекта
        if 'clean_name' in sat_data and sat_data['clean_name']:
            obj_name = f"{sat_data['clean_name']}_Sat"
        else:
            obj_name = f"{group_name}_{sat_data['norad_id']}"
        
        # Create new object using the shared mesh data
        obj = bpy.data.objects.new(
            name=obj_name,
            object_data=mesh_data
        )
        
        obj.location = pos
        obj.visible_shadow = False
        obj.visible_camera = True
        
        sat_collection.objects.link(obj)
        
        if obj.data.materials:
            obj.data.materials[0] = satellite_material
        else:
            obj.data.materials.append(satellite_material)
        
        satellite_pairs.append((obj, sat_data))
        
        if (i + 1) % 100 == 0 or (i + 1) == len(satellites_data):
            print(f"  Progress: {i + 1}/{len(satellites_data)} satellites")
    
    return satellite_pairs

def satellite_animate(satellite_pairs, total_frames, minutes_per_frame, earth_radius_bu, start_date):
    """Animate satellites from start date"""
    print("\nSetting up animation...")
    
    keyframe_step = 5
    
    for frame in range(0, total_frames + 1, keyframe_step):
        bpy.context.scene.frame_set(frame)
        
        # Calculate current date for this frame
        current_date = start_date + timedelta(minutes=frame * minutes_per_frame)
        
        for obj, sat_data in satellite_pairs:
            pos = satellite_calculate_position_at_epoch(sat_data, current_date, earth_radius_bu)
            obj.location = pos
            obj.keyframe_insert(data_path="location", frame=frame)
        
        if frame % 100 == 0:
            print(f"  Animation progress: {frame}/{total_frames}")
    
    print("Animation ready")
    
def satellite_create_orbits(satellites_data, group_name, earth_radius_bu, thickness, opacity, start_date, collection):
    """Create orbits for all satellites with proper organization"""
    print("\nCreating orbital trajectories...")
    
    orbit_collection = collection
    
    # Определяем тип группировки
    is_starlink = any('starlink' in s['name'].lower() for s in satellites_data)
    
    if is_starlink:
        print("  Detected Starlink constellation - grouping by orbital planes")
        
        # Группируем по комбинации RAAN и высоты
        planes = {}
        for sat in satellites_data:
            raan_key = round(sat['raan'] / 5) * 5
            height_key = round(sat['height_km'] / 10) * 10
            plane_key = f"{raan_key:.0f}_{height_key:.0f}km"
            
            if plane_key not in planes:
                planes[plane_key] = {
                    'raan': raan_key,
                    'height': height_key,
                    'satellites': []
                }
            planes[plane_key]['satellites'].append(sat)
        
        print(f"  Found {len(planes)} distinct orbital planes")
        
        orbit_index = 0
        for plane_key, plane_data in planes.items():
            if plane_data['satellites']:
                sat = plane_data['satellites'][0]
                
                hue = (plane_data['raan'] / 360.0) * 0.8 + 0.2
                saturation = 0.5 + (plane_data['height'] - 300) / 500
                color = (hue, saturation, 1.0, opacity)
                
                # Не включаем последнюю точку (она совпадает с первой)
                positions = []
                num_points = 64  # Количество точек на орбиту
                
                for j in range(num_points):
                    t = j / num_points
                    point_date = start_date + timedelta(minutes=t * sat['period_minutes'])
                    pos = satellite_calculate_position_at_epoch(sat, point_date, earth_radius_bu)
                    positions.append(pos)
                
                # Создаем кривую
                curve_data = bpy.data.curves.new(name=f'Orbit_{plane_key}_Curve', type='CURVE')
                curve_data.dimensions = '3D'
                curve_data.bevel_depth = thickness
                curve_data.bevel_resolution = 4
                
                spline = curve_data.splines.new('BEZIER')
                spline.bezier_points.add(len(positions) - 1)
                
                for j, pos in enumerate(positions):
                    bezier = spline.bezier_points[j]
                    bezier.co = (pos[0], pos[1], pos[2])
                    bezier.handle_left_type = 'AUTO'
                    bezier.handle_right_type = 'AUTO'
                
                # Замыкаем кривую через cyclic, без дублирования точки
                spline.use_cyclic_u = True
                
                curve_obj = bpy.data.objects.new(f"Orbit_{plane_key}", curve_data)
                
                mat = create_emission_material(f"OrbitMat_{plane_key}", color, strength=0.5)
                if curve_obj.data.materials:
                    curve_obj.data.materials[0] = mat
                else:
                    curve_obj.data.materials.append(mat)
                
                orbit_collection.objects.link(curve_obj)
                orbit_index += 1
                
                if orbit_index % 10 == 0:
                    print(f"  Created {orbit_index}/{len(planes)} orbital planes")
        
        print(f"  Created {len(planes)} orbital planes")
    
    else:
        # Для остальных группировок - индивидуальные орбиты
        print(f"  Creating individual orbits for {len(satellites_data)} satellites")
        
        avg_height = sum(s['height_km'] for s in satellites_data) / len(satellites_data)
        
        if avg_height < 1000:
            base_color = (0.3, 0.8, 1.0, opacity)
        elif avg_height < 5000:
            base_color = (0.3, 1.0, 0.3, opacity)
        elif avg_height < 15000:
            base_color = (1.0, 0.8, 0.3, opacity)
        else:
            base_color = (1.0, 0.3, 0.3, opacity)
        
        orbit_material = create_emission_material(f"{group_name}.orbits", base_color, strength=0.5)
        
        for i, sat in enumerate(satellites_data):
            # Не включаем последнюю точку
            positions = []
            num_points = 64
            
            for j in range(num_points):
                t = j / num_points
                point_date = start_date + timedelta(minutes=t * sat['period_minutes'])
                pos = satellite_calculate_position_at_epoch(sat, point_date, earth_radius_bu)
                positions.append(pos)
            
            curve_data = bpy.data.curves.new(name=f'Orbit_{sat["norad_id"]}_Curve', type='CURVE')
            curve_data.dimensions = '3D'
            curve_data.bevel_depth = thickness
            curve_data.bevel_resolution = 4
            
            spline = curve_data.splines.new('BEZIER')
            spline.bezier_points.add(len(positions) - 1)
            
            for j, pos in enumerate(positions):
                bezier = spline.bezier_points[j]
                bezier.co = (pos[0], pos[1], pos[2])
                bezier.handle_left_type = 'AUTO'
                bezier.handle_right_type = 'AUTO'
            
            # Замыкаем через cyclic
            spline.use_cyclic_u = True
            
            # ИСПРАВЛЕНО: Используем очищенное имя для орбиты
            if 'clean_name' in sat and sat['clean_name']:
                orbit_name = f"{sat['clean_name']}_Orbit"
            else:
                orbit_name = f"Orbit_{sat['norad_id']}"
            
            curve_obj = bpy.data.objects.new(orbit_name, curve_data)
            
            if curve_obj.data.materials:
                curve_obj.data.materials[0] = orbit_material
            else:
                curve_obj.data.materials.append(orbit_material)
            
            orbit_collection.objects.link(curve_obj)
            
            if (i + 1) % 10 == 0 or (i + 1) == len(satellites_data):
                print(f"  Progress: {i + 1}/{len(satellites_data)} orbits")

class SATELLITE_OT_generate(Operator):
    """Generate satellite constellation"""
    bl_idname = "satellite.generate"
    bl_label = "Create Satellites"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.satellite_props
        current_time = datetime.now(timezone.utc)
        start_date = current_time
        
        # Determine URL and group name
        if props.group_type == 'custom':
            tle_url = props.custom_url
            group_name = props.custom_name if props.custom_name else "Custom"
        else:
            tle_url = SATELLITE_TLE_URLS.get(props.group_type, "")
            group_name = props.group_type.capitalize()

        print("\n" + "="*60)
        print(f"Satellite Generator: {group_name}")
        print("="*60)

        # Создаем иерархию коллекций
        parent_collection, child_collections = ensure_nested_collections(
            group_name, 
            ["Satellites", "ExactOrbits", "Coverage"] if props.show_coverage else ["Satellites", "ExactOrbits"]
        )
        sat_collection = child_collections["Satellites"]
        orbit_collection = child_collections["ExactOrbits"]
        if props.show_coverage:
            coverage_collection = child_collections["Coverage"]
        
        # Get satellite data based on mode
        all_satellites = []
        
        if props.group_type == 'starlink':
            if props.starlink_mode == 'phase1':
                all_satellites = satellite_create_phase1_starlink(props.earth_radius, start_date)
            elif props.starlink_mode == 'complete':
                all_satellites = satellite_create_complete_starlink(props.earth_radius, start_date)
            else:  # real mode
                # Fetch real TLE data
                print(f"\nDownloading TLE data...")
                try:
                    req = urllib.request.Request(tle_url, headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req) as response:
                        tle_data = response.read().decode('utf-8')
                    print(f"Downloaded {len(tle_data)} bytes")
                    
                    # Parse satellites
                    all_satellites = satellite_parse_tle(tle_data)
                    
                except Exception as e:
                    self.report({'ERROR'}, f"Failed to download TLE: {str(e)}")
                    return {'CANCELLED'}
        
        else:  # Non-Starlink constellations (GPS, GLONASS, NOAA, etc.)
            # Fetch real TLE data
            print(f"\nDownloading TLE data...")
            try:
                req = urllib.request.Request(tle_url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req) as response:
                    tle_data = response.read().decode('utf-8')
                print(f"Downloaded {len(tle_data)} bytes")
                
                # Parse satellites
                all_satellites = satellite_parse_tle(tle_data)
                
            except Exception as e:
                self.report({'ERROR'}, f"Failed to download TLE: {str(e)}")
                return {'CANCELLED'}
        
        if not all_satellites:
            self.report({'ERROR'}, "No satellites found")
            return {'CANCELLED'}
        
        # Select satellites
        print(f"\nSelecting {min(len(all_satellites), props.max_satellites)} of {len(all_satellites)} satellites")
        selected_satellites = satellite_select_satellites(all_satellites, props.max_satellites)
        
        # Create Earth
        print(f"\nPreparing Earth...")
        if props.earth_obj_name not in bpy.data.objects:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=props.earth_radius, location=(0, 0, 0))
            earth_obj = bpy.context.active_object
            earth_obj.name = props.earth_obj_name
            
            earth_mat = create_emission_material('EarthMaterial', (0.2, 0.4, 0.8, 1.0), strength=0.5)
            if earth_obj.data.materials:
                earth_obj.data.materials[0] = earth_mat
            else:
                earth_obj.data.materials.append(earth_mat)
        
        # Create orbits
        if props.show_orbits:
            satellite_create_orbits(
                selected_satellites, 
                group_name, 
                props.earth_radius, 
                props.orbit_thickness,
                SATELLITE_DEFAULT_PLANE_OPACITY,
                start_date,
                orbit_collection  # <-- Добавлен этот аргумент
            )
        
        # Create satellites
        satellite_pairs = satellite_create_objects(
            selected_satellites,
            group_name,
            props.earth_radius,
            props.satellite_size,
            props.ico_subdivisions,
            start_date,
            sat_collection  # Передаем коллекцию
        )
        
        # Create coverage cones
        if props.show_coverage:
            print("\nCreating coverage cones...")
            coverage_collection = ensure_collection(f"{group_name}_Coverage")
            cone_pairs = []
            
            for i, (obj, sat_data) in enumerate(satellite_pairs):
                if i % 10 == 0:
                    print(f"  Progress: {i}/{len(satellite_pairs)} cones")
                
                cone = create_coverage_cone(
                    obj, 
                    sat_data, 
                    props.earth_radius,
                    props.coverage_mode,
                    props.coverage_opacity
                )
                
                # Перемещаем в коллекцию
                coverage_collection.objects.link(cone)
                if cone.name in bpy.context.scene.collection.objects:
                    bpy.context.scene.collection.objects.unlink(cone)
                
                cone_pairs.append((cone, sat_data))
        
        # Animate satellites and cones
        if props.show_coverage:
            animate_coverage_cones(
                satellite_pairs,
                cone_pairs,
                props.total_frames,
                props.minutes_per_frame,
                props.earth_radius,
                start_date
            )
        else:
            satellite_animate(
                satellite_pairs,
                props.total_frames,
                props.minutes_per_frame,
                props.earth_radius,
                start_date
            )
        
        # Scene settings
        bpy.context.scene.frame_start = 0
        bpy.context.scene.frame_end = props.total_frames
        bpy.context.scene.frame_current = 0
        
        print("\n" + "="*60)
        print(f"✅ COMPLETE! {group_name}")
        print("="*60)
        print(f"  Satellites: {len(satellite_pairs)}")
        if selected_satellites:
            heights = [s['height_km'] for s in selected_satellites]
            print(f"  Height range: {min(heights):.0f} - {max(heights):.0f} km")
        print(f"  Collections: {group_name}_Satellites, {group_name}_ExactOrbits")
        print("="*60)
        
        self.report({'INFO'}, f"Created {len(satellite_pairs)} satellites")
        return {'FINISHED'}

# ==================== PANELS ====================
class SOLARSYSTEM_PT_main_panel(Panel):
    """Main panel for solar system generator"""
    bl_label = "Solar System"
    bl_idname = "SOLARSYSTEM_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cosmos"
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.solar_system_props
        
        box = layout.box()
        box.label(text="Animation Settings", icon='TIME')
        box.prop(props, "start_date")
        box.prop(props, "end_date")
        box.prop(props, "days_per_frame")
        
        box = layout.box()
        box.label(text="Coordinate System", icon='ORIENTATION_GLOBAL')
        box.prop(props, "align_to_ecliptic")
        box.prop(props, "z_scale")
        
        box = layout.box()
        box.label(text="Planets", icon='WORLD')
        box.prop(props, "planet_collection")
        box.prop(props, "use_existing_sun")
        
        box = layout.box()
        box.label(text="Comet (Optional)", icon='MOD_PARTICLES')
        box.prop(props, "comet_url")
        
        layout.separator()
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("solarsystem.generate", icon='PLAY')
        row.operator("solarsystem.clear_orbits", icon='X', text="")

class SATELLITE_PT_main_panel(Panel):
    """Main panel for satellite generator"""
    bl_label = "Satellites"
    bl_idname = "SATELLITE_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cosmos"
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.satellite_props
        
        # ===== CONSTELLATION SELECTION =====
        box = layout.box()
        box.label(text="Constellation", icon='MOD_PARTICLES')
        box.prop(props, "group_type")
        
        # Custom URL fields
        if props.group_type == 'custom':
            box.prop(props, "custom_url")
            box.prop(props, "custom_name")
        
        # ===== STARLINK OPTIONS (only for Starlink) =====
        if props.group_type == 'starlink':
            box = layout.box()
            box.label(text="Starlink Model", icon='WORLD')
            box.prop(props, "starlink_mode", expand=True)
            
            # Информация о выбранной модели
            if props.starlink_mode == 'phase1':
                box.label(text="  • 72 planes × 22 satellites", icon='INFO')
                box.label(text="  • 550 km, 53° inclination", icon='INFO')
            elif props.starlink_mode == 'complete':
                box.label(text="  • 7 orbital shells", icon='INFO')
                box.label(text="  • ~8000 satellites", icon='INFO')
            else:  # real
                box.label(text="  • Real-time TLE data", icon='INFO')
                box.label(text="  • Current positions", icon='INFO')
        
        # ===== ANIMATION SETTINGS =====
        box = layout.box()
        box.label(text="Animation", icon='TIME')
        box.prop(props, "total_frames")
        box.prop(props, "minutes_per_frame")
        
        # ===== VISUALIZATION SETTINGS =====
        box = layout.box()
        box.label(text="Visualization", icon='SHADING_RENDERED')
        box.prop(props, "satellite_size")
        box.prop(props, "ico_subdivisions")
        box.prop(props, "show_orbits")

        if props.show_orbits:
            box.prop(props, "orbit_thickness")

        # Coverage options
        box.prop(props, "show_coverage")
        if props.show_coverage:
            box.prop(props, "coverage_mode", expand=True)
            box.prop(props, "coverage_opacity", slider=True)
        
        # ===== EARTH SETTINGS =====
        box = layout.box()
        box.label(text="Earth", icon='WORLD_DATA')
        box.prop(props, "earth_radius")
        box.prop(props, "earth_obj_name")
        box.prop(props, "max_satellites")
        
        # ===== GENERATE BUTTON =====
        layout.separator()
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("satellite.generate", icon='PLAY')

# ==================== REGISTRATION ====================
classes = [
    SolarSystemProperties,
    SatelliteProperties,
    SOLARSYSTEM_OT_generate,
    SOLARSYSTEM_OT_clear_orbits,
    SATELLITE_OT_generate,
    SOLARSYSTEM_PT_main_panel,
    SATELLITE_PT_main_panel,
]

def register():
    """Идемпотентная регистрация (защита как в ui/ Night Sky)."""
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
    if not hasattr(bpy.types.Scene, "solar_system_props"):
        bpy.types.Scene.solar_system_props = PointerProperty(type=SolarSystemProperties)
    if not hasattr(bpy.types.Scene, "satellite_props"):
        bpy.types.Scene.satellite_props = PointerProperty(type=SatelliteProperties)

def unregister():
    for prop_name in ("solar_system_props", "satellite_props"):
        if hasattr(bpy.types.Scene, prop_name):
            delattr(bpy.types.Scene, prop_name)
    for cls in reversed(classes):
        if getattr(bpy.types, cls.__name__, None) is cls:
            bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
