"""
Registration of the 2D & 3D workflows.

Each module `workflows/<name>.py` declares its class(es) via
`@WorkflowRegistry.register`. Imports are driven by the ordered list
`_MODULES_ORDONNES`: it sets the order of the interactive menu and of
`--list-workflows`. Any new unlisted module is discovered automatically
(pkgutil) and registered at the end of the list — a workflow can no longer
be missing from the registry due to a forgotten import.
"""

import importlib
import pkgutil

from workflows.base import BaseWorkflow, WorkflowRegistry

_MODULES_ORDONNES = [
    "generate", "qwen_image", "moss_image", "upscale", "miniature", "carte_fin", "icone_jeu", "titre_anime", "image_vers_svg", "image_vers_pbr", "prepa_i2v", "filigrane_batch",
    "doc_texte", "classeur_donnees", "planche_pdf", "maquette_ui", "photo_develop", "son_convertir", "spritesheet", "alpha_qa", "variations", "tileable", "pixelart",
    "batch", "material3d", "skybox", "turnaround3d", "mesh3d", "mesh_ia", "rembg",
    "flowmap", "ui_9slice", "voxel3d", "autotile_pack", "rife_interp", "vfx_flipbook", "gif_export",
    "rpg_portrait", "sfx", "sfx_track", "ip_adapter", "anim_loop", "pose_control", "face_depth", "tts_dialogue",
    "audio_ambience", "music_bg", "beat_sync", "voix_off", "voix_robot", "voix_perso", "lfm3_tts", "chanson", "musique_adn", "musique_ace_music",
    "musique_essence", "retrait_voix", "outfit", "video", "video_vace", "video_s2v", "video_multishot", "h3_ref2va", "monoplan_ia", "open_water",
    "makehuman_clothes", "character_makeup", "asset_blendkit", "audio_upscale", "audio_restaure", "ocr_pdf", "rapport_deck", "projet_montage",
    "animal_godot", "acestep_cover", "audio_repaint", "voix_conversion", "cpp_3d_styles",
]

_decouverts = sorted(
    m.name for m in pkgutil.iter_modules(__path__)
    if m.name not in _MODULES_ORDONNES and not m.name.startswith("_")
)
for _nom in _MODULES_ORDONNES + _decouverts:
    importlib.import_module(f"workflows.{_nom}")

# Historical named exports: complete list by construction (includes classes
# forgotten from the old __all__, e.g. AnimalGodotWorkflow).
__all__ = ["BaseWorkflow", "WorkflowRegistry"] + [
    cls.__name__ for cls in WorkflowRegistry._workflows.values()
]


def __getattr__(nom: str):
    """Resolves the legacy `from workflows import XWorkflow` imports via the registry."""
    for cls in WorkflowRegistry._workflows.values():
        if cls.__name__ == nom:
            return cls
    raise AttributeError(f"module 'workflows' has no attribute '{nom}'")
