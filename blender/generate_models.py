"""
Castle Warrior — Professional 3D Model Generator (Blender 5.3)
Builds all hero, weapon, enemy, boss, mountain, and nature assets as clean,
beveled, PBR-ready GLB models with consistent Three.js coordinate mapping.

Coordinate convention:
  Game / Three.js space: +X right, +Y up, +Z forward
  Helper to_b(x, y, z) maps directly to Blender (x, -z, y), so glTF export
  with export_yup=True lands at exact Three.js coordinates with zero rotation.
"""

import bpy
import bmesh
import math
import os
import random
from mathutils import Vector, Matrix, Euler, noise

OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "models"))
os.makedirs(OUT_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def to_b(x, y, z):
    """Map Three.js (x, y_up, z_fwd) -> Blender (x, -z, y)."""
    return Vector((x, -z, y))


def rot_to_b(rx=0.0, ry=0.0, rz=0.0):
    """Convert Three.js Euler XYZ (radians) to Blender rotation matrix."""
    # Coordinate change matrix P: v_b = P * v_t, where P maps (x,y,z)->(x,-z,y)
    P = Matrix((
        (1, 0, 0, 0),
        (0, 0, -1, 0),
        (0, 1, 0, 0),
        (0, 0, 0, 1),
    ))
    P_inv = P.transposed()
    R_t = Euler((rx, ry, rz), 'XYZ').to_matrix().to_4x4()
    return P @ R_t @ P_inv


def make_material(name, color, roughness=0.72, metallic=0.0, emissive=None, emissive_strength=0.0, double_sided=False):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    if not getattr(mat, "use_nodes", True):
        mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    if bsdf:
        # sRGB hex/tuple to linear
        def s2l(c):
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = color
        bsdf.inputs["Base Color"].default_value = (s2l(r), s2l(g), s2l(b), 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emissive is not None and emissive_strength > 0:
            er, eg, eb = emissive
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (s2l(er), s2l(eg), s2l(eb), 1.0)
                bsdf.inputs["Emission Strength"].default_value = emissive_strength
    return mat


def hex_rgb(h):
    return (((h >> 16) & 255) / 255.0, ((h >> 8) & 255) / 255.0, (h & 255) / 255.0)


def build_palette():
    return {
        # Castle hero palette
        "cream": make_material("mat_cream", hex_rgb(0xF8ECDA), roughness=0.84, metallic=0.0),
        "cream2": make_material("mat_cream2", hex_rgb(0xEBDCBF), roughness=0.86, metallic=0.0),
        "stone_plinth": make_material("mat_stone_plinth", hex_rgb(0x8C8A84), roughness=0.88, metallic=0.04),
        "timber": make_material("mat_timber", hex_rgb(0x5C3B22), roughness=0.78, metallic=0.0),
        "timber_dark": make_material("mat_timber_dark", hex_rgb(0x3D2717), roughness=0.76, metallic=0.0),
        "plank_a": make_material("mat_plank_a", hex_rgb(0xA8763E), roughness=0.75, metallic=0.0),
        "plank_b": make_material("mat_plank_b", hex_rgb(0x8E6031), roughness=0.78, metallic=0.0),
        "terra": make_material("mat_terra", hex_rgb(0xC65A36), roughness=0.74, metallic=0.02),
        "terra_dark": make_material("mat_terra_dark", hex_rgb(0x9E4224), roughness=0.78, metallic=0.02),
        "terra_light": make_material("mat_terra_light", hex_rgb(0xDC734B), roughness=0.72, metallic=0.02),
        "teal": make_material("mat_teal", hex_rgb(0x1E6B68), roughness=0.52, metallic=0.18),
        "dark_teal": make_material("mat_dark_teal", hex_rgb(0x164A52), roughness=0.48, metallic=0.25),
        "spire": make_material("mat_spire", hex_rgb(0x1C5B70), roughness=0.55, metallic=0.15),
        "spire_dark": make_material("mat_spire_dark", hex_rgb(0x134152), roughness=0.58, metallic=0.18),
        "gold": make_material("mat_gold", hex_rgb(0xE2AF46), roughness=0.28, metallic=0.88),
        "brass": make_material("mat_brass", hex_rgb(0xC28A32), roughness=0.34, metallic=0.84),
        "copper": make_material("mat_copper", hex_rgb(0xB86238), roughness=0.36, metallic=0.82),
        "rust": make_material("mat_rust", hex_rgb(0xB8512A), roughness=0.58, metallic=0.45),
        "rust_dark": make_material("mat_rust_dark", hex_rgb(0x8C3A1D), roughness=0.62, metallic=0.45),
        "steel": make_material("mat_steel", hex_rgb(0x475764), roughness=0.38, metallic=0.78),
        "steel_dark": make_material("mat_steel_dark", hex_rgb(0x28333D), roughness=0.42, metallic=0.76),
        "iron": make_material("mat_iron", hex_rgb(0x343B42), roughness=0.45, metallic=0.75),
        "iron_bright": make_material("mat_iron_bright", hex_rgb(0x9BA6B0), roughness=0.30, metallic=0.85),
        "window": make_material("mat_window", hex_rgb(0xFFE092), roughness=0.18, metallic=0.0, emissive=hex_rgb(0xFFB84D), emissive_strength=1.4),
        "lantern": make_material("mat_lantern", hex_rgb(0xFFF0B8), roughness=0.15, metallic=0.0, emissive=hex_rgb(0xFFCA60), emissive_strength=2.0),
        "clock_face": make_material("mat_clock_face", hex_rgb(0xFFF8E6), roughness=0.5, metallic=0.0),
        "crimson": make_material("mat_crimson", hex_rgb(0xC93830), roughness=0.68, metallic=0.05),
        "canvas": make_material("mat_canvas", hex_rgb(0xF5EBD6), roughness=0.88, metallic=0.0, double_sided=True),
        "leaf": make_material("mat_leaf", hex_rgb(0x3F9E4D), roughness=0.82, metallic=0.0),
        "leaf_dark": make_material("mat_leaf_dark", hex_rgb(0x2B7A43), roughness=0.84, metallic=0.0),
        "flower_pink": make_material("mat_flower_pink", hex_rgb(0xE86A8A), roughness=0.7, metallic=0.0),
        "flower_gold": make_material("mat_flower_gold", hex_rgb(0xF7D154), roughness=0.7, metallic=0.0),
        "sandbag": make_material("mat_sandbag", hex_rgb(0xC8B082), roughness=0.92, metallic=0.0),
        "rocket_hull": make_material("mat_rocket_hull", hex_rgb(0x6D394A), roughness=0.42, metallic=0.55),
        "rocket_double": make_material("mat_rocket_double", hex_rgb(0x7B425A), roughness=0.40, metallic=0.58),
        "seeker": make_material("mat_seeker", hex_rgb(0x30B8A8), roughness=0.22, metallic=0.35, emissive=hex_rgb(0x229988), emissive_strength=1.2),
        # Enemy dynamic seasonal theme slots (re-tinted at runtime per season!)
        "theme_stone": make_material("theme_stone", hex_rgb(0x9E9A92), roughness=0.88, metallic=0.02),
        "theme_stone_dark": make_material("theme_stone_dark", hex_rgb(0x6F7378), roughness=0.86, metallic=0.05),
        "theme_main": make_material("theme_main", hex_rgb(0x7A5038), roughness=0.78, metallic=0.02),
        "theme_roof": make_material("theme_roof", hex_rgb(0xB8495F), roughness=0.74, metallic=0.04),
        "theme_accent": make_material("theme_accent", hex_rgb(0xE0607E), roughness=0.62, metallic=0.08),
        "theme_banner": make_material("theme_banner", hex_rgb(0xD94038), roughness=0.76, metallic=0.0, double_sided=True),
        # Special enemy materials
        "bomb_iron": make_material("mat_bomb_iron", hex_rgb(0x2A2D34), roughness=0.38, metallic=0.72, emissive=hex_rgb(0xCC2A1E), emissive_strength=0.25),
        "crystal": make_material("mat_crystal", hex_rgb(0x5AE2F2), roughness=0.14, metallic=0.12, emissive=hex_rgb(0x1EAAD4), emissive_strength=1.8),
        "crystal_ring": make_material("mat_crystal_ring", hex_rgb(0xA4F4FC), roughness=0.20, metallic=0.40, emissive=hex_rgb(0x5AD8E8), emissive_strength=1.1),
        "drone_teal": make_material("mat_drone_teal", hex_rgb(0x289D8F), roughness=0.34, metallic=0.45),
        "drone_blade": make_material("mat_drone_blade", hex_rgb(0xDDEAF0), roughness=0.32, metallic=0.65),
        "white_enamel": make_material("mat_white_enamel", hex_rgb(0xF6F0E4), roughness=0.40, metallic=0.10),
        "bronze": make_material("mat_bronze", hex_rgb(0x8C6B3B), roughness=0.38, metallic=0.80),
        # Nature & mountain materials
        "mtn_vertex": make_material("mat_mtn_vertex", (1.0, 1.0, 1.0), roughness=0.92, metallic=0.0),
        "bark": make_material("mat_bark", hex_rgb(0x6C4A2D), roughness=0.90, metallic=0.0),
        "foliage_pine": make_material("mat_foliage_pine", hex_rgb(0x3D8A4B), roughness=0.84, metallic=0.0),
        "foliage_leaf": make_material("mat_foliage_leaf", hex_rgb(0x52A854), roughness=0.82, metallic=0.0),
        "rock_gray": make_material("mat_rock_gray", hex_rgb(0x8C8D8E), roughness=0.90, metallic=0.02),
        # Hero castle damage materials
        "scorch_wall": make_material("mat_scorch_wall", hex_rgb(0xC9B99F), roughness=0.92, metallic=0.0),
        "scorch_dark": make_material("mat_scorch_dark", hex_rgb(0x2B231E), roughness=0.95, metallic=0.04),
        "charred_wood": make_material("mat_charred_wood", hex_rgb(0x221A14), roughness=0.94, metallic=0.0),
        "ember_glow": make_material("mat_ember_glow", hex_rgb(0xFF6B1A), roughness=0.35, metallic=0.0, emissive=hex_rgb(0xFF4500), emissive_strength=2.6),
    }


class MeshBuilder:
    """Builds multi-material beveled meshes cleanly inside one Blender Object."""

    def __init__(self, name, pal):
        self.name = name
        self.pal = pal
        self.bm = bmesh.new()
        self.mat_list = []
        self.mat_idx = {}

    def _get_mat_index(self, mat_key):
        if mat_key not in self.mat_idx:
            self.mat_idx[mat_key] = len(self.mat_list)
            self.mat_list.append(self.pal[mat_key])
        return self.mat_idx[mat_key]

    def _transform_and_assign(self, geom, pos, rot=(0, 0, 0), scale=(1, 1, 1), mat_key="cream", bevel=0.0, bevel_segs=1, smooth=False):
        verts = [e for e in geom if isinstance(e, bmesh.types.BMVert)]
        edges = [e for e in geom if isinstance(e, bmesh.types.BMEdge)]
        faces = [e for e in geom if isinstance(e, bmesh.types.BMFace)]

        # Optional local bevel BEFORE non-uniform scaling? Better after scale!
        S = Matrix.Diagonal((scale[0], scale[2], scale[1], 1.0))  # note: local primitive built in Blender axes!
        # Wait: keep local scale in Three.js (sx, sy_up, sz_fwd) mapped to Blender (sx, sz, sy)!
        bmesh.ops.scale(self.bm, vec=(scale[0], scale[2], scale[1]), verts=verts)

        if bevel > 0 and edges:
            res = bmesh.ops.bevel(
                self.bm,
                geom=edges,
                offset=bevel,
                offset_type='OFFSET',
                segments=bevel_segs,
                profile=0.5,
                affect='EDGES',
                clamp_overlap=True,
            )
            verts = [v for v in set(verts + res.get("verts", [])) if v.is_valid]
            faces = [f for f in set(faces + res.get("faces", [])) if f.is_valid]
        else:
            verts = [v for v in verts if v.is_valid]
            faces = [f for f in faces if f.is_valid]

        R = rot_to_b(rot[0], rot[1], rot[2])
        T = Matrix.Translation(to_b(pos[0], pos[1], pos[2]))
        bmesh.ops.transform(self.bm, matrix=T @ R, verts=verts)

        mi = self._get_mat_index(mat_key)
        all_faces = {f for v in verts if v.is_valid for f in v.link_faces if f.is_valid}
        for f in all_faces:
            f.material_index = mi
            f.smooth = smooth

    def box(self, w, h, d, x=0, y=0, z=0, mat="cream", rot=(0, 0, 0), bevel=0.025, bevel_segs=1):
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        geom = list(verts) + list({e for v in verts for e in v.link_edges}) + list({f for v in verts for f in v.link_faces})
        self._transform_and_assign(geom, (x, y, z), rot=rot, scale=(w, h, d), mat_key=mat, bevel=bevel, bevel_segs=bevel_segs, smooth=False)

    def cyl(self, rt, rb, h, segs=16, x=0, y=0, z=0, mat="cream", rot=(0, 0, 0), scale=(1, 1, 1), bevel=0.0, smooth=False):
        res = bmesh.ops.create_cone(
            self.bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=rb,
            radius2=rt,
            depth=h,
        )
        verts = res["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        # Only bevel cap rim edges if requested
        cap_edges = []
        if bevel > 0:
            self.bm.normal_update()
            for e in {e for v in verts for e in v.link_edges}:
                if len(e.link_faces) == 2:
                    n0, n1 = e.link_faces[0].normal, e.link_faces[1].normal
                    if n0.dot(n1) < 0.35:
                        cap_edges.append(e)
        geom = list(verts) + cap_edges + faces
        self._transform_and_assign(geom, (x, y, z), rot=rot, scale=scale, mat_key=mat, bevel=bevel, bevel_segs=1, smooth=smooth)

    def cone(self, r, h, segs=12, x=0, y=0, z=0, mat="terra", rot=(0, 0, 0), scale=(1, 1, 1), smooth=False):
        self.cyl(0.002, r, h, segs=segs, x=x, y=y, z=z, mat=mat, rot=rot, scale=scale, smooth=smooth)

    def sphere(self, r, u=14, v=10, x=0, y=0, z=0, mat="gold", rot=(0, 0, 0), scale=(1, 1, 1), smooth=True):
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=u, v_segments=v, radius=r)
        verts = res["verts"]
        faces = list({f for vt in verts for f in vt.link_faces})
        self._transform_and_assign(list(verts) + faces, (x, y, z), rot=rot, scale=scale, mat_key=mat, smooth=smooth)

    def ico(self, r, subdiv=1, x=0, y=0, z=0, mat="leaf", rot=(0, 0, 0), scale=(1, 1, 1), smooth=False):
        res = bmesh.ops.create_icosphere(self.bm, subdivisions=subdiv, radius=r)
        verts = res["verts"]
        faces = list({f for vt in verts for f in vt.link_faces})
        self._transform_and_assign(list(verts) + faces, (x, y, z), rot=rot, scale=scale, mat_key=mat, smooth=smooth)

    def torus(self, major_r, minor_r, maj_segs=28, min_segs=10, x=0, y=0, z=0, mat="brass", rot=(0, 0, 0), scale=(1, 1, 1), smooth=True):
        """Torus lying in the XZ plane (hole along Y_up) in Three.js space."""
        ring_verts = []
        for i in range(maj_segs):
            a = 2.0 * math.pi * i / maj_segs
            ca, sa = math.cos(a), math.sin(a)
            ring = []
            for j in range(min_segs):
                b = 2.0 * math.pi * j / min_segs
                cb, sb = math.cos(b), math.sin(b)
                rr = major_r + minor_r * cb
                # In Blender local before transform: XY is horizontal, Z is up!
                vx = rr * ca
                vy = rr * sa
                vz = minor_r * sb
                ring.append(self.bm.verts.new((vx, vy, vz)))
            ring_verts.append(ring)
        faces = []
        verts = [v for r in ring_verts for v in r]
        for i in range(maj_segs):
            i2 = (i + 1) % maj_segs
            for j in range(min_segs):
                j2 = (j + 1) % min_segs
                f = self.bm.faces.new((ring_verts[i][j], ring_verts[i2][j], ring_verts[i2][j2], ring_verts[i][j2]))
                faces.append(f)
        self._transform_and_assign(verts + faces, (x, y, z), rot=rot, scale=scale, mat_key=mat, smooth=smooth)

    def prism_roof(self, w, h, d, x=0, y=0, z=0, mat="terra", rot=(0, 0, 0), overhang=0.0):
        """Gable roof prism with ridge along Z (Three.js), base at y=0, peak at y=h."""
        hw = w * 0.5
        hd = d * 0.5
        # Local in Blender coords: X=w, Y=d (Three.js -Z), Z=h (Three.js Y)
        pts = [
            (-hw, -hd, 0), (hw, -hd, 0), (0, -hd, h),
            (-hw, hd, 0), (hw, hd, 0), (0, hd, h),
        ]
        vs = [self.bm.verts.new(p) for p in pts]
        fs = [
            self.bm.faces.new((vs[0], vs[2], vs[1])),  # front tri
            self.bm.faces.new((vs[3], vs[4], vs[5])),  # back tri
            self.bm.faces.new((vs[0], vs[1], vs[4], vs[3])),  # bottom
            self.bm.faces.new((vs[0], vs[3], vs[5], vs[2])),  # left slope
            self.bm.faces.new((vs[1], vs[2], vs[5], vs[4])),  # right slope
        ]
        self._transform_and_assign(vs + fs, (x, y, z), rot=rot, mat_key=mat, smooth=False)

    def strut(self, p1, p2, r1, r2=None, segs=8, mat="timber", smooth=False):
        """Cylinder connecting p1=(x,y,z) to p2=(x,y,z) in Three.js coordinates."""
        if r2 is None:
            r2 = r1
        a = to_b(*p1)
        b = to_b(*p2)
        d = b - a
        length = d.length
        if length < 1e-4:
            return
        res = bmesh.ops.create_cone(
            self.bm, cap_ends=True, cap_tris=False, segments=segs,
            radius1=r1, radius2=r2, depth=length
        )
        verts = res["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        mid = (a + b) * 0.5
        q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        M = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
        bmesh.ops.transform(self.bm, matrix=M, verts=verts)
        mi = self._get_mat_index(mat)
        for f in faces:
            if f.is_valid:
                f.material_index = mi
                f.smooth = smooth

    def gear(self, radius, thickness, teeth=12, tooth_depth=0.14, mat="teal", hub_mat="gold", x=0, y=0, z=0, rot=(0, 0, 0)):
        """Beveled toothed gear lying in XZ plane (axle along Y_up by default)."""
        self.cyl(radius, radius, thickness, segs=teeth * 2, x=x, y=y, z=z, mat=mat, rot=rot, bevel=thickness * 0.14)
        self.cyl(radius * 0.72, radius * 0.72, thickness * 1.15, segs=teeth, x=x, y=y, z=z, mat=mat, rot=rot)
        self.cyl(radius * 0.36, radius * 0.36, thickness * 1.55, segs=12, x=x, y=y, z=z, mat=hub_mat, rot=rot, bevel=0.02)
        R_parent = rot_to_b(*rot)
        base_b = to_b(x, y, z)
        for i in range(teeth):
            a = 2.0 * math.pi * i / teeth
            res = bmesh.ops.create_cube(self.bm, size=1.0)
            verts = res["verts"]
            faces = list({f for v in verts for f in v.link_faces})
            tw = 2.0 * math.pi * radius / teeth * 0.42
            bmesh.ops.scale(self.bm, vec=(tooth_depth, tw, thickness * 0.84), verts=verts)
            # In Blender local: gear in XY plane, axle along Z
            local_M = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((radius + tooth_depth * 0.35, 0, 0))
            bmesh.ops.transform(self.bm, matrix=Matrix.Translation(base_b) @ R_parent @ local_M, verts=verts)
            mi = self._get_mat_index(mat)
            for f in faces:
                if f.is_valid:
                    f.material_index = mi
                    f.smooth = False

    def finalize(self):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        mesh = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for m in self.mat_list:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def export_glb(filename):
    path = os.path.join(OUT_DIR, filename)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_normals=True,
        export_attributes=True,
        export_texcoords=True,
    )
    sz = os.path.getsize(path)
    print(f"Exported {filename} ({sz:,} bytes)")


# =====================================================================
# 1. HERO CASTLE BODY (Clockwork Walking Cottage Fortress)
# =====================================================================
def generate_castle_body():
    clear_scene()
    pal = build_palette()
    mb = MeshBuilder("castle_body", pal)
    DECK_Y = 4.35

    # --- Riveted armored oval boat hull ---
    mb.cyl(1.0, 0.56, 1.08, segs=24, x=0, y=DECK_Y - 0.74, z=0, mat="dark_teal", scale=(1.76, 1, 2.48), bevel=0.05)
    # Keel spine & brass structural hull ribs
    mb.box(0.28, 0.42, 4.1, x=0, y=DECK_Y - 1.18, z=0, mat="brass", bevel=0.04)
    for rz in (-1.4, -0.7, 0.0, 0.7, 1.4):
        hw = 1.72 * math.sqrt(max(0.1, 1.0 - (rz / 2.55) ** 2))
        mb.box(hw * 2.04, 0.14, 0.14, x=0, y=DECK_Y - 0.58, z=rz, mat="brass", bevel=0.02)
    # Upper brass armor band & sculpted prow ornament (+Z front)
    mb.cyl(1.02, 0.96, 0.22, segs=24, x=0, y=DECK_Y - 0.32, z=0, mat="brass", scale=(1.82, 1, 2.56), bevel=0.03)
    # Curved bowsprit & brass figurehead crest at front (+Z)
    mb.strut((0, DECK_Y - 0.2, 2.42), (0, DECK_Y + 0.55, 3.45), 0.13, 0.05, segs=10, mat="timber_dark")
    mb.torus(0.18, 0.04, 16, 8, x=0, y=DECK_Y + 0.12, z=2.82, mat="gold", rot=(math.pi / 2 - 0.5, 0, 0))
    mb.sphere(0.16, 12, 8, x=0, y=DECK_Y + 0.58, z=3.48, mat="gold")
    # Heavy deck rim & bevelled planked deck
    mb.cyl(1.0, 1.0, 0.32, segs=28, x=0, y=DECK_Y - 0.11, z=0, mat="timber", scale=(1.96, 1, 2.76), bevel=0.04)
    mb.cyl(1.0, 1.0, 0.10, segs=28, x=0, y=DECK_Y + 0.04, z=0, mat="plank_a", scale=(1.88, 1, 2.68))
    # Individual beveled wooden deck planks
    idx = 0
    pz = -2.30
    while pz <= 2.31:
        half_w = 1.82 * math.sqrt(max(0.0, 1.0 - (pz / 2.62) ** 2)) - 0.06
        if half_w >= 0.30:
            mb.box(half_w * 2, 0.04, 0.40, x=0, y=DECK_Y + 0.10, z=pz,
                   mat="plank_b" if idx % 2 == 0 else "plank_a", bevel=0.012)
        pz += 0.44
        idx += 1

    # Ornate oval deck railing with turned balusters & brass corner finials
    for ry, rad, mkey in ((0.64, 0.048, "timber"), (0.34, 0.032, "plank_b")):
        mb.torus(1.0, rad, 48, 8, x=0, y=DECK_Y + ry, z=0, mat=mkey, scale=(1.85, 1, 2.65))
    for i in range(28):
        a = 2.0 * math.pi * i / 28
        rx, rz = math.cos(a) * 1.85, math.sin(a) * 2.65
        mb.cyl(0.04, 0.055, 0.64, segs=8, x=rx, y=DECK_Y + 0.36, z=rz, mat="timber")
        if i % 7 == 0:
            mb.sphere(0.075, 10, 8, x=rx, y=DECK_Y + 0.72, z=rz, mat="gold")

    # Hanging wrought-iron deck lanterns (4 corners)
    for lx, lz in ((-1.32, 2.18), (1.32, 2.18), (-1.32, -2.18), (1.32, -2.18)):
        mb.cyl(0.025, 0.025, 0.24, segs=6, x=lx, y=DECK_Y + 0.54, z=lz, mat="iron")
        mb.box(0.22, 0.28, 0.22, x=lx, y=DECK_Y + 0.28, z=lz, mat="lantern", bevel=0.02)
        mb.cone(0.22, 0.18, segs=4, x=lx, y=DECK_Y + 0.48, z=lz, mat="dark_teal", rot=(0, math.pi / 4, 0))
        mb.box(0.24, 0.04, 0.24, x=lx, y=DECK_Y + 0.13, z=lz, mat="brass", bevel=0.008)

    # Planters with sculpted flowers & leaves
    def planter(px, py, pz, ry=0.0, w=0.72):
        mb.box(w, 0.26, 0.34, x=px, y=py, z=pz, mat="terra_dark", rot=(0, ry, 0), bevel=0.025)
        mb.box(w + 0.06, 0.05, 0.38, x=px, y=py + 0.13, z=pz, mat="terra", rot=(0, ry, 0), bevel=0.01)
        ca, sa = math.cos(ry), math.sin(ry)
        for fi in range(4):
            ox = -w * 0.34 + fi * (w * 0.23)
            oz = 0.05 if fi % 2 else -0.04
            wx = px + ox * ca + oz * sa
            wz = pz - ox * sa + oz * ca
            mb.ico(0.15, 1, x=wx, y=py + 0.20, z=wz, mat="leaf" if fi % 2 else "leaf_dark", scale=(1, 0.78, 1))
        for fi, fm in enumerate(("flower_pink", "flower_gold", "crimson")):
            ox = -w * 0.26 + fi * (w * 0.26)
            wx = px + ox * ca + 0.08 * sa
            wz = pz - ox * sa + 0.08 * ca
            mb.ico(0.07, 1, x=wx, y=py + 0.33, z=wz, mat=fm)

    planter(-0.54, DECK_Y + 0.24, 2.32, 0.15)
    planter(0.54, DECK_Y + 0.24, 2.32, -0.15)
    planter(-1.35, DECK_Y + 0.24, -1.70, -0.60)

    # Rear-deck clockwork steam boiler, copper pipes, crates & banded barrels
    mb.cyl(0.42, 0.44, 1.05, segs=16, x=-0.15, y=DECK_Y + 0.68, z=-2.15, mat="copper", rot=(0, 0, math.pi / 2), bevel=0.04)
    for bx in (-0.48, -0.15, 0.18):
        mb.torus(0.44, 0.035, 18, 8, x=bx, y=DECK_Y + 0.68, z=-2.15, mat="brass", rot=(0, 0, math.pi / 2))
    mb.cyl(0.14, 0.14, 0.18, segs=12, x=-0.15, y=DECK_Y + 1.15, z=-2.15, mat="brass")
    mb.cyl(0.10, 0.10, 0.06, segs=12, x=-0.15, y=DECK_Y + 0.72, z=-2.58, mat="clock_face", rot=(math.pi / 2, 0, 0))
    mb.box(0.62, 0.60, 0.62, x=-1.08, y=DECK_Y + 0.41, z=-1.95, mat="plank_b", rot=(0, 0.28, 0), bevel=0.03)
    mb.box(0.46, 0.46, 0.46, x=-1.02, y=DECK_Y + 0.94, z=-1.98, mat="plank_a", rot=(0, -0.16, 0), bevel=0.025)
    mb.cyl(0.28, 0.32, 0.70, segs=12, x=0.68, y=DECK_Y + 0.46, z=-2.18, mat="timber", bevel=0.02)
    mb.torus(0.32, 0.025, 16, 6, x=0.68, y=DECK_Y + 0.65, z=-2.18, mat="brass")
    mb.torus(0.32, 0.025, 16, 6, x=0.68, y=DECK_Y + 0.28, z=-2.18, mat="brass")

    # Helper: recessed beveled cottage window with teal shutters
    def window_unit(wx, wy, wz, ry, w, h, with_planter=False):
        ca, sa = math.cos(ry), math.sin(ry)
        def loc(lx, ly, lz):
            return (wx + lx * ca + lz * sa, wy + ly, wz - lx * sa + lz * ca)
        mb.box(w + 0.18, h + 0.18, 0.10, *loc(0, 0, 0), mat="timber", rot=(0, ry, 0), bevel=0.018)
        mb.box(w, h, 0.04, *loc(0, 0, 0.045), mat="window", rot=(0, ry, 0), bevel=0.0)
        mb.box(0.055, h, 0.05, *loc(0, 0, 0.065), mat="timber_dark", rot=(0, ry, 0), bevel=0.006)
        mb.box(w, 0.055, 0.05, *loc(0, 0, 0.065), mat="timber_dark", rot=(0, ry, 0), bevel=0.006)
        # Sill & header beam
        mb.box(w + 0.28, 0.09, 0.18, *loc(0, -h / 2 - 0.10, 0.05), mat="timber_dark", rot=(0, ry, 0), bevel=0.015)
        mb.box(w + 0.26, 0.08, 0.14, *loc(0, h / 2 + 0.10, 0.03), mat="timber_dark", rot=(0, ry, 0), bevel=0.012)
        for s in (-1, 1):
            mb.box(0.22, h + 0.08, 0.055, *loc(s * (w / 2 + 0.21), 0, 0.02), mat="teal", rot=(0, ry, 0), bevel=0.012)
            mb.box(0.24, 0.04, 0.065, *loc(s * (w / 2 + 0.21), h * 0.25, 0.025), mat="brass", rot=(0, ry, 0), bevel=0.005)
            mb.box(0.24, 0.04, 0.065, *loc(s * (w / 2 + 0.21), -h * 0.25, 0.025), mat="brass", rot=(0, ry, 0), bevel=0.005)
        if with_planter:
            planter(*loc(0, -h / 2 - 0.30, 0.16), ry=ry, w=w + 0.22)

    # Helper: recessed gothic clock bezel (hands added dynamically in JS)
    def clock_bezel(cx, cy, cz, ry, r):
        ca, sa = math.cos(ry), math.sin(ry)
        def loc(lx, ly, lz):
            return (cx + lx * ca + lz * sa, cy + ly, cz - lx * sa + lz * ca)
        mb.torus(r, r * 0.15, 28, 10, *loc(0, 0, 0), mat="brass", rot=(math.pi / 2, ry, 0))
        mb.torus(r * 1.12, r * 0.06, 28, 8, *loc(0, 0, -0.02), mat="timber_dark", rot=(math.pi / 2, ry, 0))
        mb.cyl(r, r, 0.04, 24, *loc(0, 0, 0.005), mat="clock_face", rot=(math.pi / 2, ry, 0))
        for hi in range(12):
            ang = hi / 12.0 * math.pi * 2.0
            tx, ty = math.sin(ang) * r * 0.80, math.cos(ang) * r * 0.80
            mb.box(0.036, 0.11 if hi % 3 == 0 else 0.065, 0.03, *loc(tx, ty, 0.03),
                   mat="timber_dark", rot=(0, ry, -ang), bevel=0.005)
        mb.sphere(0.065, 10, 8, *loc(0, 0, 0.07), mat="gold")

    # ----- FRONT-LEFT HALF-TIMBERED COTTAGE -----
    cx, cy, cz = -0.42, DECK_Y + 0.10, 0.50
    cotW, cotD, cotH, roofH = 1.96, 2.40, 2.56, 1.24
    # Beveled stone masonry plinth + plaster body
    mb.box(cotW + 0.14, 0.42, cotD + 0.14, x=cx, y=cy + 0.21, z=cz, mat="stone_plinth", bevel=0.035)
    mb.box(cotW, cotH, cotD, x=cx, y=cy + cotH / 2, z=cz, mat="cream", bevel=0.03)
    # Half-timbering beams (front/rear + sides)
    for fz in (cotD / 2 + 0.025, -cotD / 2 - 0.025):
        for fx in (-cotW / 2 + 0.07, cotW / 2 - 0.07):
            mb.box(0.15, cotH, 0.07, x=cx + fx, y=cy + cotH / 2, z=cz + fz, mat="timber", bevel=0.014)
        for fy in (0.42, 1.32, cotH - 0.08):
            mb.box(cotW + 0.04, 0.14, 0.07, x=cx, y=cy + fy, z=cz + fz, mat="timber", bevel=0.014)
        mb.box(0.11, 1.05, 0.055, x=cx - cotW / 2 + 0.42, y=cy + 0.85, z=cz + fz, mat="timber", rot=(0, 0, 0.60), bevel=0.01)
        mb.box(0.11, 1.05, 0.055, x=cx + cotW / 2 - 0.42, y=cy + 0.85, z=cz + fz, mat="timber", rot=(0, 0, -0.60), bevel=0.01)
        mb.box(0.11, 1.02, 0.055, x=cx - cotW / 2 + 0.40, y=cy + 1.92, z=cz + fz, mat="timber", rot=(0, 0, -0.58), bevel=0.01)
        mb.box(0.11, 1.02, 0.055, x=cx + cotW / 2 - 0.40, y=cy + 1.92, z=cz + fz, mat="timber", rot=(0, 0, 0.58), bevel=0.01)
    for sx in (-cotW / 2 - 0.025, cotW / 2 + 0.025):
        for sz in (-cotD / 2 + 0.07, 0, cotD / 2 - 0.07):
            mb.box(0.07, cotH, 0.15, x=cx + sx, y=cy + cotH / 2, z=cz + sz, mat="timber", bevel=0.014)
        for fy in (0.42, 1.32, cotH - 0.08):
            mb.box(0.07, 0.14, cotD + 0.04, x=cx + sx, y=cy + fy, z=cz, mat="timber", bevel=0.014)

    # Steep terracotta roof with layered overlapping shingle courses & brass ridge cresting
    mb.prism_roof(cotW + 0.56, roofH, cotD + 0.54, x=cx, y=cy + cotH, z=cz, mat="terra")
    slope_ang = math.atan2(roofH, (cotW + 0.56) / 2.0)
    for s in (-1, 1):
        for si in range(6):
            t = si / 6.0
            sx2 = s * ((cotW + 0.56) / 2.0) * (1.0 - t)
            sy2 = cotH + roofH * t + 0.04
            mb.box(0.34, 0.06, cotD + 0.48, x=cx + sx2, y=cy + sy2, z=cz,
                   mat="terra_dark" if si % 2 else "terra_light", rot=(0, 0, -s * slope_ang), bevel=0.015)
    # Ornate ridge beam & golden finials
    mb.box(0.18, 0.14, cotD + 0.62, x=cx, y=cy + cotH + roofH + 0.04, z=cz, mat="timber_dark", bevel=0.02)
    for fz in (cotD / 2 + 0.30, -cotD / 2 - 0.30):
        mb.cyl(0.03, 0.045, 0.38, segs=8, x=cx, y=cy + cotH + roofH + 0.24, z=cz + fz, mat="gold")
        mb.sphere(0.10, 10, 8, x=cx, y=cy + cotH + roofH + 0.18, z=cz + fz, mat="gold")

    # Gothic rose windows (front & rear gable)
    for gz, gry in ((cotD / 2 + 0.30, 0.0), (-cotD / 2 - 0.30, math.pi)):
        r_rad = 0.44 if gz > 0 else 0.38
        mb.torus(r_rad, 0.075, 24, 10, x=cx, y=cy + cotH + 0.52, z=cz + gz, mat="timber_dark", rot=(math.pi / 2, gry, 0))
        mb.torus(r_rad * 0.96, 0.03, 24, 8, x=cx, y=cy + cotH + 0.52, z=cz + gz + (0.03 if gz > 0 else -0.03), mat="brass", rot=(math.pi / 2, gry, 0))
        mb.cyl(r_rad, r_rad, 0.04, segs=22, x=cx, y=cy + cotH + 0.52, z=cz + gz, mat="window", rot=(math.pi / 2, gry, 0))
        for ri in range(4):
            mb.box(0.045, r_rad * 1.92, 0.05, x=cx, y=cy + cotH + 0.52, z=cz + gz + (0.03 if gz > 0 else -0.03),
                   mat="timber_dark", rot=(0, gry, ri * math.pi / 4), bevel=0.005)
        mb.sphere(0.085, 10, 8, x=cx, y=cy + cotH + 0.52, z=cz + gz + (0.06 if gz > 0 else -0.06), mat="gold")

    # Arched cottage doors (front + rear)
    for dx, dz, ry in ((0, cotD / 2 + 0.04, 0.0), (0.45, -cotD / 2 - 0.04, math.pi)):
        sgn = 1 if ry == 0 else -1
        mb.box(0.76, 1.36, 0.10, x=cx + dx, y=cy + 0.68, z=cz + dz, mat="timber", rot=(0, ry, 0), bevel=0.02)
        mb.box(0.58, 1.22, 0.10, x=cx + dx, y=cy + 0.61, z=cz + dz + sgn * 0.02, mat="teal", rot=(0, ry, 0), bevel=0.015)
        mb.cyl(0.28, 0.28, 0.06, segs=16, x=cx + dx, y=cy + 1.18, z=cz + dz + sgn * 0.04, mat="teal", rot=(math.pi / 2, ry, 0))
        mb.cyl(0.16, 0.16, 0.08, segs=14, x=cx + dx, y=cy + 1.18, z=cz + dz + sgn * 0.055, mat="window", rot=(math.pi / 2, ry, 0))
        mb.sphere(0.055, 8, 6, x=cx + dx + sgn * 0.19, y=cy + 0.62, z=cz + dz + sgn * 0.09, mat="gold")
        mb.box(0.88, 0.14, 0.36, x=cx + dx, y=cy + 0.05, z=cz + dz + sgn * 0.20, mat="stone_plinth", rot=(0, ry, 0), bevel=0.02)

    # Cottage windows
    window_unit(cx - 0.62, cy + 1.78, cz + cotD / 2 + 0.03, 0, 0.50, 0.66, True)
    window_unit(cx + 0.62, cy + 1.78, cz + cotD / 2 + 0.03, 0, 0.50, 0.66, True)
    window_unit(cx - 0.55, cy + 1.70, cz - cotD / 2 - 0.03, math.pi, 0.50, 0.66, True)
    window_unit(cx - cotW / 2 - 0.03, cy + 1.78, cz + 0.55, -math.pi / 2, 0.50, 0.66, True)
    window_unit(cx - cotW / 2 - 0.03, cy + 0.78, cz - 0.55, -math.pi / 2, 0.44, 0.56, False)
    window_unit(cx + cotW / 2 + 0.03, cy + 1.78, cz + 0.85, math.pi / 2, 0.50, 0.66, False)

    # Tall brass-banded chimney (exact emitter top at (-1.05, DECK_Y + 4.85, 0.12))
    chx, chz = cx - 0.63, cz - 0.38
    mb.cyl(0.22, 0.29, 1.92, segs=10, x=chx, y=cy + cotH + 0.96, z=chz, mat="dark_teal", bevel=0.02)
    for by in (cotH + 0.45, cotH + 1.05, cotH + 1.62):
        mb.torus(0.28, 0.05, 14, 8, x=chx, y=cy + by, z=chz, mat="brass")
    mb.cyl(0.35, 0.25, 0.22, segs=10, x=chx, y=cy + cotH + 1.98, z=chz, mat="iron", bevel=0.02)

    # ----- CLOCK TOWER (Right-Rear) -----
    tx, ty, tz = 0.92, DECK_Y + 0.10, -0.85
    towW, towH = 1.32, 4.18
    mb.box(towW + 0.24, 0.44, towW + 0.24, x=tx, y=ty + 0.22, z=tz, mat="stone_plinth", bevel=0.04)
    mb.box(towW, towH, towW, x=tx, y=ty + towH / 2, z=tz, mat="cream", bevel=0.03)
    # Corbelled belfry crown
    mb.box(towW + 0.22, 0.28, towW + 0.22, x=tx, y=ty + towH - 0.04, z=tz, mat="timber_dark", bevel=0.03)
    for ox in (-0.52, 0.0, 0.52):
        for s in (-1, 1):
            mb.box(0.14, 0.24, 0.22, x=tx + ox, y=ty + towH - 0.24, z=tz + s * (towW / 2 + 0.08), mat="timber", bevel=0.015)
            mb.box(0.22, 0.24, 0.14, x=tx + s * (towW / 2 + 0.08), y=ty + towH - 0.24, z=tz + ox, mat="timber", bevel=0.015)
    # Timber framing on 4 faces
    for ry in (0, math.pi / 2, math.pi, -math.pi / 2):
        ca, sa = math.cos(ry), math.sin(ry)
        def tloc(lx, ly, lz):
            return (tx + lx * ca + lz * sa, ty + ly, tz - lx * sa + lz * ca)
        for fx in (-towW / 2 + 0.07, towW / 2 - 0.07):
            mb.box(0.14, towH, 0.07, *tloc(fx, towH / 2, towW / 2 + 0.02), mat="timber", rot=(0, ry, 0), bevel=0.012)
        for fy in (0.50, 1.55, 2.60, towH - 0.34):
            mb.box(towW + 0.04, 0.13, 0.07, *tloc(0, fy, towW / 2 + 0.02), mat="timber", rot=(0, ry, 0), bevel=0.012)
        mb.box(0.11, 1.0, 0.055, *tloc(-towW / 2 + 0.36, 1.02, towW / 2 + 0.02), mat="timber", rot=(0, ry, 0.56), bevel=0.01)
        mb.box(0.11, 1.0, 0.055, *tloc(towW / 2 - 0.36, 2.08, towW / 2 + 0.02), mat="timber", rot=(0, ry, -0.56), bevel=0.01)

    # Three clock faces (front, left towards camera, rear)
    clock_bezel(tx, ty + 3.35, tz + towW / 2 + 0.06, 0, 0.46)
    clock_bezel(tx - towW / 2 - 0.06, ty + 3.35, tz, -math.pi / 2, 0.46)
    clock_bezel(tx, ty + 3.35, tz - towW / 2 - 0.06, math.pi, 0.46)

    window_unit(tx, ty + 2.05, tz + towW / 2 + 0.03, 0, 0.42, 0.56, True)
    window_unit(tx - towW / 2 - 0.03, ty + 2.05, tz, -math.pi / 2, 0.42, 0.56, True)
    window_unit(tx, ty + 2.05, tz - towW / 2 - 0.03, math.pi, 0.42, 0.56, True)
    window_unit(tx, ty + 0.95, tz - towW / 2 - 0.03, math.pi, 0.46, 0.62, False)
    window_unit(tx + towW / 2 + 0.03, ty + 1.00, tz, math.pi / 2, 0.42, 0.56, False)

    # Steep octagonal teal-slate spire with flared skirt, layered rings, spire dormers & gilded finial
    spire_y = ty + towH + 0.06
    spire_h = 2.42
    mb.cyl(0.86, 1.24, 0.42, segs=8, x=tx, y=spire_y + 0.21, z=tz, mat="spire_dark", rot=(0, math.pi / 8, 0))
    mb.cone(0.96, spire_h - 0.18, segs=8, x=tx, y=spire_y + 0.32 + (spire_h - 0.18) / 2, z=tz, mat="spire", rot=(0, math.pi / 8, 0))
    for ri in range(4):
        rt = ri / 4.0
        ring_r = 1.04 * (1.0 - (0.20 + rt * spire_h * 0.78) / spire_h) + 0.04
        mb.cyl(ring_r, ring_r + 0.04, 0.13, segs=8, x=tx, y=spire_y + 0.24 + rt * spire_h * 0.76, z=tz,
               mat="spire_dark" if ri % 2 else "teal", rot=(0, math.pi / 8, 0))
    # Spire finial mast + brass orb
    mb.cyl(0.035, 0.055, 0.72, segs=8, x=tx, y=spire_y + spire_h + 0.34, z=tz, mat="gold")
    mb.sphere(0.15, 12, 8, x=tx, y=spire_y + spire_h + 0.14, z=tz, mat="gold")
    mb.torus(0.22, 0.03, 18, 6, x=tx, y=spire_y + spire_h + 0.14, z=tz, mat="brass")

    # Windmill support tripod struts (exact anchor to hub at (-1.55, DECK_Y + 3.15, -1.35))
    hub = (-1.55, DECK_Y + 3.15, -1.35)
    for pt in ((-1.15, DECK_Y + 0.12, -1.90), (0.55, DECK_Y + 2.55, -1.52), (-0.95, DECK_Y + 2.35, -0.72)):
        mb.strut(pt, hub, 0.075, 0.06, segs=8, mat="timber")
    mb.sphere(0.18, 12, 8, x=hub[0], y=hub[1], z=hub[2], mat="brass")

    # Climbing ivy vines with small blossoms
    def vine(vx, vy0, vz, height, lean):
        steps = max(4, int(height / 0.28))
        for i in range(steps + 1):
            t = i / steps
            mb.ico(0.13 - t * 0.035, 1,
                   x=vx + math.sin(i * 1.7) * 0.09 + lean * t,
                   y=vy0 + t * height, z=vz,
                   mat="leaf" if i % 2 else "leaf_dark", scale=(1, 0.85, 1))
            if i % 3 == 1:
                mb.ico(0.055, 1, x=vx + 0.12, y=vy0 + t * height, z=vz + 0.08, mat="flower_pink")
    vine(cx - cotW / 2 + 0.05, cy + 0.15, cz + cotD / 2 + 0.10, 2.2, 0.15)
    vine(cx + cotW / 2 - 0.05, cy + 0.15, cz + cotD / 2 + 0.10, 1.7, -0.12)
    vine(tx - towW / 2 - 0.08, ty + 0.20, tz - towW / 2 + 0.15, 2.6, 0.0)

    mb.finalize()
    export_glb("castle_body.glb")


# =====================================================================
# 1b. HERO CASTLE INTERMEDIATE DAMAGE STATES (Full-Detail 25%, 50%, 75% Damage)
# =====================================================================
def build_damaged_castle_variant(node_name, pal, dmg):
    """
    Build a high-detail Blender hero castle at dmg = 25, 50, or 75 percent battle damage.
    Preserves ALL architectural craft (shutters, arched doors, rose windows, clock dials,
    half-timber diagonal braces, planters, ivy, lanterns, boiler, barrels, crates, spire bands)
    while sculpting realistic cannonball breaches, branched masonry cracks, broken shutters,
    slipped shingles, exposed trusses, and glowing interior embers.
    """
    mb = MeshBuilder(node_name, pal)
    DECK_Y = 4.35
    wall_mat = "cream2" if dmg == 25 else "scorch_wall"
    beam_mat = "timber" if dmg == 25 else ("timber_dark" if dmg == 50 else "charred_wood")
    beam_dark = "timber_dark" if dmg < 75 else "charred_wood"
    plank_a = "plank_a" if dmg == 25 else ("plank_b" if dmg == 50 else "timber")
    plank_b = "plank_b" if dmg == 25 else ("timber" if dmg == 50 else "charred_wood")
    brass_m = "brass" if dmg == 25 else ("rust" if dmg == 50 else "rust_dark")
    hull_m = "dark_teal" if dmg < 75 else "steel_dark"
    teal_m = "teal" if dmg < 75 else "dark_teal"
    rng = random.Random(1000 + dmg * 37)

    # Helper: fine branched zigzag masonry fissure crack flush on a wall face
    def wall_crack(wx, wy, wz, ry, scale=1.0, branches=3):
        ca, sa = math.cos(ry), math.sin(ry)
        def loc(lx, ly, lz):
            return (wx + lx * ca + lz * sa, wy + ly, wz - lx * sa + lz * ca)
        for bi in range(branches):
            ang = -0.9 + bi * (1.8 / max(1, branches - 1)) + rng.uniform(-0.2, 0.2)
            px, py = 0.0, 0.0
            for si in range(4):
                seg_len = rng.uniform(0.16, 0.28) * scale
                ang += rng.uniform(-0.55, 0.55)
                nx = px + math.cos(ang) * seg_len
                ny = py + math.sin(ang) * seg_len
                mx, my = (px + nx) * 0.5, (py + ny) * 0.5
                seg_ang = math.atan2(ny - py, nx - px)
                mb.box(seg_len * 1.08, 0.032 * scale, 0.035, *loc(mx, my, 0.012),
                       mat="scorch_dark", rot=(0, ry, seg_ang), bevel=0.004)
                px, py = nx, ny

    # Helper: organic jagged cannonball breach (recessed hollow + broken bricks + snapped wooden lath + embers)
    def cannon_breach(wx, wy, wz, ry, rad=0.38, fiery=False):
        ca, sa = math.cos(ry), math.sin(ry)
        def loc(lx, ly, lz):
            return (wx + lx * ca + lz * sa, wy + ly, wz - lx * sa + lz * ca)
        # Jagged organic dark breach cavity
        for ci in range(5):
            ang = ci * (math.pi * 2 / 5) + rng.uniform(-0.3, 0.3)
            r_off = rad * rng.uniform(0.12, 0.42)
            mb.ico(rad * rng.uniform(0.42, 0.65), 1,
                   *loc(math.cos(ang) * r_off, math.sin(ang) * r_off, -0.02),
                   mat="scorch_dark", scale=(1.1, 0.95, 0.32))
        # Scorched plaster rim & broken brick chips around perimeter
        for bi in range(7):
            ang = bi * (math.pi * 2 / 7) + rng.uniform(-0.25, 0.25)
            rx_b = math.cos(ang) * rad * rng.uniform(0.75, 1.05)
            ry_b = math.sin(ang) * rad * rng.uniform(0.75, 1.05)
            mb.box(rng.uniform(0.12, 0.22), rng.uniform(0.08, 0.14), 0.07,
                   *loc(rx_b, ry_b, 0.02),
                   mat="stone_plinth" if bi % 2 else "scorch_wall",
                   rot=(rng.uniform(-0.2, 0.2), ry, ang + rng.uniform(-0.4, 0.4)), bevel=0.012)
        # Exposed snapped wooden lath studs crossing the cavity
        for li in range(3):
            ly_s = (-0.42 + li * 0.42) * rad
            mb.strut(loc(-rad * 0.92, ly_s, 0.01), loc(rad * rng.uniform(-0.1, 0.35), ly_s + rng.uniform(-0.08, 0.08), 0.06),
                     0.038, 0.022, segs=6, mat="charred_wood")
            mb.strut(loc(rad * 0.92, ly_s * 0.7, 0.01), loc(rad * rng.uniform(0.15, 0.48), ly_s * 0.7 + rng.uniform(-0.06, 0.06), 0.05),
                     0.036, 0.020, segs=6, mat="timber_dark")
        # Radiating masonry cracks
        wall_crack(wx, wy, wz, ry, scale=rad * 2.2, branches=4)
        # Glowing interior embers deep inside breach at heavy damage
        if fiery:
            for ei in range(3):
                mb.ico(rad * rng.uniform(0.22, 0.38), 1,
                       *loc(rng.uniform(-0.28, 0.28) * rad, rng.uniform(-0.25, 0.25) * rad, 0.03),
                       mat="ember_glow", scale=(1.1, 0.9, 0.35))

    # --- Riveted armored oval boat hull + keel + brass ribs ---
    mb.cyl(1.0, 0.56, 1.08, segs=24, x=0, y=DECK_Y - 0.74, z=0, mat=hull_m, scale=(1.76, 1, 2.48), bevel=0.05)
    mb.box(0.28, 0.42, 4.1, x=0, y=DECK_Y - 1.18, z=0, mat=brass_m, bevel=0.04)
    for rz in (-1.4, -0.7, 0.0, 0.7, 1.4):
        hw = 1.72 * math.sqrt(max(0.1, 1.0 - (rz / 2.55) ** 2))
        mb.box(hw * 2.04, 0.14, 0.14, x=0, y=DECK_Y - 0.58, z=rz, mat=brass_m, bevel=0.02)
    mb.cyl(1.02, 0.96, 0.22, segs=24, x=0, y=DECK_Y - 0.32, z=0, mat=brass_m, scale=(1.82, 1, 2.56), bevel=0.03)
    # Bowsprit & figurehead (intact at 25%, bent/cracked at 50%, snapped splintered stub at 75%)
    if dmg == 25:
        mb.strut((0, DECK_Y - 0.2, 2.42), (0, DECK_Y + 0.55, 3.45), 0.13, 0.05, segs=10, mat=beam_dark)
        mb.torus(0.18, 0.04, 16, 8, x=0, y=DECK_Y + 0.12, z=2.82, mat="gold", rot=(math.pi / 2 - 0.5, 0, 0))
        mb.sphere(0.16, 12, 8, x=0, y=DECK_Y + 0.58, z=3.48, mat="gold")
    elif dmg == 50:
        mb.strut((0, DECK_Y - 0.2, 2.42), (0.14, DECK_Y + 0.32, 3.22), 0.13, 0.05, segs=10, mat=beam_dark)
        mb.torus(0.18, 0.04, 16, 8, x=0.06, y=DECK_Y + 0.06, z=2.78, mat="brass", rot=(math.pi / 2 - 0.3, 0.18, 0))
        mb.sphere(0.15, 10, 8, x=0.14, y=DECK_Y + 0.34, z=3.24, mat="rust")
    else:
        mb.strut((0, DECK_Y - 0.2, 2.42), (-0.08, DECK_Y + 0.08, 2.86), 0.13, 0.08, segs=8, mat="charred_wood")

    # Heavy deck rim & individual beveled wooden deck planks (popped/charred with damage)
    mb.cyl(1.0, 1.0, 0.32, segs=28, x=0, y=DECK_Y - 0.11, z=0, mat=beam_mat, scale=(1.96, 1, 2.76), bevel=0.04)
    mb.cyl(1.0, 1.0, 0.10, segs=28, x=0, y=DECK_Y + 0.04, z=0, mat=plank_a, scale=(1.88, 1, 2.68))
    idx = 0
    pz = -2.30
    while pz <= 2.31:
        half_w = 1.82 * math.sqrt(max(0.0, 1.0 - (pz / 2.62) ** 2)) - 0.06
        if half_w >= 0.30 and not (dmg >= 75 and idx in (2, 7)):
            tilt = rng.uniform(-0.08, 0.08) if dmg >= 50 and idx % 3 == 0 else 0.0
            dy_p = 0.04 if (dmg >= 50 and idx % 3 == 0) else 0.0
            mb.box(half_w * 2, 0.04, 0.40, x=0, y=DECK_Y + 0.10 + dy_p, z=pz,
                   mat="charred_wood" if (dmg >= 75 and idx % 3 == 1) else (plank_b if idx % 2 == 0 else plank_a),
                   rot=(0, 0, tilt), bevel=0.012)
        pz += 0.44
        idx += 1

    # Ornate oval deck railing (built in individual segments so broken sections have genuine gaps & crooked rails!)
    missing_posts = {3, 4} if dmg == 25 else ({2, 3, 4, 14, 15, 22} if dmg == 50 else {1, 2, 3, 4, 5, 10, 11, 14, 15, 16, 21, 22, 23})
    for i in range(28):
        if i in missing_posts:
            continue
        a0 = 2.0 * math.pi * i / 28
        a1 = 2.0 * math.pi * ((i + 1) % 28) / 28
        rx, rz = math.cos(a0) * 1.85, math.sin(a0) * 2.65
        lean = rng.uniform(-0.22, 0.22) if (dmg >= 50 and ((i + 1) % 28 in missing_posts or (i - 1) % 28 in missing_posts)) else 0.0
        mb.cyl(0.04, 0.055, 0.64, segs=8, x=rx, y=DECK_Y + 0.36, z=rz, mat=beam_mat, rot=(lean, 0, -lean))
        if i % 7 == 0 and (dmg < 75 or i % 14 == 0):
            mb.sphere(0.075, 10, 8, x=rx, y=DECK_Y + 0.72, z=rz, mat=brass_m)
        if (i + 1) % 28 not in missing_posts:
            nx, nz = math.cos(a1) * 1.85, math.sin(a1) * 2.65
            mb.strut((rx, DECK_Y + 0.64, rz), (nx, DECK_Y + 0.64, nz), 0.045, 0.045, segs=6, mat=beam_mat)
            mb.strut((rx, DECK_Y + 0.34, rz), (nx, DECK_Y + 0.34, nz), 0.030, 0.030, segs=6, mat=plank_b)

    # Hanging wrought-iron deck lanterns (4 corners — progressively crooked/shattered)
    for li, (lx, lz) in enumerate(((-1.32, 2.18), (1.32, 2.18), (-1.32, -2.18), (1.32, -2.18))):
        if dmg == 75 and li in (1, 2):
            mb.cyl(0.025, 0.025, 0.16, segs=6, x=lx, y=DECK_Y + 0.56, z=lz, mat="iron")
            continue
        crook = (0.28, 0.0, 0.22) if (dmg >= 25 and li == 1) or (dmg >= 50 and li == 2) else (0, 0, 0)
        l_mat = "scorch_dark" if (dmg >= 50 and li in (1, 2)) or (dmg == 75 and li == 0) else "lantern"
        mb.cyl(0.025, 0.025, 0.24, segs=6, x=lx, y=DECK_Y + 0.54, z=lz, mat="iron")
        mb.box(0.22, 0.28, 0.22, x=lx, y=DECK_Y + 0.28, z=lz, mat=l_mat, rot=crook, bevel=0.02)
        mb.cone(0.22, 0.18, segs=4, x=lx, y=DECK_Y + 0.48, z=lz, mat=hull_m, rot=(crook[0], math.pi / 4, crook[2]))
        mb.box(0.24, 0.04, 0.24, x=lx, y=DECK_Y + 0.13, z=lz, mat=brass_m, rot=crook, bevel=0.008)

    # Planters with sculpted flowers & leaves (progressively tilted/wilted/charred)
    def planter(px, py, pz, ry=0.0, w=0.72, broken=False):
        tilt_z = 0.22 if broken else (0.06 if dmg >= 50 else 0.0)
        ca, sa = math.cos(ry), math.sin(ry)
        mb.box(w, 0.26, 0.34, x=px, y=py, z=pz, mat="terra_dark", rot=(0, ry, tilt_z), bevel=0.025)
        mb.box(w + 0.06, 0.05, 0.38, x=px, y=py + 0.13, z=pz, mat="terra", rot=(0, ry, tilt_z), bevel=0.01)
        if dmg < 75:
            for fi in range(4):
                if broken and fi == 2:
                    continue
                ox = -w * 0.34 + fi * (w * 0.23)
                oz = 0.05 if fi % 2 else -0.04
                wx = px + ox * ca + oz * sa
                wz = pz - ox * sa + oz * ca
                lmat = "charred_wood" if (dmg >= 50 and fi % 2 == 0) else ("leaf" if fi % 2 else "leaf_dark")
                mb.ico(0.15, 1, x=wx, y=py + 0.20, z=wz, mat=lmat, scale=(1, 0.78, 1))
            if dmg == 25 or not broken:
                for fi, fm in enumerate(("flower_pink", "flower_gold", "crimson")):
                    if dmg >= 50 and fi == 1:
                        continue
                    ox = -w * 0.26 + fi * (w * 0.26)
                    wx = px + ox * ca + 0.08 * sa
                    wz = pz - ox * sa + 0.08 * ca
                    mb.ico(0.07, 1, x=wx, y=py + 0.33, z=wz, mat=fm)

    planter(-0.54, DECK_Y + 0.24, 2.32, 0.15, broken=(dmg >= 50))
    if dmg < 75:
        planter(0.54, DECK_Y + 0.24, 2.32, -0.15, broken=(dmg >= 25))
    planter(-1.35, DECK_Y + 0.24, -1.70, -0.60, broken=(dmg >= 50))

    # Rear-deck clockwork steam boiler, copper pipes, crates & banded barrels (battered/toppled)
    b_tilt = 0.04 if dmg == 25 else (0.14 if dmg == 50 else 0.26)
    mb.cyl(0.42, 0.44, 1.05, segs=16, x=-0.15, y=DECK_Y + 0.68 - b_tilt * 0.3, z=-2.15,
           mat="copper" if dmg < 75 else "rust_dark", rot=(b_tilt, 0, math.pi / 2), bevel=0.04)
    for bx in (-0.48, -0.15, 0.18):
        mb.torus(0.44, 0.035, 18, 8, x=bx, y=DECK_Y + 0.68 - b_tilt * 0.3, z=-2.15, mat=brass_m, rot=(b_tilt, 0, math.pi / 2))
    mb.cyl(0.14, 0.14, 0.18, segs=12, x=-0.15, y=DECK_Y + 1.15 - b_tilt * 0.3, z=-2.15, mat=brass_m)
    mb.cyl(0.10, 0.10, 0.06, segs=12, x=-0.15, y=DECK_Y + 0.72, z=-2.58, mat="scorch_dark" if dmg >= 50 else "clock_face", rot=(math.pi / 2, 0, 0))
    mb.box(0.62, 0.60, 0.62, x=-1.08, y=DECK_Y + 0.41, z=-1.95, mat=plank_b, rot=(0.12 if dmg >= 50 else 0, 0.28, 0.15 if dmg >= 75 else 0), bevel=0.03)
    if dmg < 75:
        mb.box(0.46, 0.46, 0.46, x=-1.02 + (0.25 if dmg >= 50 else 0), y=DECK_Y + (0.34 if dmg >= 50 else 0.94), z=-1.98, mat=plank_a, rot=(0.3 if dmg >= 50 else 0, -0.16, 0.25 if dmg >= 50 else 0), bevel=0.025)
    # Banded barrel (knocked on its side at 50%+)
    mb.cyl(0.28, 0.32, 0.70, segs=12, x=0.68, y=DECK_Y + (0.36 if dmg >= 50 else 0.46), z=-2.18, mat=beam_mat,
           rot=(math.pi / 2 if dmg >= 50 else 0, 0.4 if dmg >= 50 else 0, 0), bevel=0.02)
    if dmg < 50:
        mb.torus(0.32, 0.025, 16, 6, x=0.68, y=DECK_Y + 0.65, z=-2.18, mat=brass_m)
        mb.torus(0.32, 0.025, 16, 6, x=0.68, y=DECK_Y + 0.28, z=-2.18, mat=brass_m)

    # Helper: full recessed cottage window with teal shutters, brass hinges, mullions & progressive battle damage!
    win_counter = [0]
    def window_unit(wx, wy, wz, ry, w, h, with_planter=False):
        wi = win_counter[0]
        win_counter[0] += 1
        ca, sa = math.cos(ry), math.sin(ry)
        def loc(lx, ly, lz):
            return (wx + lx * ca + lz * sa, wy + ly, wz - lx * sa + lz * ca)
        is_shattered = (dmg == 25 and wi % 4 == 1) or (dmg == 50 and wi % 2 == 0) or (dmg == 75)
        is_fiery = (dmg == 75 and wi % 2 == 0)
        pane_mat = "ember_glow" if is_fiery else ("scorch_dark" if is_shattered else "window")
        mb.box(w + 0.18, h + 0.18, 0.10, *loc(0, 0, 0), mat=beam_mat, rot=(0, ry, 0), bevel=0.018)
        mb.box(w, h, 0.04, *loc(0, 0, 0.045), mat=pane_mat, rot=(0, ry, 0), bevel=0.0)
        # Mullions (cracked/crooked when shattered)
        if not (dmg == 75 and wi % 3 == 0):
            mb.box(0.055, h, 0.05, *loc(0, 0, 0.065), mat=beam_dark, rot=(0, ry, 0.12 if is_shattered else 0), bevel=0.006)
        mb.box(w, 0.055, 0.05, *loc(0, 0, 0.065), mat=beam_dark, rot=(0, ry, -0.08 if is_shattered else 0), bevel=0.006)
        mb.box(w + 0.28, 0.09, 0.18, *loc(0, -h / 2 - 0.10, 0.05), mat=beam_dark, rot=(0, ry, 0), bevel=0.015)
        mb.box(w + 0.26, 0.08, 0.14, *loc(0, h / 2 + 0.10, 0.03), mat=beam_dark, rot=(0, ry, 0), bevel=0.012)
        # Teal shutters + brass hinges (hanging crooked or torn off progressively!)
        for s in (-1, 1):
            if dmg == 50 and is_shattered and s == 1:
                continue
            if dmg == 75 and ((wi + (1 if s > 0 else 0)) % 3 == 0):
                continue
            sh_tilt = (s * 0.24) if (dmg >= 25 and is_shattered) or (dmg >= 50 and s == -1) else 0.0
            sh_dy = -0.06 if sh_tilt != 0 else 0.0
            mb.box(0.22, h + 0.08, 0.055, *loc(s * (w / 2 + 0.21), sh_dy, 0.02), mat=teal_m, rot=(0, ry, sh_tilt), bevel=0.012)
            mb.box(0.24, 0.04, 0.065, *loc(s * (w / 2 + 0.21), h * 0.25 + sh_dy, 0.025), mat=brass_m, rot=(0, ry, sh_tilt), bevel=0.005)
            mb.box(0.24, 0.04, 0.065, *loc(s * (w / 2 + 0.21), -h * 0.25 + sh_dy, 0.025), mat=brass_m, rot=(0, ry, sh_tilt), bevel=0.005)
        if with_planter and not (dmg == 75 and wi % 2 == 1):
            planter(*loc(0, -h / 2 - 0.30, 0.16), ry=ry, w=w + 0.22, broken=is_shattered)

    # Helper: detailed Gothic clock bezel with all 12 hour ticks (progressively battered!)
    def clock_bezel(cx_c, cy_c, cz_c, ry, r):
        ca, sa = math.cos(ry), math.sin(ry)
        def loc(lx, ly, lz):
            return (cx_c + lx * ca + lz * sa, cy_c + ly, cz_c - lx * sa + lz * ca)
        mb.torus(r, r * 0.15, 28, 10, *loc(0, 0, 0), mat=brass_m, rot=(math.pi / 2, ry, 0))
        mb.torus(r * 1.12, r * 0.06, 28, 8, *loc(0, 0, -0.02), mat=beam_dark, rot=(math.pi / 2, ry, 0))
        face_m = "scorch_dark" if dmg >= 50 else "clock_face"
        mb.cyl(r, r, 0.04, 24, *loc(0, 0, 0.005), mat=face_m, rot=(math.pi / 2, ry, 0))
        for hi in range(12):
            if dmg >= 50 and hi in (2, 3, 8):
                continue
            ang = hi / 12.0 * math.pi * 2.0
            tx_h, ty_h = math.sin(ang) * r * 0.80, math.cos(ang) * r * 0.80
            mb.box(0.036, 0.11 if hi % 3 == 0 else 0.065, 0.03, *loc(tx_h, ty_h, 0.03),
                   mat="brass" if dmg >= 50 else "timber_dark", rot=(0, ry, -ang), bevel=0.005)
        if dmg < 50:
            mb.sphere(0.065, 10, 8, *loc(0, 0, 0.07), mat="gold")
            # Fine crack across glass at 25%
            mb.box(r * 1.4, 0.024, 0.02, *loc(0.04, -0.05, 0.04), mat="scorch_dark", rot=(0, ry, 0.65))
        else:
            # Shattered clock dial with jagged spoke & exposed interior gear
            gx, gy, gz_g = loc(-0.08, -0.06, 0.04)
            mb.gear(r * 0.45, 0.06, teeth=8, tooth_depth=0.06, mat="rust", hub_mat="brass", x=gx, y=gy, z=gz_g, rot=(math.pi / 2, ry, 0))

    # ----- FRONT-LEFT HALF-TIMBERED COTTAGE -----
    cx, cy, cz = -0.42, DECK_Y + 0.10, 0.50
    cotW, cotD, cotH, roofH = 1.96, 2.40, 2.56, 1.24
    mb.box(cotW + 0.14, 0.42, cotD + 0.14, x=cx, y=cy + 0.21, z=cz, mat="stone_plinth", bevel=0.035)
    body_h = cotH * (0.86 if dmg == 75 else 1.0)
    mb.box(cotW, body_h, cotD, x=cx, y=cy + body_h / 2, z=cz, mat=wall_mat, bevel=0.03)

    # Full half-timbering beams + diagonal cross-braces on ALL 4 cottage faces!
    for fz in (cotD / 2 + 0.025, -cotD / 2 - 0.025):
        for fx in (-cotW / 2 + 0.07, cotW / 2 - 0.07):
            mb.box(0.15, body_h, 0.07, x=cx + fx, y=cy + body_h / 2, z=cz + fz, mat=beam_mat, bevel=0.014)
        for fy in (0.42, 1.32, body_h - 0.08):
            mb.box(cotW + 0.04, 0.14, 0.07, x=cx, y=cy + fy, z=cz + fz, mat=beam_mat, bevel=0.014)
        mb.box(0.11, 1.05, 0.055, x=cx - cotW / 2 + 0.42, y=cy + 0.85, z=cz + fz, mat=beam_mat, rot=(0, 0, 0.60), bevel=0.01)
        mb.box(0.11, 1.05, 0.055, x=cx + cotW / 2 - 0.42, y=cy + 0.85, z=cz + fz, mat=beam_mat, rot=(0, 0, -0.60), bevel=0.01)
        if dmg < 75:
            mb.box(0.11, 1.02, 0.055, x=cx - cotW / 2 + 0.40, y=cy + 1.92, z=cz + fz, mat=beam_mat, rot=(0, 0, -0.58), bevel=0.01)
            mb.box(0.11, 1.02, 0.055, x=cx + cotW / 2 - 0.40, y=cy + 1.92, z=cz + fz, mat=beam_mat, rot=(0, 0, 0.58), bevel=0.01)
    for sx in (-cotW / 2 - 0.025, cotW / 2 + 0.025):
        for sz in (-cotD / 2 + 0.07, 0, cotD / 2 - 0.07):
            mb.box(0.07, body_h, 0.15, x=cx + sx, y=cy + body_h / 2, z=cz + sz, mat=beam_mat, bevel=0.014)
        for fy in (0.42, 1.32, body_h - 0.08):
            mb.box(0.07, 0.14, cotD + 0.04, x=cx + sx, y=cy + fy, z=cz, mat=beam_mat, bevel=0.014)

    # Sculpted masonry cracks & organic cannonball breaches on cottage walls!
    if dmg == 25:
        wall_crack(cx + 0.20, cy + 1.15, cz + cotD / 2 + 0.01, 0.0, scale=1.1, branches=4)
        wall_crack(cx - cotW / 2 - 0.01, cy + 1.25, cz + 0.10, -math.pi / 2, scale=1.2, branches=4)
        cannon_breach(cx + cotW / 2 + 0.01, cy + 1.15, cz + 0.15, math.pi / 2, rad=0.28, fiery=False)
    elif dmg == 50:
        cannon_breach(cx + 0.18, cy + 1.18, cz + cotD / 2 + 0.01, 0.0, rad=0.40, fiery=False)
        cannon_breach(cx + cotW / 2 + 0.01, cy + 1.22, cz + 0.15, math.pi / 2, rad=0.44, fiery=True)
        cannon_breach(cx - cotW / 2 - 0.01, cy + 1.25, cz + 0.10, -math.pi / 2, rad=0.38, fiery=False)
        wall_crack(cx - 0.35, cy + 1.85, cz - cotD / 2 - 0.01, math.pi, scale=1.3, branches=4)
    else:
        cannon_breach(cx + 0.10, cy + 1.15, cz + cotD / 2 + 0.01, 0.0, rad=0.52, fiery=True)
        cannon_breach(cx + cotW / 2 + 0.01, cy + 1.18, cz + 0.18, math.pi / 2, rad=0.54, fiery=True)
        cannon_breach(cx - cotW / 2 - 0.01, cy + 1.20, cz + 0.05, -math.pi / 2, rad=0.50, fiery=True)
        cannon_breach(cx - 0.15, cy + 1.22, cz - cotD / 2 - 0.01, math.pi, rad=0.48, fiery=True)

    # Steep terracotta roof with overlapping shingle courses, slipped tiles & exposed trusses!
    slope_ang = math.atan2(roofH, (cotW + 0.56) / 2.0)
    if dmg == 25:
        mb.prism_roof(cotW + 0.56, roofH, cotD + 0.54, x=cx, y=cy + cotH, z=cz, mat="terra")
        for s in (-1, 1):
            for si in range(6):
                t = si / 6.0
                sx2 = s * ((cotW + 0.56) / 2.0) * (1.0 - t)
                sy2 = cotH + roofH * t + 0.04
                if s == 1 and si in (2, 3):
                    # Split shingle course around an impact hole with exposed dark rafters & slipped tiles!
                    mb.box(0.34, 0.06, 0.85, x=cx + sx2, y=cy + sy2, z=cz - 0.98, mat="terra_dark", rot=(0, 0, -s * slope_ang), bevel=0.015)
                    mb.box(0.34, 0.06, 0.80, x=cx + sx2, y=cy + sy2, z=cz + 1.00, mat="terra_light", rot=(0, 0, -s * slope_ang), bevel=0.015)
                    mb.box(0.30, 0.06, 0.42, x=cx + sx2 + 0.05, y=cy + sy2 + 0.05, z=cz + 0.48, mat="terra_dark", rot=(0.18, 0.25, -s * slope_ang + 0.12), bevel=0.015)
                    mb.ico(0.32, 1, x=cx + sx2 - 0.04, y=cy + sy2 - 0.04, z=cz + 0.05, mat="scorch_dark", scale=(0.9, 0.45, 1.3))
                    mb.strut((cx + sx2 - 0.22, cy + sy2 - 0.02, cz - 0.42), (cx + sx2 + 0.24, cy + sy2 - 0.02, cz - 0.15), 0.045, 0.035, segs=6, mat="charred_wood")
                    mb.strut((cx + sx2 - 0.22, cy + sy2 - 0.02, cz + 0.36), (cx + sx2 + 0.22, cy + sy2 - 0.02, cz + 0.18), 0.045, 0.035, segs=6, mat="timber_dark")
                else:
                    mb.box(0.34, 0.06, cotD + 0.48, x=cx + sx2, y=cy + sy2, z=cz,
                           mat="terra_dark" if si % 2 else "terra_light", rot=(0, 0, -s * slope_ang), bevel=0.015)
        mb.box(0.18, 0.14, cotD + 0.62, x=cx, y=cy + cotH + roofH + 0.04, z=cz, mat=beam_dark, bevel=0.02)
        for fz in (cotD / 2 + 0.30, -cotD / 2 - 0.30):
            mb.cyl(0.03, 0.045, 0.38, segs=8, x=cx, y=cy + cotH + roofH + 0.24, z=cz + fz, mat="gold")
            mb.sphere(0.10, 10, 8, x=cx, y=cy + cotH + roofH + 0.18, z=cz + fz, mat="gold")
    elif dmg == 50:
        # Rear 58% of roof intact with layered shingle courses; front 42% blown open exposing timber roof trusses & slipped tiles!
        mb.prism_roof(cotW + 0.56, roofH, cotD * 0.58, x=cx, y=cy + cotH, z=cz - cotD * 0.24, mat="terra_dark")
        for s in (-1, 1):
            for si in range(6):
                t = si / 6.0
                sx2 = s * ((cotW + 0.56) / 2.0) * (1.0 - t)
                sy2 = cotH + roofH * t + 0.04
                mb.box(0.34, 0.06, cotD * 0.56, x=cx + sx2, y=cy + sy2, z=cz - cotD * 0.24,
                       mat="terra_dark" if si % 2 else "terra", rot=(0, 0, -s * slope_ang), bevel=0.015)
        # Exposed charred ridge purlin + broken roof rafters + clinging loose shingles on front half
        mb.box(0.18, 0.14, cotD * 0.72, x=cx, y=cy + cotH + roofH + 0.04, z=cz - 0.32, mat="charred_wood", bevel=0.02)
        mb.box(cotW * 0.92, 0.12, cotD * 0.44, x=cx, y=cy + cotH + 0.02, z=cz + cotD * 0.26, mat="scorch_dark", bevel=0.02)
        for rz_off in (0.18, 0.62, 1.05):
            mb.strut((cx - 1.15, cy + cotH, cz + rz_off), (cx - 0.04, cy + cotH + roofH * (0.95 if rz_off < 0.7 else 0.72), cz + rz_off), 0.065, 0.045, segs=6, mat="charred_wood")
            mb.strut((cx + 1.15, cy + cotH, cz + rz_off), (cx + 0.12, cy + cotH + roofH * (0.85 if rz_off < 0.7 else 0.55), cz + rz_off), 0.065, 0.045, segs=6, mat="timber_dark")
        # Slipped crooked terracotta shingles clinging near front eave
        for k_s in range(4):
            mb.box(0.42, 0.06, 0.54, x=cx + (0.85 if k_s % 2 else -0.85), y=cy + cotH + 0.22 + k_s * 0.05, z=cz + 0.25 + k_s * 0.26,
                   mat="terra_dark", rot=(rng.uniform(-0.2, 0.2), rng.uniform(-0.25, 0.25), (-slope_ang if k_s % 2 else slope_ang) + 0.15), bevel=0.012)
        mb.cyl(0.03, 0.045, 0.38, segs=8, x=cx, y=cy + cotH + roofH + 0.24, z=cz - cotD / 2 - 0.30, mat=brass_m)
    else:
        # 75%: dramatic blown-open skeletal roof framing, jagged broken trusses, clinging scorched eaves, glowing interior blaze!
        mb.box(cotW * 0.92, 0.16, cotD * 0.92, x=cx, y=cy + body_h - 0.02, z=cz, mat="scorch_dark", bevel=0.02)
        for fi_e in range(5):
            mb.ico(rng.uniform(0.32, 0.52), 1, x=cx + rng.uniform(-0.55, 0.55), y=cy + body_h + 0.14, z=cz + rng.uniform(-0.75, 0.75),
                   mat="ember_glow", scale=(1.2, 0.55, 1.1))
        for rz_off in (-1.05, -0.52, 0.02, 0.56, 1.06):
            lh = rng.uniform(0.65, 1.15)
            rh = rng.uniform(0.55, 1.05)
            mb.strut((cx - 1.12, cy + body_h - 0.02, cz + rz_off), (cx - rng.uniform(0.05, 0.35), cy + body_h + lh, cz + rz_off + rng.uniform(-0.08, 0.08)), 0.075, 0.045, segs=6, mat="charred_wood")
            mb.strut((cx + 1.12, cy + body_h - 0.02, cz + rz_off), (cx + rng.uniform(0.05, 0.42), cy + body_h + rh, cz + rz_off + rng.uniform(-0.08, 0.08)), 0.075, 0.045, segs=6, mat="charred_wood")
        # Clinging shattered terracotta eave strips along lower edges
        for s in (-1, 1):
            for zi_s in (-0.75, 0.45):
                mb.box(0.45, 0.06, 0.72, x=cx + s * 0.98, y=cy + body_h + 0.12, z=cz + zi_s,
                       mat="terra_dark", rot=(rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), -s * slope_ang), bevel=0.015)

    # Gothic rose windows (intact at 25%, cracked/half-shattered at 50%, charred open timber wheel at 75%!)
    for gz, gry in ((cotD / 2 + 0.30, 0.0), (-cotD / 2 - 0.30, math.pi)):
        if dmg == 75 and gz > 0:
            continue
        r_rad = 0.44 if gz > 0 else 0.38
        ry_rose = cy + (cotH if dmg < 75 else body_h) + 0.48
        mb.torus(r_rad, 0.075, 24, 10, x=cx, y=ry_rose, z=cz + gz, mat=beam_dark, rot=(math.pi / 2, gry, 0))
        mb.torus(r_rad * 0.96, 0.03, 24, 8, x=cx, y=ry_rose, z=cz + gz + (0.03 if gz > 0 else -0.03), mat=brass_m, rot=(math.pi / 2, gry, 0))
        mb.cyl(r_rad, r_rad, 0.04, segs=22, x=cx, y=ry_rose, z=cz + gz, mat="ember_glow" if dmg == 75 else ("scorch_dark" if dmg == 50 else "window"), rot=(math.pi / 2, gry, 0))
        for ri in range(4):
            if dmg >= 50 and ri == 2:
                continue
            mb.box(0.045, r_rad * 1.92, 0.05, x=cx, y=ry_rose, z=cz + gz + (0.03 if gz > 0 else -0.03),
                   mat=beam_dark, rot=(0, gry, ri * math.pi / 4), bevel=0.005)
        mb.sphere(0.085, 10, 8, x=cx, y=ry_rose, z=cz + gz + (0.06 if gz > 0 else -0.06), mat=brass_m)

    # Arched cottage doors (front + rear — cracked/ajar at 50%, hanging off hinge at 75%!)
    for dx, dz, ry in ((0, cotD / 2 + 0.04, 0.0), (0.45, -cotD / 2 - 0.04, math.pi)):
        sgn = 1 if ry == 0 else -1
        mb.box(0.76, 1.36, 0.10, x=cx + dx, y=cy + 0.68, z=cz + dz, mat=beam_mat, rot=(0, ry, 0), bevel=0.02)
        d_ajar = 0.0 if dmg == 25 else (0.18 if dmg == 50 else 0.34)
        mb.box(0.58, 1.22, 0.10, x=cx + dx + d_ajar * 0.25, y=cy + 0.61, z=cz + dz + sgn * (0.02 + d_ajar * 0.18),
               mat="charred_wood" if dmg == 75 else teal_m, rot=(0, ry + d_ajar, 0.08 if dmg == 75 else 0), bevel=0.015)
        mb.cyl(0.28, 0.28, 0.06, segs=16, x=cx + dx + d_ajar * 0.25, y=cy + 1.18, z=cz + dz + sgn * (0.04 + d_ajar * 0.18), mat=teal_m, rot=(math.pi / 2, ry + d_ajar, 0))
        mb.cyl(0.16, 0.16, 0.08, segs=14, x=cx + dx + d_ajar * 0.25, y=cy + 1.18, z=cz + dz + sgn * (0.055 + d_ajar * 0.18), mat="scorch_dark" if dmg >= 50 else "window", rot=(math.pi / 2, ry + d_ajar, 0))
        mb.sphere(0.055, 8, 6, x=cx + dx + sgn * 0.19, y=cy + 0.62, z=cz + dz + sgn * 0.09, mat=brass_m)
        mb.box(0.88, 0.14, 0.36, x=cx + dx, y=cy + 0.05, z=cz + dz + sgn * 0.20, mat="stone_plinth", rot=(0, ry, 0), bevel=0.02)

    # All 6 cottage windows (with shutters, mullions, flower boxes & battle wear!)
    window_unit(cx - 0.62, cy + 1.78, cz + cotD / 2 + 0.03, 0, 0.50, 0.66, True)
    window_unit(cx + 0.62, cy + 1.78, cz + cotD / 2 + 0.03, 0, 0.50, 0.66, True)
    window_unit(cx - 0.55, cy + 1.70, cz - cotD / 2 - 0.03, math.pi, 0.50, 0.66, True)
    window_unit(cx - cotW / 2 - 0.03, cy + 1.78, cz + 0.55, -math.pi / 2, 0.50, 0.66, True)
    window_unit(cx - cotW / 2 - 0.03, cy + 0.78, cz - 0.55, -math.pi / 2, 0.44, 0.56, False)
    window_unit(cx + cotW / 2 + 0.03, cy + 1.78, cz + 0.85, math.pi / 2, 0.50, 0.66, False)

    # Tall brass-banded chimney (tilted/cracked progressively!)
    chx, chz = cx - 0.63, cz - 0.38
    ch_h = 1.92 if dmg == 25 else (1.58 if dmg == 50 else 1.05)
    ch_tilt = 0.05 if dmg == 25 else (0.16 if dmg == 50 else 0.26)
    mb.cyl(0.22, 0.29, ch_h, segs=10, x=chx, y=cy + body_h + ch_h * 0.48, z=chz, mat=hull_m, rot=(ch_tilt, 0, ch_tilt), bevel=0.02)
    for by_c in (0.45, 1.05):
        if by_c < ch_h:
            mb.torus(0.28, 0.05, 14, 8, x=chx, y=cy + body_h + by_c, z=chz, mat=brass_m, rot=(ch_tilt, 0, ch_tilt))
    if dmg < 75:
        mb.cyl(0.35, 0.25, 0.22, segs=10, x=chx + ch_tilt * 0.8, y=cy + body_h + ch_h + 0.02, z=chz, mat="iron", rot=(ch_tilt, 0, ch_tilt), bevel=0.02)

    # ----- CLOCK TOWER (Right-Rear — FULL CORBELS, BRACES, WINDOWS & CLOCKS!) -----
    tx, ty, tz = 0.92, DECK_Y + 0.10, -0.85
    towW = 1.32
    towH = 4.18 if dmg < 75 else 3.72
    mb.box(towW + 0.24, 0.44, towW + 0.24, x=tx, y=ty + 0.22, z=tz, mat="stone_plinth", bevel=0.04)
    mb.box(towW, towH, towW, x=tx, y=ty + towH / 2, z=tz, mat=wall_mat, bevel=0.03)
    # Corbelled belfry crown & corbel brackets
    mb.box(towW + 0.22, 0.28, towW + 0.22, x=tx, y=ty + towH - 0.04, z=tz, mat=beam_dark, bevel=0.03)
    for ox in (-0.52, 0.0, 0.52):
        for s in (-1, 1):
            if dmg == 75 and ox == 0.0 and s == 1:
                continue
            mb.box(0.14, 0.24, 0.22, x=tx + ox, y=ty + towH - 0.24, z=tz + s * (towW / 2 + 0.08), mat=beam_mat, bevel=0.015)
            mb.box(0.22, 0.24, 0.14, x=tx + s * (towW / 2 + 0.08), y=ty + towH - 0.24, z=tz + ox, mat=beam_mat, bevel=0.015)
    # Full timber framing + diagonal braces on all 4 clock-tower faces
    for ry in (0, math.pi / 2, math.pi, -math.pi / 2):
        ca, sa = math.cos(ry), math.sin(ry)
        def tloc(lx, ly, lz):
            return (tx + lx * ca + lz * sa, ty + ly, tz - lx * sa + lz * ca)
        for fx in (-towW / 2 + 0.07, towW / 2 - 0.07):
            mb.box(0.14, towH, 0.07, *tloc(fx, towH / 2, towW / 2 + 0.02), mat=beam_mat, rot=(0, ry, 0), bevel=0.012)
        for fy in (0.50, 1.55, 2.60, towH - 0.34):
            if fy < towH:
                mb.box(towW + 0.04, 0.13, 0.07, *tloc(0, fy, towW / 2 + 0.02), mat=beam_mat, rot=(0, ry, 0), bevel=0.012)
        mb.box(0.11, 1.0, 0.055, *tloc(-towW / 2 + 0.36, 1.02, towW / 2 + 0.02), mat=beam_mat, rot=(0, ry, 0.56), bevel=0.01)
        mb.box(0.11, 1.0, 0.055, *tloc(towW / 2 - 0.36, 2.08, towW / 2 + 0.02), mat=beam_mat, rot=(0, ry, -0.56), bevel=0.01)

    # Sculpted cracks & cannonball breaches on clock tower walls
    if dmg == 25:
        wall_crack(tx + 0.12, ty + 2.45, tz + towW / 2 + 0.01, 0.0, scale=1.0, branches=3)
        wall_crack(tx + towW / 2 + 0.01, ty + 2.65, tz + 0.05, math.pi / 2, scale=1.1, branches=4)
    elif dmg == 50:
        cannon_breach(tx + 0.10, ty + 2.52, tz + towW / 2 + 0.01, 0.0, rad=0.34, fiery=False)
        cannon_breach(tx + towW / 2 + 0.01, ty + 2.80, tz - 0.08, math.pi / 2, rad=0.36, fiery=False)
    else:
        cannon_breach(tx + 0.08, ty + 2.55, tz + towW / 2 + 0.01, 0.0, rad=0.44, fiery=True)
        cannon_breach(tx + towW / 2 + 0.01, ty + 2.65, tz - 0.05, math.pi / 2, rad=0.44, fiery=True)
        cannon_breach(tx - 0.05, ty + 2.35, tz - towW / 2 - 0.01, math.pi, rad=0.42, fiery=True)

    # All 3 Clock Faces + all 5 Tower Windows
    if dmg < 75:
        clock_bezel(tx, ty + 3.35, tz + towW / 2 + 0.06, 0, 0.46)
        clock_bezel(tx - towW / 2 - 0.06, ty + 3.35, tz, -math.pi / 2, 0.46)
        clock_bezel(tx, ty + 3.35, tz - towW / 2 - 0.06, math.pi, 0.46)
    else:
        # 75%: blown-out clock openings with twisted half-bezel & glowing furnace inside!
        for ry_c in (0, -math.pi / 2, math.pi):
            ca, sa = math.cos(ry_c), math.sin(ry_c)
            ox, oz = (towW / 2 + 0.05) * sa, (towW / 2 + 0.05) * ca
            mb.torus(0.45, 0.065, 20, 8, x=tx + ox, y=ty + 3.05, z=tz + oz, mat="rust_dark", rot=(math.pi / 2 + 0.15, ry_c, 0.25))
            mb.cyl(0.42, 0.42, 0.04, 16, x=tx + ox, y=ty + 3.05, z=tz + oz, mat="ember_glow" if ry_c == 0 else "scorch_dark", rot=(math.pi / 2, ry_c, 0))

    window_unit(tx, ty + 2.05, tz + towW / 2 + 0.03, 0, 0.42, 0.56, True)
    window_unit(tx - towW / 2 - 0.03, ty + 2.05, tz, -math.pi / 2, 0.42, 0.56, True)
    window_unit(tx, ty + 2.05, tz - towW / 2 - 0.03, math.pi, 0.42, 0.56, True)
    window_unit(tx, ty + 0.95, tz - towW / 2 - 0.03, math.pi, 0.46, 0.62, False)
    window_unit(tx + towW / 2 + 0.03, ty + 1.00, tz, math.pi / 2, 0.42, 0.56, False)

    # Steep octagonal teal-slate spire WITH ALL LAYERED BANDS (progressively tilted / cracked / sheared!)
    spire_y = ty + towH + 0.06
    spire_h = 2.42
    if dmg == 25:
        mb.cyl(0.86, 1.24, 0.42, segs=8, x=tx, y=spire_y + 0.21, z=tz, mat="spire_dark", rot=(0.03, math.pi / 8, -0.04))
        mb.cone(0.96, spire_h - 0.18, segs=8, x=tx + 0.04, y=spire_y + 0.32 + (spire_h - 0.18) / 2, z=tz, mat="spire", rot=(0.03, math.pi / 8, -0.05))
        for ri in range(4):
            rt = ri / 4.0
            ring_r = 1.04 * (1.0 - (0.20 + rt * spire_h * 0.78) / spire_h) + 0.04
            mb.cyl(ring_r, ring_r + 0.04, 0.13, segs=8, x=tx + rt * 0.08, y=spire_y + 0.24 + rt * spire_h * 0.76, z=tz,
                   mat="scorch_dark" if ri == 1 else ("spire_dark" if ri % 2 else "teal"), rot=(0.03, math.pi / 8, -0.05))
        mb.cyl(0.035, 0.055, 0.72, segs=8, x=tx + 0.12, y=spire_y + spire_h + 0.32, z=tz, mat="gold", rot=(0.04, 0, -0.08))
        mb.sphere(0.15, 12, 8, x=tx + 0.11, y=spire_y + spire_h + 0.13, z=tz, mat="gold")
        mb.torus(0.22, 0.03, 18, 6, x=tx + 0.11, y=spire_y + spire_h + 0.13, z=tz, mat="brass")
    elif dmg == 50:
        # Cracked & leaning 14 deg with striped bands, fractured notch & bent gold finial!
        mb.cyl(0.86, 1.24, 0.42, segs=8, x=tx, y=spire_y + 0.21, z=tz, mat="spire_dark", rot=(0.08, math.pi / 8, -0.14))
        mb.cone(0.94, spire_h - 0.35, segs=8, x=tx + 0.16, y=spire_y + 1.22, z=tz + 0.06, mat="spire", rot=(0.12, math.pi / 8, -0.22))
        for ri in range(3):
            rt = ri / 4.0
            ring_r = 1.04 * (1.0 - (0.20 + rt * spire_h * 0.78) / spire_h) + 0.04
            mb.cyl(ring_r, ring_r + 0.04, 0.13, segs=8, x=tx + 0.06 + rt * 0.28, y=spire_y + 0.26 + rt * spire_h * 0.68, z=tz + rt * 0.10,
                   mat="scorch_dark" if ri == 1 else ("spire_dark" if ri % 2 else "teal"), rot=(0.12, math.pi / 8, -0.22))
        # Jagged exposed timber ribs peeking through spire fracture
        mb.strut((tx - 0.45, spire_y + 0.45, tz + 0.45), (tx + 0.25, spire_y + 1.35, tz + 0.25), 0.055, 0.035, segs=6, mat="charred_wood")
        mb.cyl(0.035, 0.055, 0.62, segs=8, x=tx + 0.42, y=spire_y + spire_h - 0.02, z=tz + 0.16, mat="brass", rot=(0.22, 0, -0.35))
        mb.sphere(0.14, 10, 8, x=tx + 0.38, y=spire_y + spire_h - 0.18, z=tz + 0.14, mat="rust")
    else:
        # 75%: Sheared-off jagged spire skirt with clinging blue slate shards, exposed charred rafters & glowing core!
        mb.cyl(0.84, 1.24, 0.48, segs=8, x=tx, y=spire_y + 0.22, z=tz, mat="spire_dark", rot=(0.08, math.pi / 8, -0.14))
        mb.cyl(0.92, 0.96, 0.14, segs=8, x=tx + 0.04, y=spire_y + 0.46, z=tz, mat="teal", rot=(0.12, math.pi / 8, -0.18))
        mb.ico(0.45, 1, x=tx, y=spire_y + 0.42, z=tz, mat="ember_glow", scale=(1.0, 0.55, 1.0))
        # Jagged sheared spire slate shards + protruding charred spire rafters
        for si_s in range(5):
            sa_s = si_s * (math.pi * 2 / 5) + 0.3
            mb.strut((tx + math.cos(sa_s) * 0.72, spire_y + 0.25, tz + math.sin(sa_s) * 0.72),
                     (tx + math.cos(sa_s) * 0.18, spire_y + rng.uniform(1.05, 1.55), tz + math.sin(sa_s) * 0.18),
                     0.065, 0.035, segs=6, mat="charred_wood")
            if si_s % 2 == 0:
                mb.box(0.48, 0.68, 0.08, x=tx + math.cos(sa_s) * 0.64, y=spire_y + 0.68, z=tz + math.sin(sa_s) * 0.64,
                       mat="spire", rot=(0.25, -sa_s, 0.22), bevel=0.012)

    # Windmill tripod struts (preserved)
    hub = (-1.55, DECK_Y + 3.15, -1.35)
    for pt in ((-1.15, DECK_Y + 0.12, -1.90), (0.55, DECK_Y + 2.55, -1.52), (-0.95, DECK_Y + 2.35, -0.72)):
        mb.strut(pt, hub, 0.075, 0.06, segs=8, mat=beam_mat)
    mb.sphere(0.18, 12, 8, x=hub[0], y=hub[1], z=hub[2], mat=brass_m)

    # Climbing ivy vines (lush at 25%, wilting/charred at 50%)
    if dmg < 75:
        def vine(vx, vy0, vz, height, lean):
            steps = max(4, int(height / 0.28))
            for i in range(steps + 1):
                if dmg == 50 and i % 3 == 0:
                    continue
                t = i / steps
                lmat = "charred_wood" if (dmg == 50 and i % 2 == 0) else ("leaf" if i % 2 else "leaf_dark")
                mb.ico(0.13 - t * 0.035, 1,
                       x=vx + math.sin(i * 1.7) * 0.09 + lean * t,
                       y=vy0 + t * height, z=vz, mat=lmat, scale=(1, 0.85, 1))
                if dmg == 25 and i % 3 == 1:
                    mb.ico(0.055, 1, x=vx + 0.12, y=vy0 + t * height, z=vz + 0.08, mat="flower_pink")
        vine(cx - cotW / 2 + 0.05, cy + 0.15, cz + cotD / 2 + 0.10, 2.2, 0.15)
        vine(cx + cotW / 2 - 0.05, cy + 0.15, cz + cotD / 2 + 0.10, 1.7, -0.12)
        vine(tx - towW / 2 - 0.08, ty + 0.20, tz - towW / 2 + 0.15, 2.6, 0.0)

    mb.finalize()


def generate_castle_damage():
    clear_scene()
    pal = build_palette()
    build_damaged_castle_variant("castle_dmg_25", pal, 25)
    build_damaged_castle_variant("castle_dmg_50", pal, 50)
    build_damaged_castle_variant("castle_dmg_75", pal, 75)
    export_glb("castle_damage.glb")


# =====================================================================
# 2. CASTLE WINDMILL WHEEL (Centered at origin, spins on Z)
# =====================================================================
def generate_castle_windmill():
    clear_scene()
    pal = build_palette()
    mb = MeshBuilder("castle_windmill", pal)
    # Hub facing +Z (after mount rotation)
    mb.cyl(0.22, 0.28, 0.42, segs=12, x=0, y=0, z=0.06, mat="rust", rot=(math.pi / 2, 0, 0), bevel=0.03)
    mb.torus(0.25, 0.04, 18, 8, x=0, y=0, z=0.22, mat="brass", rot=(math.pi / 2, 0, 0))
    mb.sphere(0.14, 12, 8, x=0, y=0, z=0.30, mat="gold")
    for i in range(4):
        ang = i * math.pi / 2.0 + 0.35
        ca, sa = math.cos(ang), math.sin(ang)
        def loc(lx, ly, lz):
            return (lx * ca - ly * sa, lx * sa + ly * ca, lz)
        # Tapered timber spar
        mb.box(0.11, 1.65, 0.11, *loc(0, 0.84, 0), mat="timber", rot=(0, 0, ang), bevel=0.015)
        # Sail lattice ribs & canvas cloth panel (angled slightly like real windmill blades!)
        for ly in (0.38, 0.72, 1.06, 1.40, 1.64):
            mb.box(0.58, 0.045, 0.045, *loc(0.28, ly, 0.02), mat="timber_dark", rot=(0, 0.14, ang), bevel=0.008)
        for lx in (0.04, 0.28, 0.54):
            mb.box(0.045, 1.28, 0.045, *loc(lx, 1.00, 0.02), mat="timber_dark", rot=(0, 0.14, ang), bevel=0.008)
        # Cream canvas sail & crimson striped tip
        mb.box(0.50, 0.92, 0.025, *loc(0.29, 0.88, -0.01), mat="canvas", rot=(0, 0.14, ang), bevel=0.005)
        mb.box(0.52, 0.16, 0.03, *loc(0.29, 1.46, -0.01), mat="crimson", rot=(0, 0.14, ang), bevel=0.005)
        mb.box(0.52, 0.14, 0.03, *loc(0.29, 1.60, -0.01), mat="canvas", rot=(0, 0.14, ang), bevel=0.005)
    mb.finalize()
    export_glb("castle_windmill.glb")


# =====================================================================
# 3. CASTLE MECHANICAL LEG PARTS (Multi-object GLB for 2-bone IK)
# =====================================================================
def generate_castle_legs():
    clear_scene()
    pal = build_palette()

    # 3a. hip_gear (axle along X)
    m_hip = MeshBuilder("hip_gear", pal)
    m_hip.gear(0.45, 0.22, teeth=12, tooth_depth=0.14, mat="teal", hub_mat="gold", rot=(0, 0, math.pi / 2))
    m_hip.torus(0.32, 0.045, 20, 8, mat="brass", rot=(0, 0, math.pi / 2))
    m_hip.finalize()

    # 3b. leg_upper (unit length along Y [-0.5..+0.5])
    m_up = MeshBuilder("leg_upper", pal)
    m_up.cyl(0.29, 0.21, 1.0, segs=12, mat="rust", bevel=0.02)
    m_up.cyl(0.34, 0.34, 0.10, segs=12, y=0.38, mat="brass", bevel=0.015)
    m_up.cyl(0.27, 0.27, 0.10, segs=12, y=-0.38, mat="gold", bevel=0.015)
    # Armored shin plate & hydraulic ribbing
    m_up.box(0.20, 0.72, 0.48, x=0, y=0, z=0.10, mat="rust_dark", bevel=0.03)
    m_up.box(0.26, 0.62, 0.08, x=0, y=0, z=0.32, mat="brass", bevel=0.015)
    m_up.finalize()

    # 3c. leg_lower (unit length along Y [-0.5..+0.5])
    m_lo = MeshBuilder("leg_lower", pal)
    m_lo.cyl(0.19, 0.14, 1.0, segs=12, mat="dark_teal", bevel=0.015)
    for ry in (-0.32, 0.0, 0.32):
        m_lo.torus(0.19, 0.032, 16, 8, y=ry, mat="brass")
    m_lo.cyl(0.23, 0.23, 0.12, segs=12, y=-0.38, mat="gold", bevel=0.015)
    m_lo.finalize()

    # 3d. knee_joint
    m_kn = MeshBuilder("knee_joint", pal)
    m_kn.cyl(0.28, 0.28, 0.36, segs=14, mat="brass", rot=(0, 0, math.pi / 2), bevel=0.03)
    m_kn.cyl(0.18, 0.18, 0.44, segs=10, mat="gold", rot=(0, 0, math.pi / 2), bevel=0.02)
    m_kn.torus(0.26, 0.045, 18, 8, mat="steel_dark", rot=(0, 0, math.pi / 2))
    m_kn.finalize()

    # 3e. foot_pad (sole at y=0, ankle around y=0.42)
    m_ft = MeshBuilder("foot_pad", pal)
    m_ft.cyl(1.0, 1.08, 0.16, segs=18, y=0.08, mat="dark_teal", scale=(0.48, 1, 0.68), bevel=0.025)
    m_ft.cyl(1.0, 1.0, 0.09, segs=18, y=0.18, mat="teal", scale=(0.38, 1, 0.54), bevel=0.015)
    # 3 Armored mechanical toe plates
    for tx, tz, ry in ((-0.26, 0.54, 0.32), (0.0, 0.62, 0.0), (0.26, 0.54, -0.32)):
        m_ft.box(0.20, 0.14, 0.28, x=tx, y=0.07, z=tz, mat="brass", rot=(0.15, ry, 0), bevel=0.02)
    # Heel spur + ankle actuator + gold ring
    m_ft.box(0.24, 0.14, 0.24, x=0, y=0.07, z=-0.56, mat="steel_dark", bevel=0.02)
    m_ft.cyl(0.18, 0.22, 0.32, segs=10, x=0, y=0.30, z=-0.05, mat="rust_dark", bevel=0.02)
    m_ft.torus(0.21, 0.055, 18, 8, x=0, y=0.41, z=-0.05, mat="gold")
    m_ft.finalize()

    export_glb("castle_legs.glb")


# =====================================================================
# 4. CASTLE WEAPONS (Turret, Machine Gun, Gatling, Rocket Pods, Guided)
# =====================================================================
def generate_weapons():
    clear_scene()
    pal = build_palette()

    # 4a. turret_twin (mounted on gunPitch, pointing +Z)
    mb = MeshBuilder("turret_twin", pal)
    # Armored cupola dome + cheek plates
    mb.sphere(0.54, 16, 12, x=0, y=0.08, z=-0.08, mat="teal", scale=(1.0, 0.78, 1.18), smooth=False)
    mb.torus(0.52, 0.05, 20, 8, x=0, y=-0.06, z=-0.08, mat="brass")
    mb.box(0.76, 0.36, 0.88, x=0, y=0.16, z=0.18, mat="steel", bevel=0.03)
    mb.box(0.82, 0.14, 0.64, x=0, y=0.32, z=0.12, mat="steel_dark", bevel=0.02)
    # Twin fluted barrels with brass muzzle brakes
    for bx in (-0.19, 0.19):
        mb.cyl(0.085, 0.115, 1.54, segs=12, x=bx, y=0.24, z=0.96, mat="steel_dark", rot=(math.pi / 2, 0, 0), bevel=0.012)
        mb.cyl(0.135, 0.135, 0.32, segs=12, x=bx, y=0.24, z=1.56, mat="brass", rot=(math.pi / 2, 0, 0), bevel=0.015)
        mb.torus(0.125, 0.025, 14, 6, x=bx, y=0.24, z=0.72, mat="brass", rot=(math.pi / 2, 0, 0))
        mb.cyl(0.065, 0.065, 0.12, segs=10, x=bx, y=0.24, z=1.74, mat="iron", rot=(math.pi / 2, 0, 0))
    # Side ammo crate & brass iron sight
    mb.box(0.32, 0.44, 0.62, x=-0.54, y=-0.02, z=-0.25, mat="rust", bevel=0.025)
    mb.box(0.34, 0.08, 0.64, x=-0.54, y=0.18, z=-0.25, mat="brass", bevel=0.01)
    mb.box(0.36, 0.10, 0.12, x=0, y=0.58, z=0.25, mat="brass", bevel=0.015)
    mb.cone(0.09, 0.30, segs=8, x=0, y=0.78, z=0.25, mat="crimson")
    mb.finalize()

    # 4b. turret_machine (added to machineGunGroup)
    mg = MeshBuilder("turret_machine", pal)
    mg.cyl(0.075, 0.10, 2.04, segs=12, x=0, y=0.24, z=1.14, mat="steel_dark", rot=(math.pi / 2, 0, 0))
    mg.cyl(0.15, 0.15, 0.42, segs=14, x=0, y=0.24, z=1.94, mat="brass", rot=(math.pi / 2, 0, 0), bevel=0.018)
    # Perforated heat shroud
    mg.box(0.88, 0.22, 0.94, x=0, y=0.44, z=0.56, mat="rust", bevel=0.025)
    for hx in (-0.30, 0.0, 0.30):
        mg.cyl(0.06, 0.06, 0.08, segs=10, x=hx, y=0.56, z=0.56, mat="steel_dark")
    # Dual brass saddle drums + curved ammo belt
    for dx in (-0.68, 0.68):
        mg.cyl(0.36, 0.36, 0.26, segs=18, x=dx, y=-0.08, z=-0.18, mat="brass", rot=(0, 0, math.pi / 2), bevel=0.03)
        mg.cyl(0.14, 0.14, 0.32, segs=12, x=dx, y=-0.08, z=-0.18, mat="steel_dark", rot=(0, 0, math.pi / 2))
        for bi in range(6):
            bt = bi / 5.0
            mg.box(0.09, 0.16, 0.09, x=dx * (1 - bt * 0.72), y=-0.02 + bt * 0.30, z=-0.18 + bt * 0.34,
                   mat="gold", rot=(0, 0, -0.5 * (1 - bt) if dx > 0 else 0.5 * (1 - bt)), bevel=0.01)
    mg.box(0.52, 0.36, 0.64, x=0, y=-0.18, z=-0.42, mat="steel", bevel=0.03)
    mg.finalize()

    # 4c. turret_gatling_body & turret_gatling_rotor
    gb = MeshBuilder("turret_gatling_body", pal)
    gb.cyl(0.44, 0.50, 0.88, segs=18, x=0, y=0.24, z=0.28, mat="steel", rot=(math.pi / 2, 0, 0), bevel=0.04)
    gb.cyl(0.52, 0.52, 0.20, segs=18, x=0, y=0.24, z=0.68, mat="brass", rot=(math.pi / 2, 0, 0), bevel=0.025)
    gb.box(0.64, 0.52, 0.72, x=0, y=-0.22, z=-0.30, mat="rust", bevel=0.03)
    gb.cyl(0.42, 0.42, 0.32, segs=18, x=-0.72, y=-0.12, z=-0.30, mat="brass", rot=(0, 0, math.pi / 2), bevel=0.03)
    gb.cyl(0.16, 0.16, 0.38, segs=12, x=-0.72, y=-0.12, z=-0.30, mat="steel_dark", rot=(0, 0, math.pi / 2))
    gb.finalize()

    gr = MeshBuilder("turret_gatling_rotor", pal)
    for gi in range(6):
        ga = gi / 6.0 * math.pi * 2.0
        bx, by = math.cos(ga) * 0.20, math.sin(ga) * 0.20
        gr.cyl(0.056, 0.072, 1.80, segs=10, x=bx, y=by, z=0.35, mat="steel_dark", rot=(math.pi / 2, 0, 0))
        gr.cyl(0.088, 0.088, 0.22, segs=10, x=bx, y=by, z=1.14, mat="brass", rot=(math.pi / 2, 0, 0), bevel=0.012)
    gr.cyl(0.095, 0.115, 1.84, segs=12, x=0, y=0, z=0.35, mat="steel", rot=(math.pi / 2, 0, 0))
    for rz2 in (-0.32, 0.55, 1.08):
        gr.torus(0.27, 0.052, 22, 8, x=0, y=0, z=rz2, mat="brass", rot=(math.pi / 2, 0, 0))
    gr.finalize()

    # 4d. rocket_pod (single triple pod)
    rp = MeshBuilder("rocket_pod", pal)
    rp.box(0.98, 0.32, 0.74, x=0, y=-0.28, z=-0.10, mat="steel", bevel=0.03)
    for tx, ty in ((-0.30, 0.05), (0.30, 0.05), (0.0, 0.48)):
        rp.cyl(0.21, 0.24, 1.68, segs=16, x=tx, y=ty, z=0.35, mat="rocket_hull", rot=(math.pi / 2, 0, 0), bevel=0.02)
        rp.torus(0.22, 0.048, 20, 8, x=tx, y=ty, z=1.18, mat="brass", rot=(math.pi / 2, 0, 0))
        rp.torus(0.24, 0.045, 20, 8, x=tx, y=ty, z=-0.42, mat="brass", rot=(math.pi / 2, 0, 0))
        rp.cone(0.15, 0.44, segs=12, x=tx, y=ty, z=1.14, mat="crimson", rot=(math.pi / 2, 0, 0))
        rp.box(0.055, 0.34, 0.32, x=tx, y=ty - 0.30, z=-0.38, mat="rust", bevel=0.01)
    rp.box(0.52, 0.56, 0.52, x=0, y=-0.05, z=-0.72, mat="rust", bevel=0.03)
    rp.finalize()

    # 4e. rocket_guided_dish
    gd = MeshBuilder("rocket_guided_dish", pal)
    gd.cyl(0.36, 0.10, 0.22, segs=16, x=0, y=0, z=0, mat="brass", rot=(-math.pi / 2.6, 0, 0), bevel=0.02)
    gd.torus(0.36, 0.035, 18, 6, x=0, y=0.05, z=0.09, mat="gold", rot=(-math.pi / 2.6, 0, 0))
    gd.sphere(0.09, 10, 8, x=0, y=0.14, z=0.22, mat="seeker")
    gd.finalize()

    export_glb("weapons.glb")


# =====================================================================
# 5. ENEMY CHECKPOST GATEHOUSE (Tall Twin-Tower Gate + Extended Curtain Walls, Width ~49, H ~11.2)
# =====================================================================
def generate_enemy_checkpost():
    clear_scene()
    pal = build_palette()
    mb = MeshBuilder("enemy_checkpost", pal)

    # Heavy beveled stone base platform across road & gatehouse
    mb.box(12.4, 0.56, 4.4, x=0, y=0.28, z=0, mat="theme_stone", bevel=0.06)

    # Twin tall fortified gatehouse towers at x = +/- 4.45
    for tx in (-4.45, 4.45):
        # Battered stone foundation + tall tower shaft + heavy corner buttresses
        mb.box(2.95, 1.05, 3.25, x=tx, y=0.72, z=0, mat="theme_stone_dark", bevel=0.06)
        mb.box(2.50, 6.10, 2.80, x=tx, y=3.75, z=0, mat="theme_stone", bevel=0.05)
        for bx in (-1.22, 1.22):
            for bz in (-1.36, 1.36):
                mb.box(0.42, 6.00, 0.42, x=tx + bx, y=3.70, z=bz, mat="theme_stone_dark", bevel=0.035)
        # Timber/stone stringcourses & cantilevered machicolation parapet deck
        for by in (1.75, 3.55, 5.35):
            mb.box(2.74, 0.26, 3.04, x=tx, y=by, z=0, mat="theme_main", bevel=0.025)
        mb.box(3.04, 0.44, 3.34, x=tx, y=6.88, z=0, mat="theme_main", bevel=0.04)
        # Crenellations around all 4 sides
        for ci in range(4):
            cx_m = tx - 1.08 + ci * 0.72
            mb.box(0.44, 0.68, 0.42, x=cx_m, y=7.42, z=-1.38, mat="theme_stone", bevel=0.03)
            mb.box(0.44, 0.68, 0.42, x=cx_m, y=7.42, z=1.38, mat="theme_stone", bevel=0.03)
        for ci in range(2):
            cz_m = -0.52 + ci * 1.04
            mb.box(0.42, 0.68, 0.44, x=tx - 1.24, y=7.42, z=cz_m, mat="theme_stone", bevel=0.03)
            mb.box(0.42, 0.68, 0.44, x=tx + 1.24, y=7.42, z=cz_m, mat="theme_stone", bevel=0.03)
        # Steep hipped roof + layered eave trim + gilded finial & war pennant
        mb.box(3.20, 0.18, 3.50, x=tx, y=7.66, z=0, mat="theme_main", bevel=0.025)
        mb.cone(2.36, 2.45, segs=4, x=tx, y=8.95, z=0, mat="theme_roof", rot=(0, math.pi / 4, 0))
        mb.sphere(0.24, 10, 8, x=tx, y=10.22, z=0, mat="gold")
        mb.cyl(0.04, 0.06, 1.35, segs=8, x=tx, y=10.82, z=0, mat="iron")
        mb.box(0.06, 0.48, 1.15, x=tx, y=11.15, z=-0.56, mat="theme_banner", bevel=0.01)
        # Glowing arrow-slit windows (2 stories) & long war banner facing approaching castle (-Z)
        for wy in (3.10, 5.45):
            mb.box(0.84, 1.20, 0.14, x=tx, y=wy, z=-1.42, mat="theme_accent", bevel=0.025)
            mb.box(0.56, 0.88, 0.08, x=tx, y=wy, z=-1.48, mat="window")
        mb.box(1.08, 2.45, 0.10, x=tx, y=2.35, z=-1.44, mat="theme_banner", bevel=0.012)
        mb.cone(0.56, 0.78, segs=4, x=tx, y=0.78, z=-1.44, mat="theme_banner", rot=(math.pi, math.pi / 4, 0), scale=(1, 1, 0.22))
        mb.ico(0.26, 1, x=tx, y=2.75, z=-1.52, mat="white_enamel", scale=(1, 1.15, 0.32))
        # Iron lantern bracket
        mb.box(0.30, 0.40, 0.30, x=tx, y=6.20, z=-1.60, mat="lantern", bevel=0.02)
        # Forward-angled iron-tipped chevaux-de-frise spikes
        for si in range(4):
            mb.cone(0.16, 1.25, segs=8, x=tx - 0.96 + si * 0.64, y=0.68, z=-2.15, mat="iron_bright", rot=(-math.pi / 2.4, 0, 0))

    # Overhead fortified stone barbican bridge & cannon gallery across road (y = 4.6..5.4)
    mb.box(6.6, 1.05, 2.25, x=0, y=4.72, z=0, mat="theme_stone", bevel=0.05)
    mb.box(6.8, 0.26, 2.48, x=0, y=5.28, z=0, mat="theme_main", bevel=0.03)
    for bi in range(6):
        mb.box(0.46, 0.62, 0.38, x=-2.50 + bi * 1.00, y=5.72, z=-1.04, mat="theme_stone_dark", bevel=0.025)
        mb.box(0.46, 0.62, 0.38, x=-2.50 + bi * 1.00, y=5.72, z=1.04, mat="theme_stone_dark", bevel=0.025)
    # Central cannon platform
    mb.box(2.30, 0.40, 1.90, x=0, y=5.20, z=-0.25, mat="theme_main", bevel=0.035)

    # Tall striped iron-bound portcullis barrier gate across road
    for gy in (3.15, 1.85, 0.90):
        for bi in range(7):
            mb.box(0.96, 0.52, 0.36, x=-2.88 + bi * 0.96, y=gy, z=0,
                   mat="white_enamel" if bi % 2 else "theme_accent", bevel=0.025)
    for vx in (-2.75, -1.65, -0.55, 0.55, 1.65, 2.75):
        mb.box(0.32, 3.95, 0.40, x=vx, y=2.12, z=0.08, mat="steel_dark", bevel=0.025)
        mb.cone(0.20, 0.62, segs=8, x=vx, y=4.35, z=0.08, mat="iron_bright")
    mb.box(6.8, 0.28, 0.22, x=0, y=2.15, z=0.30, mat="theme_main", rot=(0, 0, 0.26), bevel=0.02)
    mb.box(6.8, 0.28, 0.22, x=0, y=2.15, z=0.30, mat="theme_main", rot=(0, 0, -0.26), bevel=0.02)
    # Oversized heraldic emblem shield on gate center
    mb.cyl(1.02, 1.02, 0.20, segs=22, x=0, y=2.55, z=-0.38, mat="theme_accent", rot=(math.pi / 2, 0, 0), bevel=0.025)
    mb.cyl(0.72, 0.72, 0.24, segs=22, x=0, y=2.55, z=-0.42, mat="white_enamel", rot=(math.pi / 2, 0, 0))
    mb.box(0.22, 0.98, 0.12, x=0, y=2.55, z=-0.56, mat="crimson", bevel=0.015)
    mb.box(0.72, 0.22, 0.12, x=0, y=2.55, z=-0.56, mat="crimson", bevel=0.015)

    # EXTENDED FORTIFIED CURTAIN WALLS left & right (spanning x = -24.5 to -5.8 and +5.8 to +24.5)
    for side in (-1, 1):
        # Continuous stone plinth & tall crenellated curtain wall (length 18.6 each side)
        wx_mid = side * 14.8
        mb.box(18.4, 0.85, 2.25, x=wx_mid, y=0.42, z=0.15, mat="theme_stone_dark", bevel=0.05)
        mb.box(18.2, 4.10, 1.75, x=wx_mid, y=2.55, z=0.15, mat="theme_stone", bevel=0.05)
        mb.box(18.4, 0.30, 2.05, x=wx_mid, y=4.68, z=0.15, mat="theme_main", bevel=0.03)
        # Wall-top crenellations every 1.25 units
        for wi in range(14):
            cx_w = side * (6.4 + wi * 1.28)
            mb.box(0.56, 0.64, 0.42, x=cx_w, y=5.12, z=-0.68, mat="theme_stone_dark", bevel=0.03)
            mb.box(0.56, 0.64, 0.42, x=cx_w, y=5.12, z=0.98, mat="theme_stone_dark", bevel=0.03)
        # Counterfort stone buttresses + forward spikes along the curtain wall
        for bx_off in (8.6, 11.4, 17.2, 20.4):
            bx = side * bx_off
            mb.box(0.72, 4.20, 2.40, x=bx, y=2.15, z=0.12, mat="theme_stone_dark", bevel=0.04)
            mb.cone(0.15, 1.10, segs=8, x=bx, y=0.62, z=-1.35, mat="iron_bright", rot=(-math.pi / 2.4, 0, 0))
        # Mid-wall fortified bastion tower at x = +/- 14.4
        mx = side * 14.4
        mb.box(2.45, 0.90, 2.75, x=mx, y=0.45, z=0.15, mat="theme_stone_dark", bevel=0.05)
        mb.box(2.15, 5.45, 2.45, x=mx, y=3.18, z=0.15, mat="theme_stone", bevel=0.05)
        mb.box(2.48, 0.36, 2.78, x=mx, y=5.96, z=0.15, mat="theme_main", bevel=0.035)
        mb.cone(1.92, 1.90, segs=4, x=mx, y=7.10, z=0.15, mat="theme_roof", rot=(0, math.pi / 4, 0))
        mb.sphere(0.19, 10, 8, x=mx, y=8.12, z=0.15, mat="gold")
        mb.box(0.60, 0.96, 0.12, x=mx, y=4.25, z=-1.10, mat="theme_accent", bevel=0.02)
        mb.box(0.38, 0.68, 0.06, x=mx, y=4.25, z=-1.16, mat="window")
        mb.box(0.86, 1.85, 0.09, x=mx, y=2.25, z=-1.12, mat="theme_banner", bevel=0.01)
        # Outer flank round turret bookend at x = +/- 23.8
        ox = side * 23.8
        mb.cyl(1.55, 1.82, 1.10, segs=12, x=ox, y=0.55, z=0.15, mat="theme_stone_dark", bevel=0.05)
        mb.cyl(1.42, 1.56, 5.60, segs=12, x=ox, y=3.55, z=0.15, mat="theme_stone", bevel=0.04)
        mb.cyl(1.68, 1.56, 0.42, segs=12, x=ox, y=6.42, z=0.15, mat="theme_main", bevel=0.03)
        mb.cone(1.92, 2.35, segs=12, x=ox, y=7.80, z=0.15, mat="theme_roof")
        mb.sphere(0.20, 10, 8, x=ox, y=9.05, z=0.15, mat="gold")
        mb.cyl(0.035, 0.05, 1.05, segs=6, x=ox, y=9.55, z=0.15, mat="iron")
        mb.box(0.05, 0.42, 0.92, x=ox, y=9.82, z=-0.30, mat="theme_banner", bevel=0.01)

    # Sculpted sandbag breastwork + banded barrels + supply crates in front of gate
    for sbi in range(9):
        mb.ico(0.52, 1, x=-4.0 + sbi * 1.0, y=0.45, z=-2.40, mat="sandbag", scale=(1.25, 0.62, 0.92))
        if sbi % 2 == 0:
            mb.ico(0.45, 1, x=-4.0 + sbi * 1.0, y=0.95, z=-2.35, mat="sandbag", scale=(1.20, 0.60, 0.88))
    for bpx, bpz in ((-6.3, 1.15), (6.3, 1.15), (6.3, -1.10), (-6.3, -1.10)):
        mb.cyl(0.46, 0.52, 1.06, segs=12, x=bpx, y=0.53, z=bpz, mat="theme_main", bevel=0.02)
        mb.torus(0.50, 0.04, 14, 6, x=bpx, y=0.78, z=bpz, mat="iron")
        mb.torus(0.52, 0.04, 14, 6, x=bpx, y=0.28, z=bpz, mat="iron")
    mb.box(1.02, 1.02, 1.02, x=-7.4, y=0.51, z=-1.25, mat="plank_a", rot=(0, 0.4, 0), bevel=0.035)
    mb.box(0.76, 0.76, 0.76, x=-7.35, y=1.38, z=-1.20, mat="plank_b", rot=(0, -0.2, 0), bevel=0.03)

    mb.finalize()
    export_glb("enemy_checkpost.glb")


# =====================================================================
# 6. ENEMY WATCHTOWER (Height ~9.2, faces +Z towards road)
# =====================================================================
def generate_enemy_watchtower():
    clear_scene()
    pal = build_palette()
    mb = MeshBuilder("enemy_watchtower", pal)

    # Octagonal beveled stone plinth
    mb.cyl(2.55, 2.95, 0.56, segs=12, x=0, y=0.28, z=0, mat="theme_stone", bevel=0.05)
    mb.cyl(2.35, 2.55, 0.24, segs=12, x=0, y=0.64, z=0, mat="theme_stone_dark", bevel=0.03)
    # 4 splayed heavy timber posts with iron brackets
    for lx, lz in ((-1.25, -1.25), (1.25, -1.25), (-1.25, 1.25), (1.25, 1.25)):
        mb.strut((lx * 1.12, 0.45, lz * 1.12), (lx * 0.74, 4.18, lz * 0.74), 0.22, 0.17, segs=8, mat="theme_main")
    # Horizontal tie beams & diagonal X-bracing
    for by, s in ((1.35, 1.02), (2.70, 0.88)):
        mb.box(2.70 * s, 0.20, 0.18, x=0, y=by, z=1.24 * s, mat="theme_main", bevel=0.02)
        mb.box(2.70 * s, 0.20, 0.18, x=0, y=by, z=-1.24 * s, mat="theme_main", bevel=0.02)
        mb.box(0.18, 0.20, 2.70 * s, x=1.24 * s, y=by, z=0, mat="theme_main", bevel=0.02)
        mb.box(0.18, 0.20, 2.70 * s, x=-1.24 * s, y=by, z=0, mat="theme_main", bevel=0.02)
    mb.strut((-1.2, 0.85, 1.15), (1.0, 3.6, 0.98), 0.09, 0.09, segs=6, mat="timber_dark")
    mb.strut((1.2, 0.85, 1.15), (-1.0, 3.6, 0.98), 0.09, 0.09, segs=6, mat="timber_dark")
    mb.strut((-1.2, 0.85, -1.15), (1.0, 3.6, -0.98), 0.09, 0.09, segs=6, mat="timber_dark")
    mb.strut((1.2, 0.85, -1.15), (-1.0, 3.6, -0.98), 0.09, 0.09, segs=6, mat="timber_dark")
    # Wooden ladder on rear
    for lx in (-0.34, 0.34):
        mb.strut((lx, 0.45, -1.68), (lx, 4.25, -1.28), 0.055, 0.055, segs=6, mat="plank_b")
    for lri in range(7):
        t = (lri + 0.5) / 7.0
        mb.box(0.70, 0.07, 0.07, x=0, y=0.55 + t * 3.55, z=-1.65 + t * 0.38, mat="plank_a", bevel=0.01)
    # Cantilevered deck platform + crenelated parapet railing
    mb.box(3.75, 0.22, 3.75, x=0, y=4.06, z=0, mat="theme_main", bevel=0.03)
    mb.box(3.55, 0.34, 3.55, x=0, y=4.28, z=0, mat="plank_a", bevel=0.03)
    for rpi in range(-3, 4, 2):
        mb.cyl(0.06, 0.06, 0.82, segs=6, x=rpi * 0.54, y=4.84, z=1.70, mat="theme_main")
        mb.cyl(0.06, 0.06, 0.82, segs=6, x=-1.70, y=4.84, z=rpi * 0.54, mat="theme_main")
        mb.cyl(0.06, 0.06, 0.82, segs=6, x=1.70, y=4.84, z=rpi * 0.54, mat="theme_main")
    mb.box(3.55, 0.14, 0.14, x=0, y=5.24, z=1.70, mat="theme_main", bevel=0.02)
    mb.box(0.14, 0.14, 3.55, x=-1.70, y=5.24, z=0, mat="theme_main", bevel=0.02)
    mb.box(0.14, 0.14, 3.55, x=1.70, y=5.24, z=0, mat="theme_main", bevel=0.02)
    # Armored guardhouse cabin + pitched roof + spire finial + pennant
    mb.box(2.40, 2.04, 2.40, x=0, y=5.44, z=-0.32, mat="theme_stone", bevel=0.04)
    for by in (4.62, 5.44, 6.26):
        mb.box(2.56, 0.18, 2.56, x=0, y=by, z=-0.32, mat="theme_main", bevel=0.02)
    mb.box(0.74, 0.94, 0.10, x=0, y=5.64, z=0.89, mat="theme_accent", bevel=0.02)
    mb.box(0.52, 0.72, 0.06, x=0, y=5.64, z=0.94, mat="window")
    mb.box(0.055, 0.74, 0.06, x=0, y=5.64, z=0.98, mat="timber_dark")
    mb.box(0.62, 1.52, 0.08, x=1.22, y=5.26, z=0.90, mat="theme_banner", bevel=0.01)
    mb.cone(2.24, 1.84, segs=4, x=0, y=7.36, z=-0.32, mat="theme_roof", rot=(0, math.pi / 4, 0))
    mb.sphere(0.19, 10, 8, x=0, y=8.38, z=-0.32, mat="gold")
    mb.cyl(0.04, 0.055, 1.18, segs=8, x=0, y=8.82, z=-0.32, mat="iron")
    mb.box(0.06, 0.44, 1.08, x=0, y=9.18, z=-0.86, mat="theme_banner", bevel=0.01)
    # Base sandbags, barrels & crates
    for sbi in range(4):
        sa = sbi / 4.0 * math.pi * 2.0 + 0.4
        mb.ico(0.46, 1, x=math.cos(sa) * 2.38, y=0.42, z=math.sin(sa) * 2.38, mat="sandbag", scale=(1.25, 0.62, 0.92))
    mb.cyl(0.42, 0.47, 0.95, segs=12, x=2.15, y=0.48, z=-1.50, mat="theme_main", bevel=0.02)
    mb.box(0.82, 0.82, 0.82, x=-2.15, y=0.41, z=1.35, mat="plank_a", rot=(0, 0.35, 0), bevel=0.03)

    mb.finalize()
    export_glb("enemy_watchtower.glb")


# =====================================================================
# 7. ENEMY BOSS FORTRESS (Colossal 5-Tower Gothic Citadel, Width ~34, H ~24.5)
# =====================================================================
def generate_enemy_boss():
    clear_scene()
    pal = build_palette()
    mb = MeshBuilder("enemy_boss", pal)

    # Grand stepped stone bastion foundation terrace
    mb.box(32.8, 0.95, 11.0, x=0, y=0.47, z=0.8, mat="theme_stone_dark", bevel=0.09)
    mb.box(31.2, 0.65, 9.8, x=0, y=1.22, z=0.8, mat="theme_stone", bevel=0.07)

    # Twin monumental inner bastion keeps at x = +/- 7.2
    for tx in (-7.2, 7.2):
        mb.box(4.65, 1.85, 5.10, x=tx, y=1.80, z=0, mat="theme_stone_dark", bevel=0.08)
        mb.box(4.15, 10.20, 4.55, x=tx, y=6.20, z=0, mat="theme_stone", bevel=0.07)
        # Corner flying buttresses
        for bx in (-2.05, 2.05):
            for bz in (-2.25, 2.25):
                mb.box(0.64, 9.60, 0.64, x=tx + bx, y=5.90, z=bz, mat="theme_stone_dark", bevel=0.05)
        for by in (2.95, 5.45, 7.95, 10.10):
            mb.box(4.50, 0.36, 4.90, x=tx, y=by, z=0, mat="steel_dark", bevel=0.03)
        mb.box(4.90, 0.60, 5.30, x=tx, y=11.45, z=0, mat="steel_dark", bevel=0.05)
        # Heavy battlements
        for ci in range(5):
            cx_m = tx - 1.84 + ci * 0.92
            mb.box(0.58, 0.92, 0.54, x=cx_m, y=12.18, z=-2.24, mat="theme_stone_dark", bevel=0.04)
            mb.box(0.58, 0.92, 0.54, x=cx_m, y=12.18, z=2.24, mat="theme_stone_dark", bevel=0.04)
        # Steep towering gothic spire + mast & pennant
        mb.cone(3.45, 3.85, segs=4, x=tx, y=14.10, z=0, mat="theme_roof", rot=(0, math.pi / 4, 0))
        mb.sphere(0.36, 12, 8, x=tx, y=16.12, z=0, mat="gold")
        mb.cyl(0.055, 0.08, 1.80, segs=8, x=tx, y=17.05, z=0, mat="iron")
        mb.box(0.08, 0.70, 1.75, x=tx, y=17.50, z=-0.85, mat="theme_banner", bevel=0.012)
        # Tall glowing lancet windows & grand war banner
        for wy in (5.20, 9.05):
            mb.box(0.92, 1.65, 0.16, x=tx, y=wy, z=-2.30, mat="theme_accent", bevel=0.025)
            mb.box(0.58, 1.25, 0.08, x=tx, y=wy, z=-2.37, mat="window")
        mb.box(1.52, 4.05, 0.12, x=tx, y=4.60, z=-2.34, mat="theme_banner", bevel=0.015)
        mb.cone(0.78, 1.12, segs=4, x=tx, y=2.02, z=-2.34, mat="theme_banner", rot=(math.pi, math.pi / 4, 0), scale=(1, 1, 0.22))
        mb.ico(0.46, 1, x=tx, y=5.55, z=-2.46, mat="white_enamel", scale=(1, 1.15, 0.32))
        # Iron palisade spikes
        for si in range(4):
            mb.cone(0.24, 1.75, segs=8, x=tx - 1.35 + si * 0.90, y=1.12, z=-3.25, mat="iron_bright", rot=(-math.pi / 2.6, 0, 0))
        # Cantilevered forward cannon bastion balcony (cannon sits at y ~ 8.1)
        mb.box(2.75, 0.56, 2.55, x=tx, y=7.30, z=-3.05, mat="steel_dark", bevel=0.045)
        mb.strut((tx - 0.92, 5.1, -2.25), (tx - 0.92, 7.15, -3.95), 0.19, 0.19, segs=6, mat="steel_dark")
        mb.strut((tx + 0.92, 5.1, -2.25), (tx + 0.92, 7.15, -3.95), 0.19, 0.19, segs=6, mat="steel_dark")

    # Sweeping fortified curtain wings + Outer Round Bastion Corner Towers (x = +/- 15.6)
    for side in (-1, 1):
        # Connecting curtain wall (x = 9.4..14.8)
        mb.box(6.4, 6.20, 2.65, x=side * 11.8, y=4.25, z=0.45, mat="theme_stone", bevel=0.06)
        mb.box(6.6, 0.40, 2.95, x=side * 11.8, y=7.48, z=0.45, mat="steel_dark", bevel=0.035)
        for wi in range(5):
            wx_m = side * (9.6 + wi * 1.15)
            mb.box(0.54, 0.84, 0.48, x=wx_m, y=8.05, z=-0.82, mat="theme_stone_dark", bevel=0.03)
            mb.box(0.54, 0.84, 0.48, x=wx_m, y=8.05, z=1.72, mat="theme_stone_dark", bevel=0.03)
        # Outer round fortress tower at x = +/- 15.6
        ox = side * 15.6
        mb.cyl(2.45, 2.95, 1.85, segs=14, x=ox, y=1.65, z=0.45, mat="theme_stone_dark", bevel=0.06)
        mb.cyl(2.20, 2.48, 8.60, segs=14, x=ox, y=6.60, z=0.45, mat="theme_stone", bevel=0.05)
        mb.cyl(2.60, 2.40, 0.56, segs=14, x=ox, y=11.05, z=0.45, mat="steel_dark", bevel=0.04)
        mb.cone(3.05, 4.10, segs=14, x=ox, y=13.35, z=0.45, mat="theme_roof")
        mb.sphere(0.32, 12, 8, x=ox, y=15.52, z=0.45, mat="gold")
        mb.cyl(0.05, 0.07, 1.65, segs=8, x=ox, y=16.35, z=0.45, mat="iron")
        mb.box(0.07, 0.62, 1.45, x=ox, y=16.72, z=-0.25, mat="theme_banner", bevel=0.01)
        mb.box(0.76, 1.35, 0.14, x=ox, y=7.90, z=-1.82, mat="theme_accent", bevel=0.02)
        mb.box(0.48, 0.98, 0.08, x=ox, y=7.90, z=-1.88, mat="window")
        mb.box(1.18, 3.05, 0.10, x=ox, y=4.45, z=-1.86, mat="theme_banner", bevel=0.012)

    # Colossal central citadel keep (z = +3.9, towering to y = 24.5!)
    mb.box(9.4, 13.4, 6.0, x=0, y=7.70, z=3.9, mat="theme_stone_dark", bevel=0.09)
    # 4 corner engaged turrets on the central keep
    for kx in (-4.65, 4.65):
        for kz in (1.05, 6.75):
            mb.cyl(0.95, 1.15, 13.8, segs=10, x=kx, y=7.85, z=kz, mat="theme_stone", bevel=0.04)
            mb.cone(1.22, 2.15, segs=10, x=kx, y=15.80, z=kz, mat="theme_roof")
            mb.sphere(0.22, 10, 8, x=kx, y=16.95, z=kz, mat="gold")
    for by in (3.60, 7.05, 10.50, 13.40):
        mb.box(9.85, 0.44, 6.45, x=0, y=by, z=3.9, mat="steel_dark", bevel=0.04)
    mb.box(10.35, 0.72, 6.95, x=0, y=14.62, z=3.9, mat="steel_dark", bevel=0.06)
    for ki in range(9):
        mb.box(0.66, 1.05, 0.62, x=-4.0 + ki * 1.0, y=15.46, z=0.82, mat="theme_stone_dark", bevel=0.04)
        mb.box(0.66, 1.05, 0.62, x=-4.0 + ki * 1.0, y=15.46, z=6.98, mat="theme_stone_dark", bevel=0.04)
    mb.cone(6.15, 6.10, segs=4, x=0, y=18.02, z=3.9, mat="steel_dark", rot=(0, math.pi / 4, 0))
    mb.sphere(0.46, 14, 10, x=0, y=21.15, z=3.9, mat="gold")
    mb.cyl(0.09, 0.13, 3.60, segs=8, x=0, y=22.95, z=3.9, mat="iron")
    mb.box(0.14, 1.45, 3.70, x=0, y=23.75, z=2.05, mat="theme_banner", bevel=0.02)

    # Grand glowing Gothic rose window on central keep face (y = 11.4)
    mb.torus(1.38, 0.24, 28, 12, x=0, y=11.45, z=0.88, mat="steel_dark", rot=(math.pi / 2, 0, 0))
    mb.torus(1.30, 0.08, 28, 8, x=0, y=11.45, z=0.76, mat="gold", rot=(math.pi / 2, 0, 0))
    mb.cyl(1.32, 1.32, 0.08, segs=24, x=0, y=11.45, z=0.86, mat="window", rot=(math.pi / 2, 0, 0))
    for ri in range(6):
        mb.box(0.11, 2.60, 0.08, x=0, y=11.45, z=0.76, mat="steel_dark", rot=(0, 0, ri * math.pi / 6))
    # Heavy elevated mortar bastion balcony (mortar sits at y ~ 9.2)
    mb.box(3.60, 0.62, 2.85, x=0, y=8.35, z=0.45, mat="steel_dark", bevel=0.05)

    # Overhead fortified stone gatehouse bridge connecting inner towers (y = 5.9)
    mb.box(10.6, 1.35, 2.80, x=0, y=5.95, z=-0.65, mat="theme_stone", bevel=0.06)
    mb.box(10.8, 0.34, 3.10, x=0, y=6.72, z=-0.65, mat="steel_dark", bevel=0.035)
    for bi in range(8):
        mb.box(0.56, 0.76, 0.46, x=-4.2 + bi * 1.2, y=7.24, z=-1.98, mat="theme_stone_dark", bevel=0.03)

    # Colossal iron-bound fortress portcullis gate across road
    for gy in (4.10, 2.55, 1.35):
        for bi in range(8):
            mb.box(1.32, 0.66, 0.44, x=-4.62 + bi * 1.32, y=gy, z=-0.75,
                   mat="white_enamel" if bi % 2 else "theme_accent", bevel=0.03)
    for vx in (-4.4, -2.64, -0.88, 0.88, 2.64, 4.4):
        mb.box(0.46, 4.95, 0.52, x=vx, y=2.75, z=-0.66, mat="steel_dark", bevel=0.035)
        mb.cone(0.30, 0.92, segs=8, x=vx, y=5.55, z=-0.66, mat="iron_bright")
    mb.box(10.2, 0.38, 0.30, x=0, y=2.85, z=-0.42, mat="steel_dark", rot=(0, 0, 0.22), bevel=0.025)
    mb.box(10.2, 0.38, 0.30, x=0, y=2.85, z=-0.42, mat="steel_dark", rot=(0, 0, -0.22), bevel=0.025)
    # Colossal crest emblem shield
    mb.cyl(1.48, 1.48, 0.26, segs=24, x=0, y=3.35, z=-1.18, mat="theme_accent", rot=(math.pi / 2, 0, 0), bevel=0.03)
    mb.cyl(1.04, 1.04, 0.30, segs=24, x=0, y=3.35, z=-1.24, mat="white_enamel", rot=(math.pi / 2, 0, 0))
    mb.box(0.32, 1.44, 0.16, x=0, y=3.35, z=-1.44, mat="theme_accent", bevel=0.02)
    mb.box(1.06, 0.32, 0.16, x=0, y=3.35, z=-1.44, mat="theme_accent", bevel=0.02)
    # Layered sandbag fortifications & heavy barrels
    for sbi in range(11):
        mb.ico(0.62, 1, x=-5.5 + sbi * 1.1, y=0.58, z=-3.45, mat="sandbag", scale=(1.25, 0.62, 0.92))
        if sbi % 2 == 0:
            mb.ico(0.54, 1, x=-5.5 + sbi * 1.1, y=1.18, z=-3.38, mat="sandbag", scale=(1.20, 0.60, 0.88))
    for bpx, bpz in ((-9.8, 1.4), (9.8, 1.4), (9.8, -1.8), (-9.8, -1.8)):
        mb.cyl(0.58, 0.66, 1.32, segs=12, x=bpx, y=0.66, z=bpz, mat="timber", bevel=0.03)
        mb.torus(0.66, 0.05, 14, 6, x=bpx, y=1.00, z=bpz, mat="steel_dark")

    mb.finalize()
    export_glb("enemy_boss.glb")


# =====================================================================
# 8. SPECIAL ENEMIES & CANNON (Multi-object GLB)
# =====================================================================
def generate_special_enemies():
    clear_scene()
    pal = build_palette()

    # 8a. enemy_cannon (pointing +Z, muzzle at (0, 0.05, 1.85))
    cn = MeshBuilder("enemy_cannon", pal)
    cn.cyl(0.44, 0.58, 0.56, segs=14, x=0, y=-0.42, z=0, mat="steel", bevel=0.03)
    cn.box(0.68, 0.36, 0.72, x=0, y=-0.12, z=0, mat="steel_dark", bevel=0.03)
    cn.cyl(0.17, 0.27, 1.94, segs=16, x=0, y=0.05, z=0.76, mat="steel_dark", rot=(math.pi / 2, 0, 0), bevel=0.02)
    cn.torus(0.26, 0.048, 16, 8, x=0, y=0.05, z=0.10, mat="brass", rot=(math.pi / 2, 0, 0))
    cn.torus(0.22, 0.042, 16, 8, x=0, y=0.05, z=0.92, mat="brass", rot=(math.pi / 2, 0, 0))
    cn.cyl(0.28, 0.25, 0.34, segs=16, x=0, y=0.05, z=1.58, mat="gold", rot=(math.pi / 2, 0, 0), bevel=0.02)
    cn.sphere(0.30, 14, 10, x=0, y=0.05, z=-0.26, mat="steel")
    cn.sphere(0.14, 10, 8, x=0, y=0.05, z=-0.56, mat="brass")
    cn.finalize()

    # 8b. enemy_sapper (armored clockwork bomb cart)
    sp = MeshBuilder("enemy_sapper", pal)
    sp.box(1.56, 0.52, 2.08, x=0, y=0.62, z=0, mat="timber", bevel=0.04)
    sp.box(1.64, 0.14, 2.16, x=0, y=0.40, z=0, mat="steel_dark", bevel=0.02)
    sp.box(1.24, 0.54, 0.92, x=0, y=1.12, z=-0.38, mat="theme_accent", bevel=0.035)
    # Brass wind-up gear on back
    sp.gear(0.36, 0.10, teeth=10, tooth_depth=0.08, mat="brass", hub_mat="gold", x=0, y=1.18, z=-0.92, rot=(math.pi / 2, 0, 0))
    # Iron-rimmed spoked wheels
    for wx in (-0.88, 0.88):
        for wz in (-0.70, 0.70):
            sp.torus(0.40, 0.08, 16, 8, x=wx, y=0.42, z=wz, mat="iron", rot=(0, 0, math.pi / 2))
            sp.cyl(0.16, 0.16, 0.24, segs=10, x=wx, y=0.42, z=wz, mat="gold", rot=(0, 0, math.pi / 2), bevel=0.015)
            for si in range(4):
                sa = si * math.pi / 4
                sp.box(0.08, 0.72, 0.07, x=wx, y=0.42, z=wz, mat="timber_dark", rot=(sa, 0, 0))
    # War flag mast
    sp.cyl(0.035, 0.05, 1.15, segs=6, x=-0.55, y=1.82, z=-0.70, mat="iron")
    sp.box(0.05, 0.44, 0.84, x=-0.55, y=2.16, z=-1.08, mat="crimson", bevel=0.01)
    sp.finalize()

    # 8c. sapper_bomb (separate pulsing warhead mesh)
    sb = MeshBuilder("sapper_bomb", pal)
    sb.sphere(0.64, 16, 12, mat="bomb_iron")
    sb.torus(0.63, 0.055, 20, 8, mat="brass")
    sb.torus(0.63, 0.055, 20, 8, mat="brass", rot=(math.pi / 2, 0, 0))
    sb.cyl(0.24, 0.28, 0.22, segs=12, y=0.58, mat="brass", bevel=0.02)
    sb.cone(0.18, 0.46, segs=10, y=0.90, mat="crimson")
    sb.finalize()

    # 8d. enemy_mortar_base & enemy_mortar_tube
    mb = MeshBuilder("enemy_mortar_base", pal)
    mb.cyl(2.35, 2.78, 0.58, segs=12, y=0.29, mat="theme_stone", bevel=0.05)
    mb.cyl(1.58, 2.02, 3.45, segs=12, y=2.24, mat="theme_main", bevel=0.04)
    for by in (1.20, 2.40, 3.60):
        r = 1.92 - by * 0.08
        mb.torus(r, 0.10, 18, 8, y=by, mat="theme_accent")
    mb.box(3.0, 0.34, 3.0, y=4.08, mat="theme_stone", bevel=0.04)
    # Stacked mortar bomb shells at base
    for bpx, bpz in ((-1.75, 1.25), (1.75, 1.25), (1.75, -1.25)):
        mb.sphere(0.48, 12, 10, x=bpx, y=0.48, z=bpz, mat="iron")
        mb.cone(0.18, 0.46, segs=8, x=bpx, y=1.06, z=bpz, mat="crimson")
    mb.box(0.92, 1.12, 0.10, x=0, y=2.70, z=-1.82, mat="crimson", bevel=0.015)
    mb.ico(0.26, 1, x=0, y=2.85, z=-1.90, mat="white_enamel", scale=(1, 1.15, 0.3))
    mb.finalize()

    mt = MeshBuilder("enemy_mortar_tube", pal)
    mt.cyl(0.44, 0.56, 2.38, segs=16, y=0.92, mat="steel_dark", bevel=0.03)
    mt.torus(0.56, 0.08, 18, 8, y=0.10, mat="bronze")
    mt.torus(0.50, 0.07, 18, 8, y=1.10, mat="bronze")
    mt.cyl(0.58, 0.54, 0.38, segs=16, y=2.02, mat="gold", bevel=0.03)
    mt.sphere(0.58, 14, 10, y=-0.16, mat="steel")
    mt.finalize()

    # 8e. enemy_drone_body & enemy_drone_rotor
    db = MeshBuilder("enemy_drone_body", pal)
    db.sphere(0.88, 16, 12, mat="drone_teal", scale=(1.0, 0.72, 1.18))
    db.torus(0.86, 0.06, 22, 8, mat="brass", scale=(1.0, 1.0, 1.14))
    db.box(0.94, 0.38, 0.94, y=0.44, mat="white_enamel", bevel=0.04)
    db.box(0.20, 0.64, 0.12, y=0.80, mat="crimson", bevel=0.015)
    db.box(0.54, 0.20, 0.12, y=0.80, mat="crimson", bevel=0.015)
    # Glowing brass optic lens
    db.cyl(0.32, 0.34, 0.22, segs=14, y=-0.04, z=0.86, mat="brass", rot=(math.pi / 2, 0, 0), bevel=0.02)
    db.sphere(0.24, 12, 8, y=-0.04, z=0.96, mat="seeker")
    # 4 Rotor arms + protective brass duct rings
    for rpx, rpz in ((-1.15, -0.80), (1.15, -0.80), (-1.15, 0.80), (1.15, 0.80)):
        db.strut((0, 0.26, 0), (rpx, 0.44, rpz), 0.08, 0.065, segs=8, mat="steel")
        db.torus(0.68, 0.045, 20, 6, x=rpx, y=0.48, z=rpz, mat="brass")
    db.finalize()

    dr = MeshBuilder("enemy_drone_rotor", pal)
    dr.box(1.24, 0.045, 0.16, mat="drone_blade", bevel=0.01)
    dr.box(0.16, 0.045, 1.24, mat="drone_blade", bevel=0.01)
    dr.cyl(0.14, 0.14, 0.22, segs=10, mat="gold", bevel=0.02)
    dr.finalize()

    # 8f. enemy_gen_base, enemy_gen_core, enemy_gen_ring
    gb2 = MeshBuilder("enemy_gen_base", pal)
    gb2.cyl(1.55, 1.92, 0.54, segs=8, y=0.27, mat="theme_stone", bevel=0.05)
    gb2.cyl(1.18, 1.38, 0.36, segs=8, y=0.68, mat="theme_stone_dark", bevel=0.03)
    gb2.box(1.16, 2.25, 1.16, y=1.62, mat="steel_dark", bevel=0.04)
    # 4 Curved brass Tesla induction pylons
    for px, pz in ((-0.78, 0), (0.78, 0), (0, -0.78), (0, 0.78)):
        gb2.cyl(0.13, 0.20, 3.15, segs=10, x=px, y=1.92, z=pz, mat="brass", bevel=0.02)
        for cy_r in (1.4, 2.0, 2.6):
            gb2.torus(0.22, 0.045, 14, 6, x=px, y=cy_r, z=pz, mat="copper")
        gb2.sphere(0.22, 12, 8, x=px, y=3.58, z=pz, mat="crystal")
    gb2.finalize()

    gc = MeshBuilder("enemy_gen_core", pal)
    # Faceted double-ended arcane crystal
    gc.cone(0.72, 1.25, segs=6, y=0.62, mat="crystal")
    gc.cone(0.72, 1.25, segs=6, y=-0.62, mat="crystal", rot=(math.pi, 0, 0))
    gc.torus(0.76, 0.05, 12, 6, mat="gold")
    gc.finalize()

    gr2 = MeshBuilder("enemy_gen_ring", pal)
    gr2.torus(1.18, 0.075, 28, 10, mat="crystal_ring")
    for gi in range(4):
        ga = gi * math.pi / 2
        gr2.sphere(0.13, 10, 8, x=math.cos(ga) * 1.18, z=math.sin(ga) * 1.18, mat="gold")
    gr2.finalize()

    export_glb("special_enemies.glb")


# =====================================================================
# 9. SCULPTED WORLD MOUNTAINS (Ridged Multifractal Alpine / Foothill / Mesa / Spire)
# =====================================================================
def build_mountain_mesh(name, pal, radius_x, radius_z, height, seed, style="alpine", rings=22, segs=40):
    """
    Build a high-craft sculpted mountain massif with wide grounded skirt extending
    to y = -6.0 (so it roots cleanly into the terrain with zero floating gap) and
    baked vertex colors (base grass/earth -> cliff rock -> sunlit snow ridge).
    """
    bm = bmesh.new()
    v_grid = []
    # Apex vertex
    apex = bm.verts.new((0, 0, height))
    v_grid.append([apex])

    def ridge_noise(p):
        n1 = 1.0 - abs(noise.noise(p))
        n2 = 1.0 - abs(noise.noise(p * 2.1 + Vector((13.4, 7.1, 3.2))))
        n3 = 1.0 - abs(noise.noise(p * 4.3 + Vector((2.7, 19.8, 5.1))))
        return n1 * n1 * 0.58 + n2 * n2 * 0.28 + n3 * n3 * 0.14

    for ri in range(1, rings + 1):
        t = ri / rings  # 0 at apex -> 1 at outer buried skirt
        ring = []
        for si in range(segs):
            ang = 2.0 * math.pi * si / segs
            # Organic asymmetrical footprint
            asym = (
                1.0
                + 0.22 * math.sin(2 * ang + seed * 1.7)
                + 0.14 * math.cos(3 * ang - seed * 2.3)
                + 0.08 * math.sin(5 * ang + seed * 0.9)
            )
            rx = radius_x * t * asym
            rz = radius_z * t * asym
            x = math.cos(ang) * rx
            y_b = math.sin(ang) * rz  # Blender Y

            p_n = Vector((x * 0.032 + seed * 11.3, y_b * 0.032 - seed * 7.7, seed * 3.1))
            rn = ridge_noise(p_n)

            if style == "alpine":
                # Sharp exponential peak with radiating arête ridges
                arete = 0.5 + 0.5 * math.cos(5 * ang + seed + rn * 1.4)
                prof = math.pow(max(0.0, 1.0 - t), 1.48)
                h = height * prof * (0.76 + 0.34 * rn + 0.18 * arete * t * (1.0 - t) * 4.0)
                # Secondary shoulder peak
                sdx = x - radius_x * 0.38 * math.cos(seed * 2.1)
                sdy = y_b - radius_z * 0.38 * math.sin(seed * 2.1)
                sd = math.sqrt((sdx / (radius_x * 0.52)) ** 2 + (sdy / (radius_z * 0.52)) ** 2)
                if sd < 1.0:
                    h = max(h, height * 0.66 * math.pow(1.0 - sd, 1.35) * (0.85 + 0.25 * rn))
            elif style == "foothill":
                # Broad sweeping rolling mountain ridge
                prof = math.pow(max(0.0, 1.0 - t * t), 1.35)
                h = height * prof * (0.72 + 0.42 * rn)
            elif style == "mesa":
                # Stratified flat-topped sandstone canyon butte with stepped cliffs
                prof = max(0.0, 1.0 - t)
                raw = height * math.pow(prof, 0.72) * (0.88 + 0.22 * rn)
                # Terraced horizontal strata steps
                step = height / 4.2
                h = math.floor(raw / step) * step + (raw % step) * 0.35
                h = min(h, height * 0.88)
            else:  # spire (twin jagged crags)
                prof = math.pow(max(0.0, 1.0 - t), 1.65)
                h = height * prof * (0.80 + 0.40 * rn)
                sdx = x + radius_x * 0.34 * math.cos(seed * 1.3)
                sdy = y_b + radius_z * 0.34 * math.sin(seed * 1.3)
                sd = math.sqrt((sdx / (radius_x * 0.46)) ** 2 + (sdy / (radius_z * 0.46)) ** 2)
                if sd < 1.0:
                    h = max(h, height * 0.80 * math.pow(1.0 - sd, 1.55) * (0.82 + 0.30 * rn))

            # Smooth skirt transition burying outer ring firmly below ground (y = -6)
            if t > 0.82:
                skirt_k = (t - 0.82) / 0.18
                h = h * (1.0 - skirt_k) - 6.0 * skirt_k
            else:
                h -= 0.4

            ring.append(bm.verts.new((x, y_b, h)))
        v_grid.append(ring)

    # Stitch apex fan
    r1 = v_grid[1]
    for si in range(segs):
        bm.faces.new((apex, r1[si], r1[(si + 1) % segs]))
    # Stitch rings
    for ri in range(1, rings):
        ra, rb = v_grid[ri], v_grid[ri + 1]
        for si in range(segs):
            s2 = (si + 1) % segs
            bm.faces.new((ra[si], rb[si], rb[s2], ra[s2]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = False  # crisp sculptural facets catch directional sunlight!

    # Bake elevation + slope vertex color channels:
    # R = snow/highlight mask, G = vegetation/foothill mask, B = rock/cliff AO shade
    # Actually bake grayscale/rich albedo gradient directly so Three.js vertexColors + tinting looks gorgeous!
    col_layer = bm.loops.layers.color.new("Col")
    for f in bm.faces:
        nz = f.normal.z  # 1 = flat, 0 = vertical cliff
        for loop in f.loops:
            z = loop.vert.co.z
            h_norm = max(0.0, min(1.0, z / max(1.0, height)))
            # Subtle ambient occlusion near base, crisp stone midtones, bright sunlit peaks/snow
            ao = 0.56 + 0.44 * math.pow(h_norm, 0.55)
            if style == "mesa":
                # Stratified warm bands
                band = 0.86 + 0.14 * math.sin(z * 0.65)
                r = min(1.0, ao * band * (0.94 + 0.10 * h_norm))
                g = min(1.0, ao * band * (0.80 + 0.08 * h_norm))
                b = min(1.0, ao * band * (0.68 + 0.06 * h_norm))
            elif style == "foothill":
                # Lush gentle hill tone
                r = min(1.0, ao * (0.86 + 0.12 * nz))
                g = min(1.0, ao * (0.94 + 0.06 * nz))
                b = min(1.0, ao * (0.84 + 0.08 * nz))
            else:
                # Alpine / Spire: foothill tint -> exposed slate cliff -> crisp snow cap on high flatter slopes
                snow = max(0.0, min(1.0, (h_norm - 0.56) * 3.4 + (nz - 0.52) * 0.9))
                base_r = ao * (0.72 + 0.14 * (1.0 - nz))
                base_g = ao * (0.78 + 0.10 * nz)
                base_b = ao * (0.82 + 0.12 * (1.0 - nz))
                r = base_r * (1.0 - snow) + 1.0 * snow
                g = base_g * (1.0 - snow) + 1.0 * snow
                b = base_b * (1.0 - snow) + 1.0 * snow
            loop[col_layer] = (r, g, b, 1.0)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(pal["mtn_vertex"])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def generate_mountains():
    clear_scene()
    pal = build_palette()
    build_mountain_mesh("mtn_alpine", pal, radius_x=78, radius_z=64, height=44, seed=1.3, style="alpine", rings=18, segs=36)
    build_mountain_mesh("mtn_foothill", pal, radius_x=86, radius_z=68, height=22, seed=4.7, style="foothill", rings=14, segs=32)
    build_mountain_mesh("mtn_mesa", pal, radius_x=62, radius_z=50, height=30, seed=7.9, style="mesa", rings=16, segs=32)
    build_mountain_mesh("mtn_spire", pal, radius_x=66, radius_z=56, height=52, seed=11.2, style="spire", rings=18, segs=36)
    export_glb("mountains.glb")


# =====================================================================
# 10. UPGRADED NATURE & CHEST PROPS
# =====================================================================
def generate_nature_props():
    clear_scene()
    pal = build_palette()

    # 10a. treasure_chest_base & treasure_chest_lid (ornate banded boss chest)
    cb = MeshBuilder("chest_base", pal)
    cb.box(2.04, 0.96, 1.38, x=0, y=0.48, z=0, mat="timber", bevel=0.04)
    for bx in (-0.84, 0.0, 0.84):
        cb.box(0.16, 1.02, 1.46, x=bx, y=0.50, z=0, mat="gold", bevel=0.02)
    cb.box(2.12, 0.14, 1.46, x=0, y=0.08, z=0, mat="brass", bevel=0.02)
    # Ornate front brass lockplate
    cb.box(0.38, 0.44, 0.12, x=0, y=0.68, z=-0.72, mat="gold", bevel=0.02)
    cb.cyl(0.06, 0.06, 0.06, segs=10, x=0, y=0.72, z=-0.78, mat="iron", rot=(math.pi / 2, 0, 0))
    # Gleaming gold coins heaped inside
    for i in range(9):
        ang = i / 9.0 * math.pi * 2.0
        cb.ico(0.24, 1, x=math.cos(ang) * 0.46, y=0.88 + (i % 2) * 0.10, z=math.sin(ang) * 0.26, mat="gold", scale=(1.1, 0.72, 1.0))
    cb.ico(0.32, 1, x=0, y=0.98, z=0, mat="gold", scale=(1.2, 0.75, 1.0))
    cb.finalize()

    cl = MeshBuilder("chest_lid", pal)
    # Pivot at rear hinge (z = +0.69, y = 0.96 -> shifted to local origin)
    cl.box(2.04, 0.26, 1.38, x=0, y=0.13, z=-0.69, mat="timber", bevel=0.03)
    cl.cyl(0.68, 0.68, 2.02, segs=14, x=0, y=0.22, z=-0.69, mat="timber_dark", rot=(0, 0, math.pi / 2), scale=(0.55, 1, 1))
    for bx in (-0.84, 0.0, 0.84):
        cl.cyl(0.71, 0.71, 0.16, segs=14, x=bx, y=0.22, z=-0.69, mat="gold", rot=(0, 0, math.pi / 2), scale=(0.56, 1, 1))
    cl.finalize()

    # 10b. sculpted boulder
    rk = MeshBuilder("boulder", pal)
    res = bmesh.ops.create_icosphere(rk.bm, subdivisions=2, radius=1.0)
    verts = res["verts"]
    for v in verts:
        n = noise.noise(v.co * 1.4 + Vector((2.1, 3.7, 1.2)))
        v.co.x *= 1.15 + 0.28 * n
        v.co.y *= 0.92 + 0.25 * n
        v.co.z = max(-0.35, v.co.z * (0.76 + 0.24 * n))
    mi = rk._get_mat_index("rock_gray")
    for f in rk.bm.faces:
        f.material_index = mi
        f.smooth = False
    rk.finalize()

    # 10c. Sculpted layered conifer pine tree (seasonal-tintable via theme_main & theme_accent)
    def build_pine(node_name, with_snow=False):
        pt = MeshBuilder(node_name, pal)
        # Flared gnarled trunk with buttress roots
        pt.cyl(0.18, 0.36, 1.55, segs=8, y=0.78, mat="bark")
        for ri in range(4):
            ra = ri * math.pi / 2 + 0.35
            pt.strut((math.cos(ra) * 0.44, 0.02, math.sin(ra) * 0.44), (math.cos(ra) * 0.16, 0.45, math.sin(ra) * 0.16), 0.12, 0.08, segs=6, mat="bark")
        # 5 lush staggered bough tiers with sub-bough skirts
        tiers = [
            (1.55, 1.72, 1.85, "theme_main", 0.0),
            (2.42, 1.44, 1.72, "theme_accent", 0.38),
            (3.26, 1.15, 1.56, "theme_main", 0.72),
            (4.02, 0.84, 1.38, "theme_accent", 1.10),
            (4.68, 0.50, 1.10, "theme_main", 1.48),
        ]
        for ty, tr, th, mat_k, ry in tiers:
            pt.cone(tr, th, segs=9, y=ty + th * 0.42, mat=mat_k, rot=(0, ry, 0))
            # Secondary offset bough ring for richer silhouette
            pt.cone(tr * 0.86, th * 0.72, segs=7, y=ty + th * 0.56, mat="theme_accent" if mat_k == "theme_main" else "theme_main", rot=(0.04, ry + 0.35, -0.03))
            if with_snow:
                pt.cone(tr * 0.76, th * 0.48, segs=9, y=ty + th * 0.64, mat="white_enamel", rot=(0, ry, 0))
        pt.cone(0.22, 0.58, segs=7, y=5.55, mat="white_enamel" if with_snow else "theme_accent")
        pt.finalize()

    build_pine("pine_tree", with_snow=False)
    build_pine("pine_tree_snow", with_snow=True)

    # 10d. Sculpted broadleaf / cherry / autumn tree (theme_main & theme_accent canopy)
    bt = MeshBuilder("broadleaf_tree", pal)
    # Tapered organic trunk + root flares
    bt.cyl(0.22, 0.40, 1.65, segs=9, y=0.82, mat="bark", rot=(0.03, 0, -0.04))
    bt.cyl(0.16, 0.24, 0.95, segs=8, x=0.06, y=1.95, z=-0.04, mat="bark", rot=(-0.05, 0, 0.06))
    for ri in range(4):
        ra = ri * math.pi / 2 + 0.2
        bt.strut((math.cos(ra) * 0.52, 0.02, math.sin(ra) * 0.52), (math.cos(ra) * 0.18, 0.52, math.sin(ra) * 0.18), 0.14, 0.09, segs=6, mat="bark")
    # 4 spreading limbs
    limbs = [
        ((0.0, 1.75, 0.0), (0.95, 2.65, 0.55)),
        ((0.0, 1.85, 0.0), (-0.98, 2.75, 0.42)),
        ((0.0, 1.95, 0.0), (0.35, 2.95, -0.92)),
        ((0.0, 2.05, 0.0), (-0.52, 2.85, -0.78)),
    ]
    for p0, p1 in limbs:
        bt.strut(p0, p1, 0.13, 0.075, segs=7, mat="bark")
    # Lush multi-clustered faceted foliage crown (11 organic lobes)
    crown = [
        (0.0, 3.45, 0.0, 1.28, (1.12, 0.88, 1.08), "theme_main"),
        (1.02, 2.85, 0.56, 0.96, (1.06, 0.84, 1.02), "theme_accent"),
        (-1.05, 2.95, 0.44, 0.94, (1.04, 0.86, 1.04), "theme_main"),
        (0.40, 3.15, -0.96, 0.92, (1.08, 0.84, 1.0), "theme_accent"),
        (-0.56, 3.05, -0.82, 0.88, (1.02, 0.85, 1.06), "theme_main"),
        (0.05, 4.18, -0.18, 0.86, (1.05, 0.82, 1.02), "theme_accent"),
        (0.74, 3.72, -0.45, 0.78, (1.0, 0.84, 1.0), "theme_main"),
        (-0.72, 3.68, -0.30, 0.76, (1.04, 0.82, 1.0), "theme_accent"),
        (0.55, 3.52, 0.82, 0.76, (1.0, 0.84, 0.98), "theme_main"),
        (-0.48, 3.45, 0.86, 0.74, (1.02, 0.82, 1.0), "theme_accent"),
        (0.0, 2.68, 0.98, 0.72, (1.06, 0.80, 0.96), "theme_main"),
    ]
    for cx, cy, cz, cr, sc, mk in crown:
        bt.ico(cr, 1, x=cx, y=cy, z=cz, mat=mk, scale=sc)
    bt.finalize()

    # 10e. Sculpted curved desert palm tree
    pm = MeshBuilder("palm_tree", pal)
    segs_p = 7
    px_prev, py_prev = 0.0, 0.0
    for si in range(segs_p):
        t0 = si / segs_p
        t1 = (si + 1) / segs_p
        px1 = math.sin(t1 * 1.15) * 0.72
        py1 = t1 * 4.55
        r0 = 0.28 * (1.0 - t0 * 0.42)
        r1 = 0.28 * (1.0 - t1 * 0.42)
        pm.strut((px_prev, py_prev, 0), (px1, py1, 0), r0, r1, segs=8, mat="bark")
        pm.torus(r1 * 1.08, 0.035, 10, 5, x=px1, y=py1, z=0, mat="plank_b")
        px_prev, py_prev = px1, py1
    # Coconuts nestled under crown
    for ci in range(3):
        ca = ci * 2.1
        pm.ico(0.18, 1, x=px_prev + math.cos(ca) * 0.22, y=py_prev - 0.16, z=math.sin(ca) * 0.22, mat="timber_dark")
    # 8 Arching sculpted palm fronds
    for fi in range(8):
        fa = fi * math.pi * 2 / 8 + (0.2 if fi % 2 else 0)
        fmat = "theme_main" if fi % 2 == 0 else "theme_accent"
        ca, sa = math.cos(fa), math.sin(fa)
        # Inner frond blade rising, outer drooping
        for k, (dist, dy, pitch, fw, fl) in enumerate(((0.75, 0.22, -0.30, 0.42, 1.35), (1.75, 0.05, 0.28, 0.34, 1.30), (2.55, -0.58, 0.85, 0.20, 0.95))):
            pm.box(fw, 0.07, fl, x=px_prev + ca * dist, y=py_prev + dy, z=sa * dist, mat=fmat, rot=(pitch, math.atan2(ca, sa), 0), bevel=0.015)
    pm.finalize()

    # 10f. Half-Timbered Storybook Cottage (cottage_a: theme_stone walls, theme_roof roof, theme_accent shutters)
    c1 = MeshBuilder("cottage_a", pal)
    # Beveled stone plinth + stone corner quoins + front steps
    c1.box(4.10, 0.56, 3.65, x=0, y=0.28, z=0, mat="stone_plinth", bevel=0.05)
    c1.box(1.26, 0.22, 0.72, x=0, y=0.11, z=2.08, mat="stone_plinth", bevel=0.03)
    # Main plaster walls
    c1.box(3.75, 2.35, 3.30, x=0, y=1.70, z=0, mat="theme_stone", bevel=0.04)
    # Half-timber corner posts, horizontal belt beams, and decorative diagonal braces
    for tx in (-1.88, 0.0, 1.88):
        for tz in (-1.65, 1.65):
            if tx == 0.0 and tz > 0:
                continue
            c1.box(0.18, 2.38, 0.18, x=tx, y=1.70, z=tz, mat="timber", bevel=0.015)
    for ty in (0.62, 1.72, 2.82):
        c1.box(3.86, 0.15, 3.40, x=0, y=ty, z=0, mat="timber", bevel=0.015)
    # Gable triangle walls (front +Z and back -Z)
    for gz in (-1.62, 1.62):
        for gi in range(6):
            gw = 3.65 * (1.0 - gi / 6.2)
            c1.box(gw, 0.30, 0.18, x=0, y=2.98 + gi * 0.26, z=gz, mat="theme_stone", bevel=0.015)
        c1.box(0.14, 1.48, 0.22, x=0, y=3.62, z=gz, mat="timber", bevel=0.01)
    # Steep overhanging pitched shingle roof slopes (left & right) + ridge cap
    c1.box(2.75, 0.18, 4.15, x=-1.10, y=3.74, z=0, mat="theme_roof", rot=(0, 0, 0.64), bevel=0.03)
    c1.box(2.75, 0.18, 4.15, x=1.10, y=3.74, z=0, mat="theme_roof", rot=(0, 0, -0.64), bevel=0.03)
    c1.box(0.32, 0.26, 4.25, x=0, y=4.68, z=0, mat="timber_dark", bevel=0.025)
    # Projecting roof dormer on right slope
    c1.box(1.05, 0.92, 1.05, x=1.08, y=3.72, z=0.45, mat="theme_stone", bevel=0.03)
    c1.box(0.76, 0.12, 1.24, x=1.08, y=4.34, z=0.45, mat="theme_roof", rot=(0, 0, -0.52), bevel=0.02)
    c1.box(0.48, 0.56, 0.08, x=1.62, y=3.72, z=0.45, mat="window", rot=(0, math.pi / 2, 0))
    # Tall stone chimney stack + brick cap + terracotta chimney pot
    c1.box(0.66, 2.25, 0.66, x=-1.15, y=4.15, z=-0.65, mat="stone_plinth", bevel=0.04)
    c1.box(0.84, 0.20, 0.84, x=-1.15, y=5.32, z=-0.65, mat="terra_dark", bevel=0.025)
    c1.cyl(0.18, 0.22, 0.42, segs=10, x=-1.15, y=5.60, z=-0.65, mat="terra", bevel=0.02)
    # Recessed timber front door + porch awning + glowing doorway lantern
    c1.box(0.88, 1.56, 0.16, x=0, y=1.34, z=1.66, mat="timber_dark", bevel=0.02)
    c1.box(0.72, 1.42, 0.12, x=0, y=1.32, z=1.70, mat="plank_b", bevel=0.02)
    c1.sphere(0.06, 8, 6, x=0.24, y=1.28, z=1.78, mat="gold")
    c1.box(1.38, 0.14, 0.85, x=0, y=2.24, z=2.04, mat="theme_roof", rot=(0.24, 0, 0), bevel=0.02)
    c1.strut((-0.58, 1.78, 1.68), (-0.58, 2.16, 2.34), 0.055, 0.055, segs=6, mat="timber")
    c1.strut((0.58, 1.78, 1.68), (0.58, 2.16, 2.34), 0.055, 0.055, segs=6, mat="timber")
    c1.box(0.18, 0.24, 0.18, x=0.58, y=2.02, z=1.82, mat="lantern", bevel=0.015)
    # Shuttered glowing mullioned windows + flower boxes (front & sides)
    for wx in (-1.18, 1.18):
        c1.box(0.78, 0.88, 0.10, x=wx, y=1.72, z=1.66, mat="cream", bevel=0.015)
        c1.box(0.60, 0.70, 0.08, x=wx, y=1.72, z=1.70, mat="window")
        c1.box(0.055, 0.72, 0.06, x=wx, y=1.72, z=1.74, mat="timber")
        c1.box(0.62, 0.055, 0.06, x=wx, y=1.72, z=1.74, mat="timber")
        for sd in (-1, 1):
            c1.box(0.22, 0.82, 0.06, x=wx + sd * 0.48, y=1.72, z=1.68, mat="theme_accent", bevel=0.01)
        # Flower box under front windows
        c1.box(0.92, 0.26, 0.34, x=wx, y=1.18, z=1.82, mat="plank_b", bevel=0.02)
        for fi in range(3):
            c1.ico(0.13, 1, x=wx - 0.24 + fi * 0.24, y=1.38, z=1.84, mat="flower_pink" if fi % 2 else "leaf")
    for sx in (-1.90, 1.90):
        c1.box(0.10, 0.86, 0.78, x=sx, y=1.72, z=0, mat="cream", bevel=0.015)
        c1.box(0.08, 0.68, 0.60, x=sx + (0.03 if sx > 0 else -0.03), y=1.72, z=0, mat="window")
    c1.finalize()

    # 10g. Two-Story Medieval Manor Cottage (cottage_b: stone lower + timber-jetty upper)
    c2 = MeshBuilder("cottage_b", pal)
    # Stone ground floor + heavy base plinth
    c2.box(4.25, 0.50, 3.85, x=0, y=0.25, z=0, mat="stone_plinth", bevel=0.05)
    c2.box(3.80, 2.05, 3.40, x=0, y=1.50, z=0, mat="stone_plinth", bevel=0.04)
    # Cantilevered overhanging upper timber-framed story (jetty)
    c2.box(4.30, 0.24, 3.90, x=0, y=2.62, z=0, mat="timber_dark", bevel=0.025)
    c2.box(4.22, 2.05, 3.82, x=0, y=3.74, z=0, mat="theme_stone", bevel=0.04)
    for tx in (-2.10, -0.72, 0.72, 2.10):
        for tz in (-1.90, 1.90):
            c2.box(0.16, 2.08, 0.16, x=tx, y=3.74, z=tz, mat="timber", bevel=0.012)
    for ty in (2.82, 3.74, 4.72):
        c2.box(4.32, 0.14, 3.92, x=0, y=ty, z=0, mat="timber", bevel=0.012)
    # Steep hipped/pitched roof + decorative ridge crest & gilded finial
    c2.cone(3.55, 2.65, segs=4, x=0, y=6.08, z=0, mat="theme_roof", rot=(0, math.pi / 4, 0), scale=(1.08, 1.0, 0.98))
    c2.sphere(0.18, 10, 8, x=0, y=7.46, z=0, mat="gold")
    # Tall side stone chimney
    c2.box(0.74, 4.80, 0.74, x=2.05, y=3.65, z=-0.75, mat="stone_plinth", bevel=0.04)
    c2.box(0.92, 0.22, 0.92, x=2.05, y=6.12, z=-0.75, mat="terra_dark", bevel=0.025)
    c2.cyl(0.18, 0.22, 0.40, segs=10, x=2.05, y=6.42, z=-0.75, mat="terra", bevel=0.02)
    # Arched front door & stoop
    c2.box(1.36, 0.24, 0.80, x=0, y=0.12, z=2.05, mat="stone_plinth", bevel=0.03)
    c2.box(0.92, 1.62, 0.18, x=0, y=1.32, z=1.72, mat="timber_dark", bevel=0.02)
    c2.box(0.76, 1.46, 0.12, x=0, y=1.30, z=1.78, mat="plank_a", bevel=0.02)
    c2.box(0.20, 0.26, 0.20, x=-0.65, y=2.05, z=1.88, mat="lantern", bevel=0.015)
    # Glowing upper & lower windows
    for wx in (-1.28, 1.28):
        c2.box(0.72, 0.80, 0.10, x=wx, y=1.55, z=1.72, mat="cream", bevel=0.015)
        c2.box(0.54, 0.62, 0.08, x=wx, y=1.55, z=1.76, mat="window")
        c2.box(0.84, 0.92, 0.10, x=wx, y=3.74, z=1.92, mat="cream", bevel=0.015)
        c2.box(0.66, 0.74, 0.08, x=wx, y=3.74, z=1.96, mat="window")
        for sd in (-1, 1):
            c2.box(0.22, 0.84, 0.06, x=wx + sd * 0.52, y=3.74, z=1.94, mat="theme_accent", bevel=0.01)
    c2.box(0.84, 0.92, 0.10, x=0, y=3.74, z=1.92, mat="cream", bevel=0.015)
    c2.box(0.66, 0.74, 0.08, x=0, y=3.74, z=1.96, mat="window")
    c2.finalize()

    export_glb("nature_props.glb")


if __name__ == "__main__":
    generate_castle_body()
    generate_castle_damage()
    generate_castle_windmill()
    generate_castle_legs()
    generate_weapons()
    generate_enemy_checkpost()
    generate_enemy_watchtower()
    generate_enemy_boss()
    generate_special_enemies()
    generate_mountains()
    generate_nature_props()
    print("ALL BLENDER MODELS GENERATED SUCCESSFULLY.")
