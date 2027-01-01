#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Global configuration, default paths, LoRA and upscaler management.
"""

import os
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional

# Repository root (parent of core/) — reference for .env and relative paths.
RACINE_DEPOT = Path(__file__).resolve().parents[1]


def charger_env(chemin: Optional[Path] = None) -> None:
    """Loads a .env file into os.environ WITHOUT overwriting already-set variables.

    Supported format: KEY=VALUE (one per line), optional 'export ' prefix,
    single/double quotes stripped, blank lines and # comments ignored.
    Priority: shell environment variable > .env > this module's defaults
    (see .env.example at the repository root).
    """
    fichier = Path(chemin) if chemin else RACINE_DEPOT / ".env"
    if not fichier.is_file():
        return
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith("export "):
            ligne = ligne[len("export "):]
        cle, separateur, valeur = ligne.partition("=")
        if not separateur:
            continue
        cle = cle.strip()
        valeur = valeur.strip().strip('"').strip("'")
        os.environ.setdefault(cle, valeur)


# Optional .env at the repository root — loaded BEFORE reading the variables below.
charger_env()

# Executable paths
DEFAULT_LLAMA_CLI = os.getenv("LLAMA_CLI_PATH", r"C:\llama.cpp\llama-cli.exe")
DEFAULT_SD_CLI = os.getenv("SD_CLI_PATH", r"C:\SD\sd-cli.exe")
# Per-family video-build pin: since 2026-10-23 it resolves to the SAME main build
# (master-995+) — upstream #2181 (ggml small-BAR heap mask) fixed the MiniMax-H3
# OOM (#1976) AND cleared the LTX-2.5 workspace refusal; both 65 f production
# routes (video_multishot T2V + monoplan_ia I2V) re-validated on 995 that evening.
# The constant stays as a re-pin point: any future video-only regression can pin
# LTX routes back to a parallel build here (env SD_CLI_LTX_PATH) without touching
# the image path. The C:\SD-6b3edaa parallel build (master-841) is retired from
# production (kept on disk).
DEFAULT_SD_CLI_LTX = os.getenv("SD_CLI_LTX_PATH", r"C:\SD\sd-cli.exe")
DEFAULT_SD_DIR = os.getenv("SD_DIR", r"C:\SD")
DEFAULT_SD_SOURCE_DIR = os.getenv("SD_SOURCE_DIR", r"C:\GIT\stable-diffusion.cpp")
DEFAULT_AUDIOCPP_CLI = os.getenv("AUDIOCPP_PATH", r"C:\audio-cpp\audiocpp_cli.exe")
# Headless ComfyUI install (source checkout + .venv) used by image_vers_pbr to
# drive the ComfyUI-PBR-Material-Generator node through the real HTTP API.
# The PBR node runs pure tensor math: the workflow launches the server in
# --cpu mode by default (no VRAM contention with the C++ engines).
DEFAULT_COMFYUI_DIR = os.getenv("COMFYUI_DIR", r"C:\ComfyUI")
DEFAULT_COMFYUI_PYTHON = os.getenv("COMFYUI_PYTHON", r"C:\ComfyUI\.venv\Scripts\python.exe")
# Shared eSpeak-ng runtime for kokoro_tts on the release audio.cpp binary —
# the release zips ship no espeak (MEMORY_BANK §1.21): the binary loads the
# DLL only through these env vars (same paths as the ai-doc2video bridge,
# installed 2026-11-05).
AUDIOCPP_ESPEAK_LIBRARY = os.getenv(
    "AUDIOCPP_ESPEAK_LIBRARY",
    r"C:\IA\espeak-ng-loader\lib\espeakng_loader\espeak-ng.dll",
)
AUDIOCPP_ESPEAK_DATA = os.getenv(
    "AUDIOCPP_ESPEAK_DATA",
    r"C:\IA\espeak-ng-loader\lib\espeakng_loader\espeak-ng-data",
)


def _detecter_ffmpeg() -> str:
    """ffmpeg 9 (C:\\ffmpeg\\dist) first, then the older Amuse build, then PATH."""
    candidats = [
        r"C:\ffmpeg\dist\bin\ffmpeg.exe",
        r"C:\Program Files\Amuse\ffmpeg.exe",
    ]
    for c in candidats:
        if os.path.exists(c):
            return c
    return "ffmpeg"


DEFAULT_FFMPEG = os.getenv("FFMPEG_PATH", _detecter_ffmpeg())


def ffmpeg() -> str:
    """Absolute path of the machine ffmpeg (FFMPEG_PATH override, else auto-detected)."""
    return DEFAULT_FFMPEG

# Base folders and models
DEFAULT_MODEL_DIR = os.getenv("MODEL_DIR", r"C:\Modeles_LLM")

# Cold-storage tier: dormant/validated-but-idle model families live on the D:
# mirror (external USB 3.0 HDD — cold loads are slow, 10-11 lesson, so only the
# C: NVMe carries the hot production paths; user rule 2026-11-13). The resolvers
# and the moved-file defaults below search MODEL_DIRS in order: C: first so a
# model present on both keeps the fast path.
MODEL_DIRS = [DEFAULT_MODEL_DIR, r"D:\Modeles_LLM"]


def chercher_fichier_modele(nom: str) -> str:
    """Absolute path of a model file searched across MODEL_DIRS (first existing hit)."""
    for d in MODEL_DIRS:
        p = os.path.join(d, nom)
        if os.path.exists(p):
            return p
    return os.path.join(MODEL_DIRS[0], nom)


DEFAULT_LLM_MODEL = os.getenv("LLM_MODEL_PATH", os.path.join(DEFAULT_MODEL_DIR, "LFM2.5-8B-A1B-Q6_K.gguf"))
DEFAULT_SD_MODEL = os.getenv("SD_MODEL_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf"))
DEFAULT_CLIP_L = os.getenv("SD_CLIP_L_PATH", chercher_fichier_modele("clip_l.safetensors"))
DEFAULT_T5XXL = os.getenv("SD_T5XXL_PATH", os.path.join(DEFAULT_MODEL_DIR, "t5xxl_fp16.safetensors"))
DEFAULT_VAE = os.getenv("SD_VAE_PATH", os.path.join(DEFAULT_MODEL_DIR, "ae.safetensors"))
# ControlNet OpenPose SDXL (validated recipe 2026-09-26, MEMORY_BANK §1.29: juggernautXL + xinsir)
DEFAULT_CONTROLNET_POSE = os.getenv("SD_CONTROLNET_POSE_PATH", chercher_fichier_modele("controlnet_openpose_sdxl_xinsir.safetensors"))
# ControlNet++ Union SDXL ProMax (Apache-2.0, openpose/depth/scribble/canny/normal/segment/tile/repaint)
DEFAULT_CONTROLNET_UNION = os.getenv("SD_CONTROLNET_UNION_PATH", chercher_fichier_modele("controlnet_union_sdxl_promax.safetensors"))
DEFAULT_SDXL_MODEL = os.getenv("SD_XL_MODEL_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf"))
# Split SDXL stack for GGUF checkpoints (a GGUF carries the UNet only: separate
# TE/VAE weights are required). face_depth recipe validated 2026-11-29 (MEMORY_BANK 1.7z):
# Juggernaut-XL-v9 Q8_0 + ControlNet++ Union ProMax depth.
DEFAULT_CLIP_G = os.getenv("SD_CLIP_G_PATH", chercher_fichier_modele("clip_g.safetensors"))
DEFAULT_SDXL_VAE = os.getenv("SD_SDXL_VAE_PATH", chercher_fichier_modele("sdxl_vae.safetensors"))
DEFAULT_SDXL_GGUF = os.getenv("SD_SDXL_GGUF_PATH", chercher_fichier_modele("juggernaut-xl-v9-Q8_0.gguf"))
# Face3D depth-pass assets (mediapipe FaceLandmarker + canonical 478-pt mesh), used by the
# face_depth workflow. Both files auto-download on first run (see core/face_depth.py).
DEFAULT_FACE3D_DIR = os.getenv("FACE3D_DIR", os.path.join(DEFAULT_MODEL_DIR, "face3d"))
FACE3D_LANDMARKER_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
FACE3D_CANONICAL_URL = "https://raw.githubusercontent.com/yedp123/ComfyUI-Yedp-Face3D/main/assets/canonical_face.json"

# Qwen-Image-2.1 (7B DiT GGUF, Vulkan — support sd-cli #2032/#2035, master-908+).
# ⚠️ Qwen RESEARCH license: personal / non-commercial use ONLY. The VAE is
# dedicated (NOT interchangeable with Qwen-Image 1.0 nor Wan 2.2 — pinned doc
# scratch/upstream_docs/sd-cli_qwen-image-21/). Validated recipe: MEMORY_BANK §1.39.
DEFAULT_QWEN_IMAGE21_MODEL = os.getenv(
    "QWEN_IMAGE21_MODEL_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf")
)
DEFAULT_QWEN_IMAGE21_LLM = os.getenv(
    "QWEN_IMAGE21_LLM_PATH", os.path.join(DEFAULT_MODEL_DIR, "Qwen3VL-8B-Instruct-Q4_K_M.gguf")
)
DEFAULT_QWEN_IMAGE21_VAE = os.getenv(
    "QWEN_IMAGE21_VAE_PATH", os.path.join(DEFAULT_MODEL_DIR, "qwen_image_2.1_vae_bf16.safetensors")
)
# Turbo variant (official 8-step distilled checkpoint, CFG 1) — USER VALIDATED
# 2026-10-11 ("Atomic très bien"): AtomicChat sd.cpp-native Q8_0 quant, clean
# layout (no f32 boot penalty, 123 s/image measured vs 962 s base). Same TE +
# VAE as the base model. The distilled checkpoint has ONE validated sampling
# schedule — the 8-step custom sigmas below (from the checkpoint's
# model_index.json schedule); other schedules are not evaluated upstream.
DEFAULT_QWEN_IMAGE21_TURBO_MODEL = os.getenv(
    "QWEN_IMAGE21_TURBO_MODEL_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf")
)
DEFAULT_QWEN_IMAGE21_LLM_VISION = os.getenv(
    "QWEN_IMAGE21_LLM_VISION_PATH",
    chercher_fichier_modele("mmproj-Qwen3VL-8B-Instruct-F16.gguf"),
)
QWEN_IMAGE21_TURBO_SIGMAS = "1.0,0.978453,0.95418,0.926626,0.89508,0.845148,0.704534,0.414568,0.0"

# MOSS-Image-SFT (OpenMOSS, 5.1B DiT flow-matching, Apache-2.0) — pipeline
# USER VALIDATED 2026-10-24 ("Moss parfait oui", MEMORY_BANK §1.45): sd-cli
# arch `moss_image` (since master-973), text encoder Qwen3.5-9B Q8_0 + external
# tokenizer + flux2 VAE. Defaults resolve via chercher_fichier_modele
# (MODEL_DIRS, C: first) so files can move between the C:/D: tiers without
# code edits; the moss/Qwen weights were removed in the 11-28/29 triage
# (MEMORY_BANK 1.7z) — these defaults degrade to the chroma1-hd family via
# sd-cli arch detection (PR #59).
DEFAULT_MOSS_IMAGE_MODEL = os.getenv(
    "MOSS_IMAGE_MODEL_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf")
)
DEFAULT_MOSS_IMAGE_LLM = os.getenv(
    "MOSS_IMAGE_LLM_PATH", chercher_fichier_modele("Qwen3.5-9B-Q8_0.gguf")
)
DEFAULT_MOSS_IMAGE_VAE = os.getenv(
    "MOSS_IMAGE_VAE_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf")
)
DEFAULT_MOSS_IMAGE_TOKENIZER = os.getenv(
    "MOSS_IMAGE_TOKENIZER_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf")
)
# Distilled 4-step LoRA (lvladikov/MOSS-SFT-Distill-4step-LoRA, Apache-2.0, rank 64,
# chk00030000, sha256 51fb026b verified vs upstream checkpoint_info.md) — USER VALIDATED
# 2026-11-24 ("VALIDÉ", VALIDATION_20261124 card 2): CFG 1.0, strength 1.0 STRICT,
# 97 s vs 2102 s base50 (÷21), typo word-perfect, richer composition — promoted DEFAULT
# of the moss_image workflow; --no-lora restores the 50-step CFG-3 teacher recipe.
# Note: the model default above was briefly MOSS-Image-SFT-UD-Q4_K_XL.gguf (11-22 sweep
# drift, never the validated base) — restored to the §1.45 Q8_0 on 2026-11-24.
DEFAULT_MOSS_IMAGE_LORA = os.getenv(
    "MOSS_IMAGE_LORA_PATH", chercher_fichier_modele("chroma1-hd-Q8_0.gguf")
)

# LFM3-Audio-2B text-to-speech (LiquidAI, arch `lfm3`, LFM Open License v1.0) —
# pipeline USER VALIDATED 2026-10-28 ("voix parfaite", MEMORY_BANK §1.48):
# llama.cpp `llama-tts` (support since master d05706b; the official release
# b11936 predates the LFM3 merges — keep the local build until >= b11937).
# Defaults resolve via chercher_fichier_modele (MODEL_DIRS, C: first) so the
# TTS pair can live on either tier (historical user rule 2026-10-28 kept the
# Liquid models on D:; env-overridable paths).
DEFAULT_LLAMA_TTS = os.getenv("LLAMA_TTS_PATH", r"C:\llama.cpp\llama-tts.exe")
DEFAULT_INDEXTTS25_MODEL = os.getenv(
    "INDEXTTS25_MODEL_PATH", r"C:\Modeles_LLM\IndexTTS2.5-GGUF\index-tts2_5-q8_0.gguf"
)
DEFAULT_LFM3_TTS_MODEL = os.getenv(
    "LFM3_TTS_MODEL_PATH", chercher_fichier_modele("LFM3-Audio-2B-Q8_0.gguf")
)
DEFAULT_LFM3_TTS_MMPROJ = os.getenv(
    "LFM3_TTS_MMPROJ_PATH", chercher_fichier_modele("mmproj-LFM3-Audio-2B-Q8_0.gguf")
)
# Qwen-Image-Edit-2511 kit (identity edit path, §1.55/§1.56) — the dance-sheet
# dual-ref chain runs on it (NVMe mirror per the 10-11 lesson). The original
# 20B VAE differs from the Qwen-Image-2.1 one.
DEFAULT_QWEN_IMAGE_EDIT2511_MODEL = os.getenv(
    "QWEN_IMAGE_EDIT2511_MODEL_PATH",
    r"C:\Modeles_LLM\Qwen-Image-Edit-2511\qwen-image-edit-2511-Q3_K_M.gguf",
)
DEFAULT_QWEN_IMAGE_EDIT2511_LLM = os.getenv(
    "QWEN_IMAGE_EDIT2511_LLM_PATH",
    r"C:\Modeles_LLM\Qwen-Image-Edit-2511\Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf",
)
DEFAULT_QWEN_IMAGE_EDIT2511_VISION = os.getenv(
    "QWEN_IMAGE_EDIT2511_VISION_PATH",
    r"C:\Modeles_LLM\Qwen-Image-Edit-2511\mmproj-F16.gguf",
)
DEFAULT_QWEN_IMAGE_EDIT2511_VAE = os.getenv(
    "QWEN_IMAGE_EDIT2511_VAE_PATH", r"C:\Modeles_LLM\qwen_image_vae.safetensors"
)
DEFAULT_QWEN_IMAGE_EDIT2511_LORA_DIR = os.getenv(
    "QWEN_IMAGE_EDIT2511_LORA_DIR", r"C:\Modeles_LLM\Qwen-Image-Edit-2511\loras"
)

# Local OCR engine — openbmb MiniCPM-OCR-1.0 (1.3B specialist, Apache-2.0),
# served through llama.cpp `llama-server` (--mmproj). USER VALIDATED 2026-10-28
# (MEMORY_BANK §1.49: EN word-perfect, FR 1-char error off-spec, UI screenshots
# word-perfect; ~4 s/page, ~2 GB VRAM). Server-only on purpose: the mtmd-cli
# cannot disable the model's thinking block, so the transcription only lands
# in `content` with a request-level `reasoning_effort: "none"`.
DEFAULT_LLAMA_SERVER = os.getenv("LLAMA_SERVER_PATH", r"C:\llama.cpp\llama-server.exe")
DEFAULT_MINICPM_OCR_MODEL = os.getenv(
    "MINICPM_OCR_MODEL_PATH", r"C:\Modeles_LLM\MiniCPM-OCR-1_0-Q8_0.gguf"
)
DEFAULT_MINICPM_OCR_MMPROJ = os.getenv(
    "MINICPM_OCR_MMPROJ_PATH", r"C:\Modeles_LLM\mmproj-MiniCPM-OCR-1_0-f16-4x.gguf"
)

# Raster->SVG vectorizer - baidu/Unlimited-SVG (DeepSeek-OCR base, 3.3B MoE /
# 0.5B active per token, MIT) via llama.cpp `llama-server` (--mmproj).
# GGUF: markldn/Unlimited-SVG-GGUF (Q8_0 + mmproj F16, gguf-radar 2/2 CLEAN
# 2026-12-03). USER VALIDATED 2026-12-03 (MEMORY_BANK §1.73): faithful
# stylized vectorization at >=1024 px long side + temp 0.1-0.3; precise
# multi-sided polygon icons NOT reliable (use craft vectorcraft instead).
# Master copy D:\Modeles_LLM\unlimited-svg, hot cache C:\ (triage 11-22).
DEFAULT_USVG_MODEL = os.getenv(
    "USVG_MODEL_PATH", r"C:\Modeles_LLM\unlimited-svg\Unlimited-SVG-Q8_0.gguf"
)
DEFAULT_USVG_MMPROJ = os.getenv(
    "USVG_MMPROJ_PATH", r"C:\Modeles_LLM\unlimited-svg\mmproj-Unlimited-SVG-F16.gguf"
)

# Video models (Wan 2.1 / Wan 2.2, LTX-2.3 / LTX-2.5, MiniMax-H3)
DEFAULT_WAN_MODEL = os.getenv("WAN_MODEL_PATH", os.path.join(DEFAULT_MODEL_DIR, "wan2.1-t2v-1.3b-q8_0.gguf"))
DEFAULT_WAN_VAE = os.getenv("WAN_VAE_PATH", chercher_fichier_modele("wan_2.1_vae.safetensors"))
DEFAULT_WAN_T5XXL = os.getenv("WAN_T5XXL_PATH", chercher_fichier_modele("umt5-xxl-encoder-Q8_0.gguf"))

# MiniMax-H3 Ref2VA video models (video+audio reference → generated video, webm output with audio).
# ⚠️ The ref2va DiT is DISTINCT from fl2va (T2VA/I2VA) — source: leejet/MiniMax-H3-GGUF
# (the MiniMax-AI/MiniMax-H3-GGUF repo is gated). Validated recipe: MEMORY_BANK §1.16.
DEFAULT_H3_REF2VA_MODEL = os.getenv(
    "H3_REF2VA_MODEL_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "minimax_h3_ref2va_pruned-Q4_K_M.gguf"),
)
DEFAULT_H3_VIDEO_VAE = os.getenv(
    "H3_VIDEO_VAE_PATH", os.path.join(DEFAULT_MODEL_DIR, "minimax_h3_video_vae_fp16.safetensors")
)
DEFAULT_H3_AUDIO_VAE = os.getenv(
    "H3_AUDIO_VAE_PATH", os.path.join(DEFAULT_MODEL_DIR, "minimax_h3_audio_vae_fp32.safetensors")
)
DEFAULT_H3_LLM = os.getenv(
    "H3_LLM_PATH", os.path.join(DEFAULT_MODEL_DIR, "qwen3vl_32b_minimax_h3-Q2_K_M.gguf")
)
# Ref2VA turbo LoRA (20→8 step distillation, HF lightx2v/Minimax-h3-Turbo — take the
# NON `_comfyui_` variant). Recipe user-VALIDATED on 2026-09-09: sampling −64%,
# total −46%, quality and reference match ≥ baseline (name without .safetensors extension).
DEFAULT_H3_REF2VA_TURBO_LORA = os.getenv(
    "H3_REF2VA_TURBO_LORA", "minimax_h3_ref2v_turbo_8step_v1.0_768p_bf16"
)
DEFAULT_H3_FL2VA_MODEL = os.getenv(
    "H3_FL2VA_MODEL_PATH",
    chercher_fichier_modele("minimax_h3_fl2va_pruned-Q4_K_M.gguf"),
)

# Wan 2.1 VACE (control-video guidance: pose/depth/skeleton frames lock the motion).
# VALIDATED 2026-10-01 by the user ("très bien") on the distilled LightX2V route:
# 8 steps, 4x faster than the plain 14B VACE Q3_K_S 20-step recipe (REJECTED "nul").
# Recipe: MEMORY_BANK §1.28 — I2V + --control-video, offload + vae-on-cpu mandatory (16 GB).
DEFAULT_VACE_MODEL = os.getenv(
    "VACE_MODEL_PATH",
    chercher_fichier_modele("Wan2.1_14B_LightX2V_StepCfgDistill_VACE-Q3_K_S.gguf"),
)
DEFAULT_VACE_T5XXL = os.getenv(
    "VACE_T5XXL_PATH", chercher_fichier_modele("umt5-xxl-encoder-Q4_K_M.gguf")
)  # VACE validated recipe uses the Q4_K_M umt5 (the plain-Wan default is Q8_0)

# Wan 2.2 S2V (Speech-to-Video: 14B Q4_K_M + wav2vec2_large_english_fp16 + LightX2V 4-step LoRA).
# USER VALIDATED 2026-11-14 at 512x512, 33f @ 16 fps, 4 steps (~24.1 min on NVMe C:).
# Stored on D:\Modeles_LLM when idle — generer_video_s2v_wan temporarily stages D: files onto C: NVMe.
DEFAULT_WAN_S2V_MODEL = os.getenv(
    "WAN_S2V_MODEL_PATH",
    chercher_fichier_modele("Wan2.2-S2V-14B-Q4_K_M.gguf"),
)
DEFAULT_WAN_S2V_AUDIO_ENCODER = os.getenv(
    "WAN_S2V_AUDIO_ENCODER_PATH",
    chercher_fichier_modele("wav2vec2_large_english_fp16.safetensors"),
)
DEFAULT_WAN_S2V_TURBO_LORA = os.getenv(
    "WAN_S2V_TURBO_LORA",
    "lightx2v-Wan2.2-T2V-A14B-4steps-lora-rank64-Seko-V2.0-low_noise",
)

# Music models (MiniMax-Music3 GGUF via audio.cpp + Music Flamingo via llama.cpp)
DEFAULT_MUSIC3_DIR = os.getenv("MUSIC3_MODEL_DIR", chercher_fichier_modele("MiniMax-Music3-GGUF"))
DEFAULT_MUSIC3_LM = os.getenv("MUSIC3_LM_PATH", os.path.join(DEFAULT_MUSIC3_DIR, "language_model_q4_0.gguf"))
# ACE-Step 1.5 Turbo GGUF (bf16) via audio.cpp — monolithic package, MIT licence.
# ⚠️ q8_0 unsupported for this family (planner sampling failure).
DEFAULT_ACESTEP15_DIR = os.getenv("ACESTEP15_MODEL_DIR", os.path.join(DEFAULT_MODEL_DIR, "ACE-Step1.5-GGUF"))
# ACE-Music V1 Flash GGUF via audio.cpp (songs + text2music, ab3 sampler default).
# HF only ships f16 (~9.8 GB) and q4_0 (~4.7 GB) since the 12-12 reorg (#1650);
# q4_0 is the validated local recipe (2026-12-14, user-validated quality).
DEFAULT_ACE_MUSIC_DIR = os.getenv("ACE_MUSIC_MODEL_DIR", os.path.join(DEFAULT_MODEL_DIR, "ACE-Music-V1-Flash-GGUF"))
DEFAULT_ACE_MUSIC_GGUF = os.getenv(
    "ACE_MUSIC_MODEL_PATH",
    os.path.join(DEFAULT_ACE_MUSIC_DIR, "ace-music-v1-flash-q4_0.gguf"),
)

# Procedural C++ look clips (cpp-3d-styles, MIT — upstream read-only clone).
# Render happens on the CPU (software raytracing): the GPU stays free.
DEFAULT_CPP_3D_STYLES_REPO = os.getenv("CPP_3D_STYLES_REPO", r"D:\GIT_EXT\cpp-3d-styles")
DEFAULT_GIT_BASH = os.getenv("GIT_BASH_PATH", r"C:\Program Files\Git\bin\bash.exe")

DEFAULT_SA3_MEDIUM_MODEL = os.getenv(
    "SA3_MEDIUM_MODEL_PATH",
    chercher_fichier_modele(os.path.join("Stable-Audio-3-Medium-GGUF", "stable-audio-3-medium-f16.gguf")),
)
DEFAULT_MEL_ROFORMER_MODEL = os.getenv(
    "MEL_ROFORMER_MODEL",
    chercher_fichier_modele(os.path.join("Mel-Band-RoFormer-GGUF", "mel-band-roformer-q8_0.gguf")),
)
DEFAULT_BS_ROFORMER_MODEL = os.getenv(
    "BS_ROFORMER_MODEL",
    chercher_fichier_modele(os.path.join("BS-RoFormer-ep368-GGUF", "bs-roformer-ep368-q8_0.gguf")),
)
DEFAULT_APOLLO_MODEL = os.getenv(
    "APOLLO_MODEL",
    chercher_fichier_modele(os.path.join("Apollo-GGUF", "apollo-orig.gguf")),
)
DEFAULT_MUSIC_FLAMINGO_DIR = os.getenv("MUSIC_FLAMINGO_DIR", os.path.join(DEFAULT_MODEL_DIR, "music-flamingo"))
DEFAULT_MUSIC_FLAMINGO_LM = os.getenv(
    "MUSIC_FLAMINGO_LM_PATH", os.path.join(DEFAULT_MUSIC_FLAMINGO_DIR, "music-flamingo-hf.Q4_K_M.gguf")
)
DEFAULT_MUSIC_FLAMINGO_MMPROJ = os.getenv(
    "MUSIC_FLAMINGO_MMPROJ_PATH", os.path.join(DEFAULT_MUSIC_FLAMINGO_DIR, "music-flamingo-hf.mmproj-f16.gguf")
)

# Specialized folders for LoRAs and upscalers (search in C:\Modeles_LLM\... then in the local project)
DEFAULT_LORA_DIRS = [
    os.getenv("LORA_DIR", os.path.join(DEFAULT_MODEL_DIR, "loras")),
    os.path.abspath("loras")
]

DEFAULT_UPSCALER_DIRS = [
    os.getenv("UPSCALER_DIR", os.path.join(DEFAULT_MODEL_DIR, "upscalers")),
    os.path.abspath("upscalers"),
    DEFAULT_MODEL_DIR
]

DEFAULT_ESRGAN_MODEL = os.getenv(
    "SD_ESRGAN_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "upscalers", "RealESRGAN_x4plus_anime_6B.pth")
)
DEFAULT_SEEDVR2_MODEL = os.getenv(
    "SEEDVR2_MODEL_PATH",
    chercher_fichier_modele(os.path.join("SeedVR2", "seedvr2_3b_int8_convrot.safetensors")),
)
DEFAULT_SEEDVR2_VAE = os.getenv(
    "SEEDVR2_VAE_PATH",
    chercher_fichier_modele(os.path.join("SeedVR2", "seedvr2_ema_vae_fp16.safetensors")),
)
DEFAULT_LTX_SPATIAL_UPSCALER = os.getenv(
    "LTX_SPATIAL_UPSCALER_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "upscalers", "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"),
)

# Specialized ONNX models (Segmentation, PBR, Animation)
DEFAULT_ONNX_DIRS = [
    os.getenv("ONNX_DIR", os.path.join(DEFAULT_MODEL_DIR, "onnx")),
    os.path.abspath("models"),
    os.path.join(DEFAULT_MODEL_DIR, "segmentation"),
    os.path.join(DEFAULT_MODEL_DIR, "pbr"),
    os.path.join(DEFAULT_MODEL_DIR, "animation"),
    DEFAULT_MODEL_DIR
]

DEFAULT_RMBG_MODEL = os.getenv(
    "RMBG_MODEL_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "onnx", "rmbg-1.4.onnx")
)

DEFAULT_DEEPBUMP_MODEL = os.getenv(
    "DEEPBUMP_MODEL_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "onnx", "deepbump256.onnx")
)

DEFAULT_RIFE_MODEL = os.getenv(
    "RIFE_MODEL_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "onnx", "rife_fp32.onnx")
)

DEFAULT_YUNET_MODEL = os.getenv(
    "YUNET_MODEL_PATH",
    os.path.join(DEFAULT_MODEL_DIR, "onnx", "face_detection_yunet_2023mar.onnx")
)

# Rendering settings
DEFAULT_BACKEND = os.getenv("SD_BACKEND", "diffusion=vulkan0,te=cpu")
DEFAULT_THREADS = int(os.getenv("SD_THREADS", "16"))
# Default output: output/ (git-ignored) — godot_assets/ remains the folder
# of validated reference assets (README examples), no generation lands there anymore.
DEFAULT_OUTPUT_DIR = os.getenv("OUTPUT_DIR", "output")

# open-water (Leonxlnx, MIT) — procedural WebGL2 storm-sea renderer, pipeline
# USER VALIDATED 2026-10-24 ("image ok", MEMORY_BANK §1.47) as a silent
# backdrop/keyframe-loop source. Local clone with the render_shot.mjs addition
# (fixed camera + constant weather); env-overridable like the other tool paths.
DEFAULT_OPEN_WATER_DIR = os.getenv("OPEN_WATER_DIR", r"C:\GIT\open-water")

# Blender: per-version install and config folders. Resolve by GLOB instead of a
# hardcoded enumeration — the "Blender 4.0…5.2" list went stale at the 5.2→5.3
# upgrade (2026-11-10) and silently disabled every Blender workflow until the
# 2026-12-25 audit caught it.
BLENDER_INSTALL_ROOTS = (r"C:\Program Files\Blender Foundation",)
BLENDER_CONFIG_ROOT = os.path.expandvars(r"%APPDATA%\Blender Foundation\Blender")


def version_key(name: str) -> tuple:
    """(major, minor, …) tuple from a version-bearing folder name ('Blender 5.3' → (5, 3))."""
    match = re.search(r"(\d+(?:\.\d+)*)", name)
    return tuple(int(part) for part in match.group(1).split(".")) if match else (0,)


def blender_candidates() -> List[str]:
    """Blender executables, best first: BLENDER_PATH env, PATH ('blender'),
    then every installed version under the install roots, newest first."""
    out = [os.getenv("BLENDER_PATH", ""), "blender"]
    for root in BLENDER_INSTALL_ROOTS:
        try:
            exes = sorted(
                Path(root).glob("Blender */blender.exe"),
                key=lambda exe: version_key(exe.parent.name),
                reverse=True,
            )
        except OSError:
            exes = []
        out.extend(str(exe) for exe in exes)
    return out


def mpfb_data_dir() -> str:
    """MPFB data dir of the HIGHEST installed Blender version (env override wins).

    The %APPDATA% config tree is per version: a Blender upgrade strands any
    hardcoded dir, so derive it from what is actually installed. 5.3 stays the
    offline fallback (fresh machine, no versioned data dir yet)."""
    env = os.getenv("MPFB_DATA_DIR")
    if env:
        return env
    try:
        found = sorted(
            (d for d in Path(BLENDER_CONFIG_ROOT).iterdir()
             if (d / "mpfb" / "data" / "data").is_dir()),
            key=lambda d: version_key(d.name),
            reverse=True,
        )
    except OSError:
        found = []
    if found:
        return str(found[0] / "mpfb" / "data" / "data")
    return os.path.expandvars(r"%APPDATA%\Blender Foundation\Blender\5.3\mpfb\data\data")


DEFAULT_MPFB_DATA_DIR = mpfb_data_dir()
DEFAULT_MPFB_INK_DIR = os.getenv(
    "MPFB_INK_DIR",
    os.path.join(DEFAULT_MPFB_DATA_DIR, "ink_layers")
)
DEFAULT_MPFB_EYES_DIR = os.getenv(
    "MPFB_EYES_DIR",
    os.path.join(DEFAULT_MPFB_DATA_DIR, "eyes", "materials")
)
# NB: no more temporary file at a relative path (ex-temp_render.png) —
# renders go through tempfile (unique per call, compatible with parallel runs).

# Default Visual Charter (Style Anchor)
DEFAULT_STYLE_ANCHOR = (
    "2D game asset, dark fantasy aesthetic, isolated on solid plain white background, "
    "obsidian steel, deep violet glowing runes, dark void energy, "
    "sharp clean edges, digital painting style, centered composition, no shadows on background"
)

# Framings per asset type
CADRAGE_INSTRUCTIONS = {
    "item": "front view or isometric view, single isolated game icon",
    "character": "full body sprite, neutral standing pose, front view",
    "prop": "isometric view, environmental 2D game object",
    "tile": "top-down or front view, seamless texture pattern",
    "angle_front": "front view, centered character sprite",
    "angle_right": "side profile view facing right, centered character sprite",
    "angle_back": "back view, centered character sprite",
    "angle_left": "side profile view facing left, centered character sprite",
    # 3D-input framings (generate -t mesh3d / 3d_detail): one clean reference
    # image feeding mesh3d / trellis.cpp. Detail wording derived from the
    # TRELLIS.3 conditioning prompts (microsoft/TRELLIS.3, MIT): shape and
    # proportions described separately from color, texture and lighting.
    "mesh3d": "single isolated object, entire silhouette visible with clear "
              "proportions, neutral plain background, soft even studio light",
    "3d_detail": "extreme close-up of the same object, sharp surface relief, "
                 "ridges and seams, consistent soft studio light"
}


def slugifier_texte(texte: str, max_longueur: int = 50) -> str:
    """Turns a string into a safe file name (snake_case)."""
    texte = unicodedata.normalize('NFKD', str(texte)).encode('ascii', 'ignore').decode('utf-8')
    texte = re.sub(r'[^\w\s-]', '', texte).strip().lower()
    texte = re.sub(r'[-\s]+', '_', texte)
    return (texte[:max_longueur].rstrip('_')) or "asset_render"


def lister_loras(dirs: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """Scans the LoRA directories and returns the list of available files."""
    dossiers = dirs or DEFAULT_LORA_DIRS
    fichiers_loras = []
    extensions = (".safetensors", ".bin", ".gguf")
    vus = set()

    for dossier in dossiers:
        if os.path.exists(dossier):
            for racine, _, fichiers in os.walk(dossier):
                for f in fichiers:
                    if f.lower().endswith(extensions) and f not in vus:
                        vus.add(f)
                        chemin = os.path.join(racine, f)
                        taille_mo = os.path.getsize(chemin) / (1024 * 1024)
                        fichiers_loras.append({
                            "name": Path(f).stem,
                            "filename": f,
                            "path": chemin,
                            "size_mb": round(taille_mo, 1)
                        })
    return fichiers_loras


def lister_upscalers(dirs: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """Scans the directories and returns the list of ESRGAN/SwinIR upscaling models."""
    dossiers = dirs or DEFAULT_UPSCALER_DIRS
    fichiers_upscalers = []
    extensions = (".pth", ".bin", ".safetensors", ".onnx")
    vus = set()

    for dossier in dossiers:
        if os.path.exists(dossier):
            for racine, _, fichiers in os.walk(dossier):
                for f in fichiers:
                    if f.lower().endswith(extensions) and f not in vus:
                        # Filter out non-upscaler models when directly in C:\Modeles_LLM
                        if dossier == DEFAULT_MODEL_DIR and not any(k in f.lower() for k in ["esrgan", "upscale", "sharp", "remacri"]):
                            continue
                        vus.add(f)
                        chemin = os.path.join(racine, f)
                        taille_mo = os.path.getsize(chemin) / (1024 * 1024)
                        fichiers_upscalers.append({
                            "name": Path(f).stem,
                            "filename": f,
                            "path": chemin,
                            "size_mb": round(taille_mo, 1)
                        })
    return fichiers_upscalers


def resoudre_upscaler(nom_ou_chemin: Optional[str] = None) -> Optional[str]:
    """Resolves the absolute path of an upscaling model from its partial name, alias or auto-detection."""
    dispos = lister_upscalers()
    if not dispos:
        return DEFAULT_ESRGAN_MODEL if os.path.exists(DEFAULT_ESRGAN_MODEL) else None

    # If no model is specified or 'auto' mode
    if not nom_ou_chemin or nom_ou_chemin.lower() in ("auto", "default"):
        # Quality priority: 4x-UltraSharp > RealESRGAN_x4plus > RealESRGAN_x4plus_anime_6B
        priorites = ["4x-ultrasharp", "realesrgan_x4plus", "realesrgan_x4plus_anime_6b"]
        for pref in priorites:
            for up in dispos:
                if pref in up["name"].lower() or pref in up["filename"].lower():
                    return up["path"]
        return dispos[0]["path"]

    # If it is already an existing absolute or relative path
    if os.path.exists(nom_ou_chemin):
        return os.path.abspath(nom_ou_chemin)

    cle = nom_ou_chemin.lower()

    # Common shortcuts / aliases
    alias = {
        "anime": "realesrgan_x4plus_anime_6b",
        "photo": "realesrgan_x4plus",
        "general": "realesrgan_x4plus",
        "ultrasharp": "4x-ultrasharp",
        "sharp": "4x-ultrasharp",
        "4k": "4x-ultrasharp",
        "esrgan": "realesrgan_x4plus"
    }
    terme_recherche = alias.get(cle, cle).lower()

    for up in dispos:
        if terme_recherche in up["name"].lower() or terme_recherche in up["filename"].lower():
            return up["path"]

    return dispos[0]["path"]


def resoudre_sd_model(nom_ou_chemin: Optional[str] = None) -> str:
    """Resolves the absolute path of a diffusion model (Flux.1, Chroma1-HD or SDXL Juggernaut)."""
    if not nom_ou_chemin or nom_ou_chemin.lower() in ("default", "flux", "flux.1"):
        return DEFAULT_SD_MODEL

    if os.path.exists(nom_ou_chemin):
        return os.path.abspath(nom_ou_chemin)

    cle = nom_ou_chemin.lower()
    dossiers = [DEFAULT_MODEL_DIR, *(d for d in MODEL_DIRS if d != DEFAULT_MODEL_DIR)]
    for dossier in dossiers:
        if not os.path.exists(dossier):
            continue
        for f in os.listdir(dossier):
            f_lower = f.lower()
            if not f_lower.endswith((".safetensors", ".gguf", ".ckpt", ".bin")):
                continue
            if cle in f_lower:
                return os.path.join(dossier, f)
            if cle in ("juggernaut", "juggernautxl", "sdxl", "ragnarok") and "juggernaut" in f_lower:
                return os.path.join(dossier, f)

    return nom_ou_chemin


def lister_modeles_onnx(dirs: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """Scans the directories to find the ONNX models."""
    dossiers = dirs or DEFAULT_ONNX_DIRS
    fichiers_onnx = []
    vus = set()

    for dossier in dossiers:
        if os.path.exists(dossier):
            for racine, _, fichiers in os.walk(dossier):
                for f in fichiers:
                    if f.lower().endswith(".onnx") and f not in vus:
                        vus.add(f)
                        chemin = os.path.join(racine, f)
                        taille_mo = os.path.getsize(chemin) / (1024 * 1024)
                        fichiers_onnx.append({
                            "name": Path(f).stem,
                            "filename": f,
                            "path": chemin,
                            "size_mb": round(taille_mo, 1)
                        })
    return fichiers_onnx


def resoudre_modele_onnx(cle_ou_chemin: Optional[str], defaut_path: Optional[str] = None) -> Optional[str]:
    """Resolves the path of an ONNX model by its partial name or direct path."""
    if not cle_ou_chemin:
        return defaut_path if defaut_path and os.path.exists(defaut_path) else None

    if os.path.exists(cle_ou_chemin):
        return os.path.abspath(cle_ou_chemin)

    dispos = lister_modeles_onnx()
    cle = cle_ou_chemin.lower()
    for m in dispos:
        if cle in m["name"].lower() or cle in m["filename"].lower():
            return m["path"]

    return defaut_path if defaut_path and os.path.exists(defaut_path) else None


def resoudre_modele_video(chemin: Optional[str] = None) -> str:
    """
    Resolves the video DiT model (Wan 2.1 / 2.2, LTX-2.3 / 2.5).
    Automatically searches MODEL_DIRS (C: hot pool, then D: cold mirror)
    if no valid direct path is provided.
    """
    if chemin and os.path.exists(chemin):
        return os.path.abspath(chemin)

    # Wan 2.1 / 2.2 and LTX candidates in priority order
    candidats = [
        "wan2.1-t2v-14b-Q4_K_M.gguf",
        "wan2.1-t2v-14b-q4_k_m.gguf",
        "LTX-2.5-Distilled-Q4_K_M.gguf",
        "wan2.1-i2v-14b-480p-Q4_K_M.gguf",
        "Wan2.2-T2V-P14B-HighNoise-Q4_K_M.gguf",
        "Wan2.2-T2V-A14B-LowNoise-Q4_K_M.gguf",
        "minimax_h3_fl2va_pruned-Q4_K_M.gguf",
        "ltx-video-2b-v0.9-Q8_0.gguf"
    ]
    for nom in candidats:
        for d in MODEL_DIRS:
            p = os.path.join(d, nom)
            if os.path.exists(p):
                return p

    # Fuzzy search across MODEL_DIRS (C: hot pool first)
    for d in MODEL_DIRS:
        if os.path.exists(d):
            for f in os.listdir(d):
                f_lower = f.lower()
                if (f_lower.startswith("wan") or f_lower.startswith("ltx")) and f_lower.endswith((".gguf", ".safetensors")):
                    if "vae" not in f_lower and "encoder" not in f_lower:
                        return os.path.join(d, f)

    return os.path.join(DEFAULT_MODEL_DIR, "wan2.1-t2v-14b-Q4_K_M.gguf")


def resoudre_t5xxl_video(chemin: Optional[str] = None) -> str:
    """
    Resolves the UMT5-XXL text encoder for Wan 2.1 (Q4_K_M, Q8_0 or fp16),
    searched across MODEL_DIRS (C: hot pool, then D: cold mirror).
    """
    if chemin and os.path.exists(chemin):
        return os.path.abspath(chemin)

    candidats = [
        "umt5-xxl-encoder-Q8_0.gguf",
        "umt5-xxl-encoder-Q4_K_M.gguf",
        "umt5-xxl-encoder-q4_k_m.gguf",
        "umt5-xxl-encoder-q8_0.gguf",
        "umt5_xxl_fp16.safetensors"
    ]
    for nom in candidats:
        for d in MODEL_DIRS:
            p = os.path.join(d, nom)
            if os.path.exists(p):
                return p

    for d in MODEL_DIRS:
        if os.path.exists(d):
            for f in os.listdir(d):
                f_lower = f.lower()
                if "umt5" in f_lower and f_lower.endswith((".gguf", ".safetensors")):
                    return os.path.join(d, f)

    return os.path.join(DEFAULT_MODEL_DIR, "umt5-xxl-encoder-Q8_0.gguf")


def resoudre_vae_video(chemin: Optional[str] = None) -> str:
    """
    Resolves the Wan 2.1 / Wan 2.2 video VAE.
    """
    if chemin and os.path.exists(chemin):
        return os.path.abspath(chemin)

    candidats = [
        "wan_2.1_vae.safetensors",
        "wan2.1_vae.safetensors",
        "wan2.2_vae.safetensors"
    ]
    for nom in candidats:
        for d in MODEL_DIRS:
            p = os.path.join(d, nom)
            if os.path.exists(p):
                return p

    return os.path.join(DEFAULT_MODEL_DIR, "wan_2.1_vae.safetensors")


# Required components of the MiniMax-Music3 GGUF package (default mix Q4_0 / Q8_0)
MUSIC3_FICHIERS_REQUIS = [
    "language_model_q4_0.gguf",
    "rvq_depth_decoder_q8_0.gguf",
    "transformer_q4_0.gguf",
    "condition_encoder.gguf",
    "vocoder.gguf",
    "tokenizer/tokenizer.json",
]


def resoudre_modele_musique(chemin: Optional[str] = None) -> str:
    """
    Resolves the MiniMax-Music3 GGUF package folder for audio.cpp
    and checks the presence of the required components.
    """
    candidats_dir = [chemin, DEFAULT_MUSIC3_DIR] if chemin else [DEFAULT_MUSIC3_DIR]

    # Fuzzy search for a MiniMax-Music3* folder in DEFAULT_MODEL_DIR
    if os.path.exists(DEFAULT_MODEL_DIR):
        for f in os.listdir(DEFAULT_MODEL_DIR):
            if "minimax-music3" in f.lower() and os.path.isdir(os.path.join(DEFAULT_MODEL_DIR, f)):
                candidats_dir.append(os.path.join(DEFAULT_MODEL_DIR, f))

    for dossier in candidats_dir:
        if dossier and os.path.isdir(dossier):
            if all(os.path.exists(os.path.join(dossier, c)) for c in MUSIC3_FICHIERS_REQUIS):
                return dossier

    return DEFAULT_MUSIC3_DIR


# ACE-Step 1.5 variants: (GGUF relative path, dit_model_path load-option
# or None). The packages are variant-specific — xl-* require their
# load-option (audio.cpp docs). XL = DiT 4B (~14.2 GiB bf16, untested on HF:
# hosted on the audio.cpp ModelScope mirror).
ACESTEP15_VARIANTES = {
    "turbo": (os.path.join("turbo", "ace-step-1.5-turbo-bf16.gguf"), None),
    "xl-turbo": (os.path.join("xl-turbo", "ace-step-1.5-xl-turbo-bf16.gguf"), "acestep-v15-xl-turbo"),
    "xl-sft": (os.path.join("xl-sft", "ace-step-1.5-xl-sft-bf16.gguf"), "acestep-v15-xl-sft"),
}


def resoudre_gguf_acestep15(variante: str = "turbo") -> str:
    """Returns the absolute path of the ACE-Step 1.5 GGUF for the given variant."""
    if variante not in ACESTEP15_VARIANTES:
        raise ValueError(f"Unknown ACE-Step variant: {variante} (choices: {', '.join(ACESTEP15_VARIANTES)})")
    chemin_relatif, _ = ACESTEP15_VARIANTES[variante]
    return os.path.join(DEFAULT_ACESTEP15_DIR, chemin_relatif)


def resoudre_yunet_model(chemin: Optional[str] = None) -> str:
    """Resolves the path to the YuNet ONNX model for face detection."""
    if chemin and os.path.exists(chemin):
        return os.path.abspath(chemin)
    if os.path.exists(DEFAULT_YUNET_MODEL):
        return DEFAULT_YUNET_MODEL
    for d in DEFAULT_ONNX_DIRS:
        candidat = os.path.join(d, "face_detection_yunet_2023mar.onnx")
        if os.path.exists(candidat):
            return candidat
    return DEFAULT_YUNET_MODEL


def verifier_prerequis(config: dict) -> bool:
    """Checks the existence of the required executables and models."""
    manquants = []

    # Executables
    if not os.path.exists(config.get("llama_cli", DEFAULT_LLAMA_CLI)):
        manquants.append(f"llama-cli not found: {config.get('llama_cli', DEFAULT_LLAMA_CLI)}")
    if not os.path.exists(config.get("sd_cli", DEFAULT_SD_CLI)):
        manquants.append(f"sd-cli not found: {config.get('sd_cli', DEFAULT_SD_CLI)}")

    # Mandatory models
    fichiers_modeles = [
        ("LLM model", config.get("llm_model", DEFAULT_LLM_MODEL)),
        ("Flux.1 model", config.get("sd_model", DEFAULT_SD_MODEL)),
        ("CLIP-L", config.get("clip_l", DEFAULT_CLIP_L)),
        ("T5XXL", config.get("t5xxl", DEFAULT_T5XXL)),
        ("VAE", config.get("vae", DEFAULT_VAE)),
    ]
    for nom, chemin in fichiers_modeles:
        if not os.path.exists(chemin):
            manquants.append(f"{nom} missing: {chemin}")

    if manquants:
        print("⚠️  [Diagnostic] Missing files detected:")
        for m in manquants:
            print(f"   - {m}")
        return False
    return True


def verifier_prerequis_workflow(workflow: str, config: Optional[dict] = None) -> dict:
    """Targeted prerequisite check for a single workflow (`main.py --check -w <workflow>`).

    Verifies ONLY the executables and model files required by `workflow` instead
    of the global Flux+Llama baseline. Returns a structured report dict:
    {"ok": bool, "workflow": str, "checked": [(label, path, present)], "missing": [...], "licence": dict}.
    """
    import shutil

    cfg = config or {}
    wf = (workflow or "").strip().lower()

    def _exists(path: Optional[str]) -> bool:
        if not path:
            return False
        if os.path.exists(path):
            return True
        # Bare executable names like "ffmpeg" resolve via PATH
        if os.sep not in path and "/" not in path:
            return shutil.which(path) is not None
        return False

    # Per-workflow (label, path) requirements
    sd_cli = cfg.get("sd_cli", DEFAULT_SD_CLI)
    sd_cli_ltx = DEFAULT_SD_CLI_LTX
    audiocpp = DEFAULT_AUDIOCPP_CLI
    ff = DEFAULT_FFMPEG

    flux_pack = [
        ("sd-cli", sd_cli),
        ("Flux/SD model", cfg.get("sd_model", DEFAULT_SD_MODEL)),
        ("T5-XXL", cfg.get("t5xxl", DEFAULT_T5XXL)),
        ("VAE", cfg.get("vae", DEFAULT_VAE)),
    ]
    if "chroma" not in os.path.basename(str(cfg.get("sd_model", DEFAULT_SD_MODEL))).lower():
        flux_pack.insert(2, ("CLIP-L", cfg.get("clip_l", DEFAULT_CLIP_L)))

    requis_par_workflow: dict[str, list[tuple[str, str]]] = {
        "generate": flux_pack,
        "tileable": flux_pack,
        "variations": flux_pack,
        "spritesheet": flux_pack,
        "rpg_portrait": flux_pack,
        "skybox": flux_pack,
        "turnaround3d": flux_pack,
        "ui_9slice": flux_pack,
        "vfx_flipbook": flux_pack,
        "ip_adapter": flux_pack,
        "autotile_pack": flux_pack,
        "qwen_image": [
            ("sd-cli", sd_cli),
            ("Qwen-Image-2.1 model", DEFAULT_QWEN_IMAGE21_MODEL),
            ("Qwen-Image-2.1 LLM", DEFAULT_QWEN_IMAGE21_LLM),
            ("Qwen-Image-2.1 VAE", DEFAULT_QWEN_IMAGE21_VAE),
        ],
        "moss_image": [
            ("sd-cli", sd_cli),
            ("MOSS-Image model", DEFAULT_MOSS_IMAGE_MODEL),
            ("MOSS-Image LLM", DEFAULT_MOSS_IMAGE_LLM),
            ("MOSS-Image VAE", DEFAULT_MOSS_IMAGE_VAE),
            ("MOSS-Image tokenizer", DEFAULT_MOSS_IMAGE_TOKENIZER),
        ],
        "pose_control": [
            ("sd-cli", sd_cli),
            ("SDXL checkpoint", DEFAULT_SDXL_MODEL),
            ("ControlNet OpenPose", DEFAULT_CONTROLNET_POSE),
        ],
        "rembg": [("RMBG ONNX", DEFAULT_RMBG_MODEL)],
        "material3d": [("DeepBump ONNX", DEFAULT_DEEPBUMP_MODEL)],
        "rife_interp": [("RIFE ONNX", DEFAULT_RIFE_MODEL)],
        "upscale": [("sd-cli", sd_cli), ("ESRGAN model", cfg.get("esrgan_model", DEFAULT_ESRGAN_MODEL))],
        "video": [
            ("sd-cli", sd_cli),
            ("Video DiT model", resoudre_modele_video()),
            ("Video VAE", resoudre_vae_video()),
            ("UMT5-XXL", resoudre_t5xxl_video()),
        ],
        "video_vace": [
            ("sd-cli", sd_cli),
            ("VACE DiT model", DEFAULT_VACE_MODEL),
            ("VACE T5-XXL", DEFAULT_VACE_T5XXL),
            ("Wan VAE", DEFAULT_WAN_VAE),
        ],
        "video_s2v": [
            ("sd-cli", sd_cli),
            ("Wan2.2-S2V model", DEFAULT_WAN_S2V_MODEL),
            ("wav2vec2 audio encoder", DEFAULT_WAN_S2V_AUDIO_ENCODER),
            ("VACE T5-XXL", DEFAULT_VACE_T5XXL),
            ("Wan VAE", DEFAULT_WAN_VAE),
            ("ffmpeg", ff),
        ],
        "h3_ref2va": [
            ("sd-cli", sd_cli),
            ("H3 Ref2VA DiT", DEFAULT_H3_REF2VA_MODEL),
            ("H3 Video VAE", DEFAULT_H3_VIDEO_VAE),
            ("H3 Audio VAE", DEFAULT_H3_AUDIO_VAE),
            ("H3 LLM", DEFAULT_H3_LLM),
            ("ffmpeg", ff),
        ],
        "monoplan_ia": [
            ("sd-cli (LTX)", sd_cli_ltx),
            ("LTX-2.5 DiT", os.path.join(DEFAULT_MODEL_DIR, "LTX-2.5-Distilled-Q4_K_M.gguf")),
            ("LTX-2.5 Video VAE", os.path.join(DEFAULT_MODEL_DIR, "ltx-2.5-video-vae-conv-bf16.safetensors")),
            ("LTX-2.5 LLM", os.path.join(DEFAULT_MODEL_DIR, "gemma4-12b-with-proj-ltx-2.5-Q5_K_M.gguf")),
            ("ffmpeg", ff),
        ],
        "video_multishot": [
            ("sd-cli (LTX)", sd_cli_ltx),
            ("LTX-2.5 DiT", os.path.join(DEFAULT_MODEL_DIR, "LTX-2.5-Distilled-Q4_K_M.gguf")),
            ("LTX-2.5 Video VAE", os.path.join(DEFAULT_MODEL_DIR, "ltx-2.5-video-vae-conv-bf16.safetensors")),
            ("LTX-2.5 Audio VAE", os.path.join(DEFAULT_MODEL_DIR, "ltx-2.5-audio-vae-bf16.safetensors")),
            ("LTX-2.5 LLM", os.path.join(DEFAULT_MODEL_DIR, "gemma4-12b-with-proj-ltx-2.5-Q5_K_M.gguf")),
        ],
        "music_bg": [("audio.cpp", audiocpp), ("ACE-Step 1.5 dir", DEFAULT_ACESTEP15_DIR), ("ffmpeg", ff)],
        "chanson": [("audio.cpp", audiocpp), ("ACE-Step 1.5 dir", DEFAULT_ACESTEP15_DIR), ("ffmpeg", ff)],
        "musique_adn": [("audio.cpp", audiocpp), ("ACE-Step 1.5 dir", DEFAULT_ACESTEP15_DIR), ("ffmpeg", ff)],
        "musique_essence": [("audio.cpp", audiocpp), ("MiniMax-Music3 dir", DEFAULT_MUSIC3_DIR), ("ffmpeg", ff)],
        "acestep_cover": [("audio.cpp", audiocpp), ("ACE-Step 1.5 dir", DEFAULT_ACESTEP15_DIR), ("ffmpeg", ff)],
        "audio_repaint": [("audio.cpp", audiocpp), ("ACE-Step 1.5 dir", DEFAULT_ACESTEP15_DIR), ("SA3 Medium", DEFAULT_SA3_MEDIUM_MODEL)],
        "retrait_voix": [("audio.cpp", audiocpp), ("Mel-Band-RoFormer", DEFAULT_MEL_ROFORMER_MODEL), ("ffmpeg", ff)],
        "audio_restaure": [("audio.cpp", audiocpp), ("Apollo model", DEFAULT_APOLLO_MODEL), ("ffmpeg", ff)],
        "sfx": [("audio.cpp", audiocpp), ("SA3 Medium", DEFAULT_SA3_MEDIUM_MODEL), ("ffmpeg", ff)],
        "voix_off": [("audio.cpp", audiocpp), ("ffmpeg", ff)],
        "voix_robot": [("audio.cpp", audiocpp), ("ffmpeg", ff)],
        "voix_conversion": [("audio.cpp", audiocpp), ("ffmpeg", ff)],
        "lfm3_tts": [
            ("llama-tts", DEFAULT_LLAMA_TTS),
            ("LFM3-Audio-2B model", DEFAULT_LFM3_TTS_MODEL),
            ("LFM3-Audio-2B mmproj", DEFAULT_LFM3_TTS_MMPROJ),
        ],
        "indextts25_tts": [
            ("audio.cpp", audiocpp),
            ("IndexTTS2.5 model", DEFAULT_INDEXTTS25_MODEL),
            ("ffmpeg", ff),
        ],
        "sous_titres": [
            ("audio.cpp", audiocpp),
            ("Qwen3-ForcedAligner GGUF", os.getenv("QWEN3_FORCED_ALIGNER_MODEL", os.path.join(DEFAULT_MODEL_DIR, "qwen3-forced-aligner-0.6b-q8_0.gguf"))),
            ("Qwen3-ASR GGUF", os.getenv("QWEN3_ASR_MODEL", os.path.join(DEFAULT_MODEL_DIR, "Qwen3-ASR-0.6B-GGUF", "qwen3-asr-0.6b-q8_0.gguf"))),
            ("Silero VAD dir", os.getenv("QWEN3_VAD_DIR", os.path.join(DEFAULT_MODEL_DIR, "vad", "silero_vad"))),
            ("ffmpeg", ff),
        ],
        "ocr_image": [
            ("llama-server", DEFAULT_LLAMA_SERVER),
            ("MiniCPM-OCR model", DEFAULT_MINICPM_OCR_MODEL),
            ("MiniCPM-OCR mmproj", DEFAULT_MINICPM_OCR_MMPROJ),
        ],
        "image_vers_svg": [
            ("llama-server", DEFAULT_LLAMA_SERVER),
            ("Unlimited-SVG model", DEFAULT_USVG_MODEL),
            ("Unlimited-SVG mmproj", DEFAULT_USVG_MMPROJ),
        ],
        "image_vers_pbr": [
            ("ComfyUI install", DEFAULT_COMFYUI_DIR),
            ("ComfyUI python", DEFAULT_COMFYUI_PYTHON),
            (
                "PBR custom node",
                os.path.join(
                    DEFAULT_COMFYUI_DIR,
                    "custom_nodes",
                    "ComfyUI-PBR-Material-Generator",
                    "pbr_material_node.py",
                ),
            ),
        ],
        "open_water": [("open-water repo", DEFAULT_OPEN_WATER_DIR), ("ffmpeg", ff)],
        "gif_export": [("ffmpeg", ff)],
        "beat_sync": [("ffmpeg", ff)],
        "son_convertir": [("ffmpeg", ff)],
    }

    cibles = requis_par_workflow.get(wf, [])
    checked: list[tuple[str, str, bool]] = []
    missing: list[str] = []
    for label, path in cibles:
        ok = _exists(path)
        checked.append((label, path, ok))
        if not ok:
            missing.append(f"{label} missing: {path}")

    licence = classifier_licence_workflow(wf, sd_model=cfg.get("sd_model"))
    if not cibles:
        print(f"✅ [Diagnostic:{wf}] Pure CPU/utility workflow — no heavy model prerequisites required.")
    elif missing:
        print(f"⚠️  [Diagnostic:{wf}] Missing prerequisites ({len(missing)}/{len(checked)}):")
        for m in missing:
            print(f"   - {m}")
    else:
        print(f"✅ [Diagnostic:{wf}] All {len(checked)} required executables and models are ready!")
    print(f"   License tier: {licence['tier']} ({licence['licence']})")

    return {
        "ok": len(missing) == 0,
        "workflow": wf,
        "checked": checked,
        "missing": missing,
        "licence": licence,
    }


# ---------------------------------------------------------------------------
# Local Web-Assets library (read-only SQLite + CLIP/CLAP index & HTTP UI)
# ---------------------------------------------------------------------------

DEFAULT_ASSET_LIBRARY_DIR = os.getenv("ASSET_LIBRARY_DIR", r"C:\AssetLibrary")
DEFAULT_WEB_ASSETS_DB = os.getenv("WEB_ASSETS_DB", r"C:\GIT\web-assets\data\app.db")
DEFAULT_WEB_ASSETS_URL = os.getenv("WEB_ASSETS_URL", "http://127.0.0.1:8787")


# ---------------------------------------------------------------------------
# License classification matrix (Commercial-safe default vs Non-commercial opt-in)
# ---------------------------------------------------------------------------

LICENCE_COMMERCIAL = "commercial"
LICENCE_CONDITIONNELLE = "conditional"
LICENCE_NON_COMMERCIAL = "non_commercial"

_IMAGE_FLUX_DEFAULT_WORKFLOWS = {
    "generate",
    "autotile_pack",
    "tileable",
    "material3d",
    "outfit",
    "skybox",
    "turnaround3d",
    "variations",
    "spritesheet",
    "rpg_portrait",
    "icone_jeu",
    "ui_9slice",
    "vfx_flipbook",
    "voxel3d",
    "ip_adapter",
    "makehuman_clothes",
    "maquette_ui",
    "miniature",
    "pixelart",
    "mesh_ia",
}

_WORKFLOW_LICENCE_MAP: dict[str, tuple[str, str, Optional[str]]] = {
    "moss_image": (LICENCE_COMMERCIAL, "Apache-2.0 (OpenMOSS 5.1B + Qwen3.5 + Flux2 VAE)", None),
    "qwen_image": (
        LICENCE_NON_COMMERCIAL,
        "Qwen Research License (personal / non-commercial use only)",
        "Use --workflow moss_image (Apache-2.0) or Chroma1-HD for commercial output",
    ),
    "pose_control": (LICENCE_COMMERCIAL, "SDXL OpenRAIL++ + xinsir ControlNet", None),
    "face_depth": (
        LICENCE_CONDITIONNELLE,
        "Apache-2.0 (mediapipe FaceLandmarker) + MIT (canonical face mesh) + Apache-2.0 (ControlNet++ Union ProMax); Juggernaut-XL-v9 GGUF mirror terms to verify",
        None,
    ),
    "chanson": (LICENCE_COMMERCIAL, "MIT (ACE-Step 1.5)", None),
    "musique_adn": (LICENCE_COMMERCIAL, "MIT (ACE-Step 1.5)", None),
    "musique_essence": (LICENCE_COMMERCIAL, "MIT (ACE-Step 1.5)", None),
    "acestep_cover": (LICENCE_COMMERCIAL, "MIT (ACE-Step 1.5)", None),
    "audio_upscale": (
        LICENCE_CONDITIONNELLE,
        "CC-BY-4.0 (UniverSR weights; attribution required)",
        "Use FFmpeg soxr resample or --workflow audio_restaure (OpenMDW-1.1 / MIT) if attribution-free required",
    ),
    "voix_conversion": (LICENCE_COMMERCIAL, "MIT (ResembleAI Chatterbox)", None),
    "sous_titres": (LICENCE_COMMERCIAL, "Apache-2.0 (Qwen3-ASR-0.6B + Qwen3-ForcedAligner-0.6B)", None),
    "retrait_voix": (LICENCE_COMMERCIAL, "MIT / Apache-2.0 (HTDemucs / RoFormer / SAM Audio)", None),
    "animal_godot": (LICENCE_COMMERCIAL, "Permissive Blender GLB export (inherits source pack license, e.g. CC0 Quaternius)", None),
    "asset_blendkit": (LICENCE_COMMERCIAL, "CC0 by default via Blendkit (cc_zero; Blender headless)", None),
    "character_makeup": (LICENCE_COMMERCIAL, "CC0 / MIT (MakeHuman MPFB2 assets / OpenCV YuNet)", None),
    "character3d": (LICENCE_COMMERCIAL, "CC0 / MIT (MakeHuman MPFB2 assets / OpenCV YuNet)", None),
    "voix_perso": (LICENCE_COMMERCIAL, "Apache-2.0 (Kokoro / Qwen3-TTS)", None),
    "lfm3_tts": (
        LICENCE_CONDITIONNELLE,
        "LFM Open License v1.0",
        "Use --workflow voix_off --moteur qwen3|voxcpm2 (Apache-2.0)",
    ),
    "indextts25_tts": (
        LICENCE_CONDITIONNELLE,
        "bilibili Model Use License (IndexTeam IndexTTS-2.5 weights)",
        "Use --workflow voix_off --moteur qwen3|voxcpm2 (Apache-2.0)",
    ),
    "video_vace": (LICENCE_COMMERCIAL, "Apache-2.0 (Wan 2.1 + LightX2V)", None),
    "video_s2v": (LICENCE_COMMERCIAL, "Apache-2.0 (Wan 2.2 S2V + wav2vec2 + LightX2V)", None),
    "monoplan_ia": (
        LICENCE_CONDITIONNELLE,
        "LTX-2 Community License (commercial thresholds apply)",
        "Use Wan 2.1/2.2 via --workflow video (Apache-2.0) if strict permissive required",
    ),
    "video_multishot": (
        LICENCE_CONDITIONNELLE,
        "LTX-2 Community License (commercial thresholds apply)",
        "Use Wan 2.1/2.2 via --workflow video (Apache-2.0) if strict permissive required",
    ),
    "h3_ref2va": (
        LICENCE_CONDITIONNELLE,
        "MiniMax Community License (commercial thresholds + disclosure)",
        "Use Wan 2.2 I2V via --workflow video (Apache-2.0) if strict permissive required",
    ),
    "sfx": (
        LICENCE_CONDITIONNELLE,
        "Stability AI Community License (Stable Audio Open; procedural engine = MIT; kit engine = CC0)",
        "Use --sfx-engine procedural or curated CC0/commercial packs in web-assets",
    ),
    "sfx_track": (
        LICENCE_COMMERCIAL,
        "CC0-1.0 (Wyzowl SFX Kit — code-synthesised sounds, no model weights, no credit required)",
        None,
    ),
    "audio_ambience": (
        LICENCE_CONDITIONNELLE,
        "Stability AI Community License (procedural layers = MIT)",
        "Use procedural engine or curated CC0/commercial packs in web-assets",
    ),
    "open_water": (LICENCE_COMMERCIAL, "MIT (open-water WebGL2 procedural)", None),
    "cpp_3d_styles": (LICENCE_COMMERCIAL, "MIT (cpp-3d-styles procedural C++ renders, no model weights)", None),
    "ocr_image": (LICENCE_COMMERCIAL, "Apache-2.0 (MiniCPM-OCR-1.0)", None),
    "image_vers_svg": (LICENCE_COMMERCIAL, "MIT (baidu/Unlimited-SVG + markldn GGUF quant)", None),
    "image_vers_pbr": (LICENCE_COMMERCIAL, "Apache-2.0 (aimpowerment/ComfyUI-PBR-Material-Generator, no model weights)", None),
    "ocr_pdf": (LICENCE_COMMERCIAL, "Apache-2.0 (MiniCPM-OCR-1.0)", None),
    "mesh3d": (LICENCE_COMMERCIAL, "Permissive procedural Blender generation", None),
    "upscale": (LICENCE_COMMERCIAL, "BSD-3 / MIT / Apache-2.0 (RealESRGAN / 4x-UltraSharp / SeedVR2 / Lanczos)", None),
    "rife_interp": (LICENCE_COMMERCIAL, "MIT (RIFE ncnn-vulkan)", None),
    "rembg": (LICENCE_COMMERCIAL, "MIT / Apache-2.0 (BiRefNet / U2Net / OpenCV)", None),
    "flowmap": (LICENCE_COMMERCIAL, "Permissive procedural math", None),
    "anim_loop": (LICENCE_COMMERCIAL, "Permissive GLSL / Godot shader generation", None),
    "prepa_i2v": (LICENCE_COMMERCIAL, "Permissive image preprocessing", None),
    "photo_develop": (LICENCE_COMMERCIAL, "Permissive OpenCV / Pillow processing", None),
    "son_convertir": (LICENCE_COMMERCIAL, "LGPL/GPL FFmpeg local transcode", None),
    "batch": (LICENCE_COMMERCIAL, "Permissive batch runner (inherits target workflow license)", None),
    "carte_fin": (LICENCE_COMMERCIAL, "Permissive FFmpeg/Pillow composition", None),
    "titre_anime": (LICENCE_COMMERCIAL, "Permissive FFmpeg/Pillow composition", None),
    "planche_pdf": (LICENCE_COMMERCIAL, "Permissive PDF layout", None),
    "filigrane_batch": (LICENCE_COMMERCIAL, "Permissive watermarking", None),
    "classeur_donnees": (LICENCE_COMMERCIAL, "Permissive data export", None),
    "doc_texte": (LICENCE_COMMERCIAL, "Permissive document generation", None),
    "rapport_deck": (LICENCE_COMMERCIAL, "Permissive deck generation", None),
    "projet_montage": (LICENCE_COMMERCIAL, "Permissive montage export", None),
    "tts_dialogue": (LICENCE_COMMERCIAL, "Apache-2.0 / MIT (Piper / Qwen3-TTS)", None),
    "voix_robot": (LICENCE_COMMERCIAL, "MIT / FFmpeg DSP", None),
    "gif_export": (LICENCE_COMMERCIAL, "MIT port of video-gif-studio export pipeline (Pillow/FFmpeg, no model weights)", None),
    "alpha_qa": (LICENCE_COMMERCIAL, "MIT port of video-gif-studio alpha QA gates (numpy/OpenCV, no model weights)", None),
    "beat_sync": (LICENCE_COMMERCIAL, "MIT port of video-gif-studio beat analysis (numpy/FFmpeg, no model weights)", None),
    "icon_lottie": (LICENCE_COMMERCIAL, "MIT (useAnimations icons + python-lottie + resvg, no model weights)", None),
    "dance_sheet": (
        LICENCE_NON_COMMERCIAL,
        "Qwen RESEARCH license (Qwen-Image-Edit-2511 poses) + LTX-2 Community License (clip)",
        "For commercial output re-shoot the sheet with a permissive identity model; the clip alone is re-derivable via --workflow monoplan_ia",
    ),
}


def classifier_licence_workflow(
    workflow: str,
    moteur: Optional[str] = None,
    sd_model: Optional[str] = None,
) -> dict:
    """Returns commercial clearance metadata for a workflow and optional engine/model."""
    wf = (workflow or "").strip().lower()
    mot = (moteur or "").strip().lower()
    sd = (sd_model or "").strip().lower()

    if wf in _IMAGE_FLUX_DEFAULT_WORKFLOWS:
        if "chroma" in sd:
            return {
                "tier": LICENCE_COMMERCIAL,
                "licence": "Apache-2.0 (Chroma1-HD)",
                "commercial_ok": True,
                "alternative_commerciale": None,
            }
        if any(tok in sd for tok in ("juggernaut", "sdxl", "realvis")):
            return {
                "tier": LICENCE_COMMERCIAL,
                "licence": "CreativeML OpenRAIL++ (SDXL)",
                "commercial_ok": True,
                "alternative_commerciale": None,
            }
        return {
            "tier": LICENCE_NON_COMMERCIAL,
            "licence": "FLUX.1-dev Non-Commercial License (default checkpoint)",
            "commercial_ok": False,
            "alternative_commerciale": "Pass --sd-model chroma (Apache-2.0) or sdxl (OpenRAIL++)",
        }

    if wf == "music_bg":
        if mot == "music3":
            return {
                "tier": LICENCE_CONDITIONNELLE,
                "licence": "MiniMax Community License (commercial thresholds + disclosure)",
                "commercial_ok": True,
                "alternative_commerciale": "Use default --moteur acestep (MIT)",
            }
        return {
            "tier": LICENCE_COMMERCIAL,
            "licence": "MIT (ACE-Step 1.5)",
            "commercial_ok": True,
            "alternative_commerciale": None,
        }

    if wf == "musique_ace_music":
        return {
            "tier": LICENCE_CONDITIONNELLE,
            "licence": "ACE Music v1 Flash Community License (commercial use allowed under USD 500k annual revenue, TimeDomain)",
            "commercial_ok": True,
            "alternative_commerciale": None,
        }

    if wf == "voix_off":
        if mot == "fish":
            return {
                "tier": LICENCE_NON_COMMERCIAL,
                "licence": "Fish S2-Pro Research License (non-commercial only)",
                "commercial_ok": False,
                "alternative_commerciale": "Use --moteur qwen3 or voxcpm2 (Apache-2.0)",
            }
        if mot == "drama3":
            return {
                "tier": LICENCE_CONDITIONNELLE,
                "licence": "Fish Audio Drama 3 Community License",
                "commercial_ok": True,
                "alternative_commerciale": "Use --moteur qwen3 or voxcpm2 (Apache-2.0)",
            }
        return {
            "tier": LICENCE_COMMERCIAL,
            "licence": "Apache-2.0 (Qwen3-TTS / VoxCPM2 / KittenTTS2)",
            "commercial_ok": True,
            "alternative_commerciale": None,
        }

    if wf == "video":
        if "ltx" in mot or "ltx" in sd:
            return {
                "tier": LICENCE_CONDITIONNELLE,
                "licence": "LTX-2 Community License (commercial thresholds apply)",
                "commercial_ok": True,
                "alternative_commerciale": "Use Wan 2.1/2.2 (Apache-2.0)",
            }
        if any(tok in mot or tok in sd for tok in ("h3", "minimax")):
            return {
                "tier": LICENCE_CONDITIONNELLE,
                "licence": "MiniMax Community License",
                "commercial_ok": True,
                "alternative_commerciale": "Use Wan 2.1/2.2 (Apache-2.0)",
            }
        return {
            "tier": LICENCE_COMMERCIAL,
            "licence": "Apache-2.0 (Wan 2.1 / Wan 2.2)",
            "commercial_ok": True,
            "alternative_commerciale": None,
        }

    if wf == "audio_restaure":
        if mot == "apollo":
            return {
                "tier": LICENCE_COMMERCIAL,
                "licence": "MIT (Apollo 44.1 kHz music/bandwidth restoration)",
                "commercial_ok": True,
                "alternative_commerciale": None,
            }
        return {
            "tier": LICENCE_COMMERCIAL,
            "licence": "OpenMDW-1.1 (RE-USE NemotronLabs speech restoration)",
            "commercial_ok": True,
            "alternative_commerciale": None,
        }

    if wf == "audio_repaint":
        if mot == "sa3":
            return {
                "tier": LICENCE_CONDITIONNELLE,
                "licence": "Stability AI Community License (Stable Audio 3 Medium inpaint)",
                "commercial_ok": True,
                "alternative_commerciale": "Use default --repaint-engine acestep (MIT, bit-exact outside mask)",
            }
        return {
            "tier": LICENCE_COMMERCIAL,
            "licence": "MIT (ACE-Step 1.5 repaint)",
            "commercial_ok": True,
            "alternative_commerciale": None,
        }

    if wf in _WORKFLOW_LICENCE_MAP:
        tier, lic, alt = _WORKFLOW_LICENCE_MAP[wf]
        return {
            "tier": tier,
            "licence": lic,
            "commercial_ok": tier != LICENCE_NON_COMMERCIAL,
            "alternative_commerciale": alt,
        }

    return {
        "tier": LICENCE_CONDITIONNELLE,
        "licence": "Verify upstream model weight license before commercial publishing",
        "commercial_ok": True,
        "alternative_commerciale": None,
    }
