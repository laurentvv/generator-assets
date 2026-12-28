# -*- coding: utf-8 -*-
"""
Outfit workflow: 100% automated PBR outfit generation for MakeHuman / Godot 4 characters.
Generates seamless PBR textures (Albedo + Normal + Roughness) with local AI (Flux.1 / SDXL)
and applies them directly onto the character's 3D clothes in Blender without any manual action.
"""

import os
from typing import Any, Dict

from core.config import DEFAULT_OUTPUT_DIR, slugifier_texte
from core.diffusion import generer_image_vulkan
from core.image_ops import generer_normal_map
from core.llm import construire_prompt_coherant
from core.blender_ops import trouver_blender
from core.mpfb_ops import blender_force_opaque_materials_snippet
from core.process import run_engine
from workflows.base import BaseWorkflow, WorkflowRegistry

@WorkflowRegistry.register
class OutfitWorkflow(BaseWorkflow):
    name = "outfit"
    description = "100% automatic PBR outfit generation (fabrics/leathers) for 3D characters"

    emoji = "👔"

    # CLI declarations (audit §2.2, migration from the flat table of cli/parser.py:
    # help/defaults taken as-is, unchanged surface). --character is shared
    # with character_makeup: it lives here, first user in the registry.
    # --blend-file (shared) lives in character_makeup.
    PARAMETRES = [
        dict(flags=("--character",), default="marc_novice",
             help="Name of the target character (outfit, character_makeup workflows)."),
        dict(flags=("--top",), default="rustic medieval beige burlap tunic fabric",
             help="Fabric/material description for the top/tunic (outfit workflow)."),
        dict(flags=("--shoes",), default="worn dark brown medieval leather shoes texture",
             help="Material description for the shoes/boots (outfit workflow)."),
    ]

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        char_name = params.get("character", "marc_novice")
        top_prompt = params.get("top", "rustic medieval beige burlap tunic fabric")
        shoes_prompt = params.get("shoes", "worn dark brown medieval leather shoes texture")
        # NB: the CLI and the interactive console pass the "blend_file" key
        blend_file = params.get("blend_file") or params.get("blend") or os.path.join(DEFAULT_OUTPUT_DIR, f"{char_name}.blend")
        glb_file = os.path.join(DEFAULT_OUTPUT_DIR, f"{char_name}.glb")
        render_file = os.path.join(DEFAULT_OUTPUT_DIR, f"{char_name}_beauty_render.png")

        text_dir = os.path.join(DEFAULT_OUTPUT_DIR, "textures", char_name)
        os.makedirs(text_dir, exist_ok=True)

        self.log(f"🚀 Automatic PBR outfit generation for '{char_name}'...")

        # 1. Albedo + Normal + Roughness generation for the Torso / Tunic
        self.log(f"🎨 [1/3] Fabric generation for the top: '{top_prompt}'...")
        top_slug = slugifier_texte(top_prompt)[:20]
        top_albedo_path = os.path.join(text_dir, f"top_{top_slug}_albedo.png")
        top_norm_path = os.path.join(text_dir, f"top_{top_slug}_normal.png")

        sans_llm = params.get("sans_llm", params.get("no_llm", True))

        if not os.path.exists(top_albedo_path):
            prompt_top = construire_prompt_coherant(
                concept=top_prompt,
                type_asset="tile",
                llama_cli=self.config.get("llama_cli"),
                llm_model=self.config.get("llm_model"),
                style_anchor="seamless texture, macro fabric weave pattern, top-down flat lighting, clean repeatable cloth texture, photorealistic",
                custom_cadrage="seamless repeatable tile texture",
                sans_llm=sans_llm
            )
            img_top = generer_image_vulkan(
                prompt=prompt_top,
                sd_cli=self.config.get("sd_cli"),
                sd_model=self.config.get("sd_model"),
                clip_l=self.config.get("clip_l"),
                t5xxl=self.config.get("t5xxl"),
                vae=self.config.get("vae"),
                backend=self.config.get("backend"),
                width=1024,
                height=1024,
                steps=20,
                circular=True
            )
            img_top.save(top_albedo_path, "PNG")
            norm_top = generer_normal_map(img_top, strength=3.0)
            norm_top.save(top_norm_path, "PNG")

        # 2. Albedo + Normal generation for the Shoes
        self.log(f"👢 [2/3] Material generation for the shoes: '{shoes_prompt}'...")
        shoes_slug = slugifier_texte(shoes_prompt)[:20]
        shoes_albedo_path = os.path.join(text_dir, f"shoes_{shoes_slug}_albedo.png")
        shoes_norm_path = os.path.join(text_dir, f"shoes_{shoes_slug}_normal.png")

        if not os.path.exists(shoes_albedo_path):
            prompt_shoes = construire_prompt_coherant(
                concept=shoes_prompt,
                type_asset="tile",
                llama_cli=self.config.get("llama_cli"),
                llm_model=self.config.get("llm_model"),
                style_anchor="seamless texture, rough worn brown leather texture, top-down flat lighting, clean repeatable surface, photorealistic",
                custom_cadrage="seamless repeatable tile texture",
                sans_llm=sans_llm
            )
            img_shoes = generer_image_vulkan(
                prompt=prompt_shoes,
                sd_cli=self.config.get("sd_cli"),
                sd_model=self.config.get("sd_model"),
                clip_l=self.config.get("clip_l"),
                t5xxl=self.config.get("t5xxl"),
                vae=self.config.get("vae"),
                backend=self.config.get("backend"),
                width=1024,
                height=1024,
                steps=20,
                circular=True
            )
            img_shoes.save(shoes_albedo_path, "PNG")
            norm_shoes = generer_normal_map(img_shoes, strength=3.0)
            norm_shoes.save(shoes_norm_path, "PNG")

        # 3. 100% automatic application in Blender
        self.log("🔨 [3/3] Applying the PBR shaders in Blender...")
        blender_bin = trouver_blender()
        if not blender_bin:
            raise RuntimeError("Blender executable not found.")

        script_blender = f"""# -*- coding: utf-8 -*-
import bpy, os

blend_file = r"{os.path.abspath(blend_file)}"
if os.path.exists(blend_file):
    bpy.ops.wm.open_mainfile(filepath=blend_file)

def apply_pbr_material(obj_part_name, albedo_file, normal_file, uv_scale, roughness_val):
    obj = next((o for o in bpy.data.objects if obj_part_name.lower() in o.name.lower()), None)
    if not obj:
        print(f"⚠️ Object {{obj_part_name}} not found in the scene.")
        return

    mat_name = f"PBR_{{obj.name}}"
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new('ShaderNodeOutputMaterial')
    out_node.location = (400, 0)

    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Roughness'].default_value = roughness_val
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])

    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-700, 0)

    mapping = nodes.new('ShaderNodeMapping')
    mapping.location = (-500, 0)
    mapping.inputs['Scale'].default_value = (uv_scale, uv_scale, uv_scale)
    links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])

    if os.path.exists(albedo_file):
        tex_alb = nodes.new('ShaderNodeTexImage')
        tex_alb.location = (-250, 100)
        tex_alb.image = bpy.data.images.load(albedo_file)
        links.new(mapping.outputs['Vector'], tex_alb.inputs['Vector'])
        links.new(tex_alb.outputs['Color'], bsdf.inputs['Base Color'])

    if os.path.exists(normal_file):
        tex_n = nodes.new('ShaderNodeTexImage')
        tex_n.location = (-250, -200)
        tex_n.image = bpy.data.images.load(normal_file)
        tex_n.image.colorspace_settings.name = 'Non-Color'
        links.new(mapping.outputs['Vector'], tex_n.inputs['Vector'])

        norm_node = nodes.new('ShaderNodeNormalMap')
        norm_node.location = (-50, -200)
        links.new(tex_n.outputs['Color'], norm_node.inputs['Color'])
        links.new(norm_node.outputs['Normal'], bsdf.inputs['Normal'])

    obj.data.materials.clear()
    obj.data.materials.append(mat)
    print(f"✅ PBR material applied on {{obj.name}}")

apply_pbr_material("worksuit", r"{os.path.abspath(top_albedo_path)}", r"{os.path.abspath(top_norm_path)}", 4.0, 0.85)
apply_pbr_material("shoes", r"{os.path.abspath(shoes_albedo_path)}", r"{os.path.abspath(shoes_norm_path)}", 3.0, 0.70)

bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=blend_file)
print(f"💾 Blender scene saved: {{blend_file}}")

{blender_force_opaque_materials_snippet()}

# GLB export for Godot
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(
    filepath=r"{os.path.abspath(glb_file)}",
    export_format='GLB',
    use_selection=True,
    export_apply=False,
    export_materials='EXPORT',
    export_yup=True
)
print(f"🎮 Godot GLB exported: {glb_file}")
"""
        res = run_engine([blender_bin, "--background", "--python-expr", script_blender],
                         check=False, timeout=1800, etiquette="blender outfit")
        self.log(res.stdout)
        if res.returncode != 0:
            raise RuntimeError(f"Blender outfit update failed (exit {res.returncode}): {res.stderr or res.stdout}")
        if not os.path.isfile(glb_file) or os.path.getsize(glb_file) == 0:
            raise FileNotFoundError(f"Expected GLB output not produced or empty: {glb_file}")

        # 4. Cycles validation render
        from scripts.character_pipeline import etape_3_rendre_validation
        etape_3_rendre_validation(blender_bin, glb_file, render_file)

        self.log(f"🎉 Outfit generated and applied successfully for '{char_name}'!")
        return {
            "blend": blend_file,
            "glb": glb_file,
            "render": render_file,
            "top_albedo": top_albedo_path,
            "shoes_albedo": shoes_albedo_path
        }
