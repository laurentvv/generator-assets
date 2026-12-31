<div align="center">

<img src="docs/banner.png" alt="Generator Assets - Local AI Media Factory" width="100%" />

# ⚔️ Generator Assets

### The 100% Local AI Media Factory — Video, 3D, Music, Voices & Sprites
**Zero CUDA • Zero PyTorch • Zero Cloud • Pure C++ Vulkan & GGUF for AMD Radeon, Intel Arc & NVIDIA**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Godot 4 Ready](https://img.shields.io/badge/Godot-4.x%20Ready-478CBF.svg?logo=godotengine&logoColor=white)](https://godotengine.org/)
[![Blender 5.x](https://img.shields.io/badge/Blender-5.x%20Headless-e87d0d.svg?logo=blender&logoColor=white)](https://www.blender.org/)
[![Vulkan Hardware](https://img.shields.io/badge/Vulkan-Hardware%20Accelerated-red.svg?logo=vulkan&logoColor=white)](https://www.vulkan.org/)
[![Video AI](https://img.shields.io/badge/Video%20AI-Wan%202.1%2F2.2%20•%20LTX--2.5%20•%20H3-8A2BE2.svg)](#-2-ai-video--cinematics)
[![Music AI](https://img.shields.io/badge/Music%20AI-ACE--Step%201.5%20•%20MiniMax--Music3-1DB954.svg)](#-3-music-voice--audio-design)
[![Workflows](https://img.shields.io/badge/Workflows-83%20Production%20Pipelines-orange.svg)](#-workflow-catalog-by-domain)
[![AI-Ready Skill](https://img.shields.io/badge/AI--Ready-built--in%20agent%20skill-8A2BE2.svg)](#-built-in-ai-agent-skill-agentsskillsgenerator-assets)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<p align="center">
  <a href="#why-generator-assets">Why This Factory?</a> •
  <a href="#visual-showcase">Visual Showcase</a> •
  <a href="#workflow-hub">Workflow Catalog</a> •
  <a href="#quickstart">Quickstart in 3 Steps</a> •
  <a href="#web-and-agents">Web & Agent Interfaces</a> •
  <a href="#documentation">Full Documentation</a>
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=AkIu3s0KQv0">
    <img src="https://img.youtube.com/vi/AkIu3s0KQv0/hqdefault.jpg" alt="Video Demo" width="560" /><br/>
    <b>▶️ Watch the 100% Local Vulkan Pipeline in Action</b> (Godot 4 &amp; Blender Asset Generation)
  </a>
</p>

</div>

---

<span id="why-generator-assets"></span>
## ⚡ Why Generator Assets?

Most AI generation frameworks (ComfyUI, Automatic1111) rely on heavy Python stacks, multi-gigabyte PyTorch runtimes, CUDA locks, and unmanaged VRAM bloat.  
`generator-assets` is built as an **industrial, headless local media factory** designed to produce engine-ready game and video assets in seconds:

| The Problem with Traditional AI Tools | The Generator Assets Solution |
| :--- | :--- |
| ❌ **Locked to NVIDIA CUDA** (requires 15+ GB CUDA SDK) | ✅ **100% Vulkan & GGUF**: runs natively on **AMD Radeon** (RX 6000/7000/8000), **Intel Arc**, and NVIDIA with zero CUDA lock-in. |
| ❌ **PyTorch memory leaks & GPU driver crashes** | ✅ **Zero PyTorch runtime**: powered by ultra-optimized pure C++ engines (`sd-cli`, `audio.cpp`, `llama.cpp`, `trellis.cpp`). |
| ❌ **Outputs raw images requiring manual shader setup** | ✅ **Engine-native formats**: exports `.tres` (PBR ORM), `.glb` 3D meshes with baked textures, `.gdshader` files, and loop-ready `.ogg` streams. |
| ❌ **Heavy Web-UI overhead slowing generation** | ✅ **Sequential VRAM isolation**: LLM art directors and audio engines terminate and free 100% of VRAM before diffusion starts. |
| ❌ **Cloud subscriptions & data privacy risks** | ✅ **100% Local & Free forever**: zero network dependencies, zero API keys, runs completely offline on your workstation. |

---

<span id="visual-showcase"></span>
## 🎨 Visual Showcase: What the Factory Produces

### 1. 🎬 AI Video Generation & Camera Cinematics
Generate fluid, high-frame-rate cinematic shots natively with **Wan 2.2 MoE**, **LTX-2.5** (with native synchronized stereo sound), and **MiniMax-H3**:

| Wan 2.2 MoE I2V (Fluid 3D Dynamics) | 2.5D Parallax vs True AI 3D Space (Split-Screen) |
| :---: | :---: |
| <img src="docs/exemples/videos/video_wan22_i2v_scene01_1080p.gif" width="100%" alt="Wan 2.2 I2V Scene" /> | <img src="docs/exemples/videos/video_comparatif_2.5d_vs_wan22.gif" width="100%" alt="2.5D vs Wan 2.2 Comparison" /> |
| *True AI volumetric dynamics without repetition — [Download 1080p MP4](docs/exemples/videos/video_wan22_i2v_scene01_1080p.mp4)* | *Static parallax (left) vs true continuous AI geometry (right) — [Download MP4](docs/exemples/videos/video_comparatif_2.5d_vs_wan22.mp4)* |

| LTX-2.5 Distilled (Native Synchronized Stereo Audio) | Pose-Controlled Character Run (ControlNet + IP-Adapter) |
| :---: | :---: |
| <img src="docs/exemples/videos/video_ltx25_dragon_audio.gif" width="100%" alt="LTX-2.5 Dragon with Audio" /> | <img src="docs/exemples/personnages/boucle_run.gif" width="55%" alt="ControlNet Run Cycle" /> |
| *8 steps, 22B DiT + native audio synthesis — [Download MP4](docs/exemples/videos/video_ltx25_dragon_audio.mp4)* | *Locked identity + rig skeletal control frame-by-frame* |

| LTX-2.5 `--hires` Spatial Upscaler ×2 (`1216×704` vs Lanczos ×2) | MiniMax-H3 FL2VA (`22f` Keyframe Morph + Native Audio) |
| :---: | :---: |
| <img src="docs/exemples/videos/ltx25_2stage_crop_zoom.png" width="100%" alt="LTX-2.5 Two-Stage Hires Comparison" /> | <img src="docs/exemples/videos/h3_fl2va_22f_sheet.png" width="100%" alt="MiniMax-H3 FL2VA 22 Frames" /> |
| *Two-stage latent upscaler micro-detail (`608×352 → 1216×704`) — [Full Contact Sheet](docs/exemples/videos/ltx25_1stage_vs_2stage_sheet.png)* | *First+Last Frame morphing (`--init-img` / `--end-img --turbo`)* |

| **`Wan2.2-S2V 14B`** Audio-Driven Talking Portrait (`512×512`, `33f @ 16 fps`, `4 steps` LightX2V) |
| :---: |
| <img src="docs/exemples/videos/wan22_s2v_512_sheet.png" width="100%" alt="Wan2.2-S2V 14B Talking Portrait 33 Frames" /> |
| *Speech-to-Video portrait animation from single image + speech WAV (`--audio`, Q4_K_M Vulkan + CPU VAE, ~24.1 min compute)* |

---

### 2. 🧱 3D Game Meshes & PBR Materials
Full PBR material channels (Albedo, DeepBump Normal, Roughness, Height, AO) automatically packed into Godot `.tres` resources and Blender `.glb` meshes:

| Albedo Texture | DeepBump Normal Map | Godot ORM Channel Pack | Seamless 3×3 Tile Verification |
| :---: | :---: | :---: | :---: |
| <img src="docs/exemples/godot_assets/sol_runique_albedo.webp" width="160" alt="Runic Albedo" /> | <img src="docs/exemples/godot_assets/sol_runique_normal.webp" width="160" alt="Normal Map" /> | <img src="docs/exemples/godot_assets/sol_runique_orm.webp" width="160" alt="ORM Pack" /> | <img src="docs/exemples/godot_assets/parchemin_ancien_preview3x3.webp" width="160" alt="Seamless Tiling" /> |
| *1024×1024 Base Color* | *Relief from 2D via Neural ONNX* | *Red=AO, Green=Roughness, Blue=Metal* | *Zero-seam repeating tile* |

| AI 3D Mesh (TRELLIS.2 / Pixal3D Multi-View) | Parametric Prop (`mesh3d --shape pillar`) | 360° Equirectangular Skybox (`skybox`) |
| :---: | :---: | :---: |
| <img src="docs/exemples/workflows_3d/casque_1024_planche.png" width="320" alt="TRELLIS.2 3D Mesh" /> | <img src="docs/exemples/godot_assets/pilier_runique_3d_albedo.webp" width="160" alt="Runic Pillar" /> | <img src="docs/exemples/godot_assets/pale_grey_dawn_sky_at_sunrise_cold_desaturated_ton_sky.webp" width="280" alt="360 Skybox" /> |
| *Volumetric closed 3D model (.glb) with PBR atlas* | *Blender quad geometry with embedded PBR* | *2:1 spherical sky + Godot IBL environment* |

| PBR Albedo Delighting (`material3d --delight`) — Raw vs Delighted Albedo, Normal & ORM |
| :---: |
| <img src="docs/exemples/workflows_3d/pbr_delight_ab_sheet.png" width="100%" alt="PBR Albedo Delighting A/B" /> |
| *CPU gradient & hotspot flattening reduces baked shadow bleed into DeepBump normal maps* |

---

### 3. 🎵 AI Music Loops & Sound Design
Generate bar-aligned, seamless background music loops at **-30 LUFS** with automated ducking recipes, full songs with vocals, and expressive voice-overs:

| Seamless Audio Loop Waveforms (48 kHz Stereo, Δ0.1–0.4 dB Seams) |
| :---: |
| <img src="docs/exemples/musique/waveforms_boucles_tech.png" width="100%" alt="Waveforms of AI Tech Loops" /> |
| *Zero-crossing alignment + automatic ffmpeg sidechain ducking command behind voice-overs — [Preview MP3 ×3](docs/exemples/musique/boucle_tech_cand1_95bpm.mp3)* |

---

### 4. 🎨 2D Sprites, Pixel Art & 4K AI Upscaling
Isolate game items with zero white halos, quantize to classic retro palettes, and upscale 4× without edge bleed:

| Clean Cutout (`generate`) | 4K ESRGAN Super-Resolution (`upscale`) | Retro Pico-8 Pixel Art (`pixelart`) | Expandable 9-Patch Frame (`ui_9slice`) |
| :---: | :---: | :---: | :---: |
| <img src="docs/exemples/godot_assets/potion_diablo.webp" width="150" alt="Diablo Potion" /> | <img src="docs/exemples/godot_assets/casque_esrgan_4x.webp" width="150" alt="ESRGAN 4x" /> | <img src="docs/exemples/godot_assets/casque_pico8.webp" width="150" alt="Pico-8 Palette" /> | <img src="docs/exemples/workflows_2d/ui_9slice_demo.png" width="220" alt="9-Patch Stretch" /> |
| *Neural background removal* | *Sharp 4096px, intact alpha* | *16-color authentic palette* | *Scales with zero corner distortion* |

| ControlNet++ Union SDXL ProMax (`canny` & `tile` @ 1024×1024) | Qwen-Image 2.1 Multi-Angles Orbit (`--multi-angles`) |
| :---: | :---: |
| <img src="docs/exemples/workflows_2d/cn_union_promax_sheet.png" width="100%" alt="ControlNet Union ProMax Canny and Tile" /> | <img src="docs/exemples/workflows_2d/qwen21_multi_angles_sheet.png" width="100%" alt="Qwen 2.1 Multi Angles Orbit" /> |
| *Single unified checkpoint via `--control-image --control-type canny\|tile --control-strength`* | *Multimodal VLM `--ref-image` + `<mva>` LoRA camera viewpoints (Research license)* |

---

<span id="workflow-hub"></span>
## 📦 Workflow Catalog by Domain

The engine ships **84 autonomous workflows**. Every workflow accepts natural language, enforces strict VRAM constraints, and outputs production assets:

```bash
uv run python main.py -w <workflow_name> [options]
```

### 🧱 1. 3D Meshes & Materials
| Workflow | What it does | 1-Line Example | Reference |
| :--- | :--- | :--- | :---: |
| **`material3d`** | Complete PBR texture pack (Albedo, Normal, ORM, Height) + Godot `.tres`, optional `--delight` & `--from-lib`/`--pbr-group` web-assets import | `uv run python main.py -w material3d "ancient gothic stone tile" -s 1024` | [Specs](docs/workflows_reference.md#11-material3d--production-pbr-texture-pack) |
| **`mesh3d`** | Parametric 3D meshes (`tile`, `cube`, `pillar`, `sphere`, `card`, `cutout`) via headless Blender | `uv run python main.py -w mesh3d "iron treasure chest" --shape cube` | [Specs](docs/workflows_reference.md#12-mesh3d--textured-3d-meshes-glb-via-headless-blender) |
| **`mesh_ia`** | **AI 2D image → volumetric closed 3D model (.glb)** via TRELLIS.2 / Pixal3D (Vulkan) | `uv run python main.py -w mesh_ia -i casque.png --res 512 --faces-cible 30000` | [Specs](docs/workflows_reference.md#17-mesh_ia--ai-volumetric-3d-objects-from-image-or-prompt-trellis2-gguf-vulkan) |
| **`skybox`** | 360° panoramic equirectangular sky + Godot `WorldEnvironment.tres` (IBL) | `uv run python main.py -w skybox "purple cosmic nebula starfield"` | [Specs](docs/workflows_reference.md#14-skybox--360-equirectangular-panoramic-environments) |
| **`voxel3d`** | Discretizes 2D sprites into 3D voxel models (.glb) with vertex colors | `uv run python main.py -w voxel3d -i potion.png --grid-size 32` | [Specs](docs/workflows_reference.md#13-voxel3d--discretized-3d-voxel-meshes-glb) |
| **`turnaround3d`** | Calibrated Front + Side orthogonal modeling sheets for Blender modeling | `uv run python main.py -w turnaround3d "dwarven warrior in plate armor"` | [Specs](docs/workflows_reference.md#15-turnaround3d--calibrated-orthogonal-modeling-sheets) |
| **`flowmap`** | Procedural vector velocity flowmaps + Godot 4 water/lava `.gdshader` | `uv run python main.py -w flowmap "molten lava river" --angle 45` | [Specs](docs/workflows_reference.md#16-flowmap--vector-velocity-flowmaps--waterlava-shaders) |
| **`asset_blendkit`** | Pulls CC0 assets from BlendKit: light Godot props (.glb) or Cycles décor plates | `uv run python main.py -w asset_blendkit --query "wooden barrel" --index 0` | [Specs](docs/workflows_reference.md#18-asset_blendkit--cc0-stock-assets-from-blendkit-godot-ready-props--youtube-compositing-plates) |

---

### 🎬 2. AI Video & Cinematics
| Workflow | What it does | 1-Line Example | Reference |
| :--- | :--- | :--- | :---: |
| **`monoplan_ia`** 🏆 | Single-take cinematic shot (LTX-2.5 + slow-mo + anti-jitter zoom + title card + **4K UHD** / `--hires` 1216×704) | `uv run python main.py -w monoplan_ia "dolly-in fortress on cliff" -i scene.png --4k` | [Specs](docs/workflows_reference.md#410-monoplan_ia--single-take-cinematic-shot-from-a-still-image-ltx-25--slow-motion--designed-zoom-) |
| **`open_water`** 🌊 | Procedural storm-sea silent clips (WebGL2 physics ocean, MIT) + perfect xfade loop | `uv run python main.py -w open_water --ow-loop` | [Specs](docs/workflows_reference.md#420-open_water--procedural-storm-sea-clips-open-water-mit--perfect-xfade-loop) |
| **`video`** | Hardware-accelerated T2V, I2V, and FLF2V (Wan 2.2, LTX-2.5) + optional `--upscale --upscale-mode seedvr2` | `uv run python main.py -w video "waterfall cascading in jungle" --frames 33` | [Specs](docs/workflows_reference.md#48-video--native-hardware-accelerated-video-generation-webm) |
| **`video_multishot`** 🏆 | Multi-cut video with continuous audio across cuts in a SINGLE generation pass (`--hires` 1216×704) | `uv run python main.py -w video_multishot -p "Shot 1. A hard cut to Shot 2..."` | [Specs](docs/workflows_reference.md#49c-video_multishot--multi-cut-video--continuous-soundtrack-in-one-generation-ltx-25-native-multishot) |
| **`h3_ref2va`** ⚡ | Video & sound via MiniMax-H3: **Ref2VA** (`-i` continuation) or **FL2VA** (`--init-img`/`--end-img`), `--turbo` | `uv run python main.py -w h3_ref2va -i intro.mp4 -p "dragon roars" --turbo` | [Specs](docs/workflows_reference.md#49-h3_ref2va--videoaudio-continuation-via-minimax-h3-ref2va-webm-with-sound) |
| **`cpp_3d_styles`** 🎭 | Procedural 6-second look clip from the cpp-3d-styles catalogue (630 styles, pure C++20 software raytracing, CPU-only, no model — auto Windows port, ffprobe-verified) | `uv run python main.py -w cpp_3d_styles --style-number 503` · `--style-query "rain soaked neon reflections" --style-preview 76` | [Specs](docs/workflows_reference.md#429-cpp_3d_styles--procedural-look-clip-cpp-3d-styles-catalogue-cpu-software-raytracing) |
| **`video_vace`** | Motion-locked video: reference image + `--control-video` frames or auto-extracted `--source-video` (`--control-extract canny\|edges_bold\|depth_proxy`, Wan 2.1 VACE distilled) | `uv run python main.py -w video_vace -i ref.png --source-video clip.mp4 --control-extract canny` | [Specs](docs/workflows_reference.md#49b-video_vace--motion-locked-video-reference-image--control-frames-wan-21-vace-lightx2v-distilled) |
| **`video_s2v`** | Speech-to-Video talking portrait: portrait (`-i`) + speech audio (`--audio`), Wan2.2-S2V 14B Q4_K_M (`512×512`, `33f @ 16 fps`, 4 steps LightX2V, auto cold `D:→C:` NVMe staging, `.webm` + `.mp4`) | `uv run python main.py -w video_s2v -i portrait.png --audio speech.wav -p "A person speaking calmly..."` | [Specs](docs/workflows_reference.md#49d-video_s2v--speech-to-video-talking-portrait-wan22-s2v-14b-lightx2v-4-step) |
| **`rife_interp`** | AI frame rate multiplication up to 60 FPS preserving alpha transparency | `uv run python main.py -w rife_interp -i spritesheet.png --factor 2` | [Specs](docs/workflows_reference.md#47-rife_interp--ai-frame-rate-multiplication-60-fps) |
| **`gif_export`** | Deterministic transparent GIF + APNG + RGBA frames from a video or PNG sequence (255-color palette invariant, alpha QA gate, optional Godot sprite sheet — ported from video-gif-studio, MIT) | `uv run python main.py -w gif_export -i clip.mp4 --width 640` | [Specs](docs/workflows_reference.md#54-gif_export--deterministic-transparent-gif-apng--rgba-frames-alpha-qa-gate) |

> 🎭 **[Showcase — original look clips](https://github.com/laurentvv/generator-assets/releases/tag/cpp-3d-styles-showcase-v1)**: three catalogue looks adapted in scene code and rendered locally on CPU — violet "Tram of the Void" (#503, *L'Héritier du Vide* mood), blue-paper piglets (#426), emerald/violet freezer neon (#341) — with the untouched originals for before/after comparison.

---

### 🔊 3. Music, Voice & Audio Design
| Workflow | What it does | 1-Line Example | Reference |
| :--- | :--- | :--- | :---: |
| **`music_bg`** | Seamless AI music loops (−30 LUFS bed + automatic sidechain ducking command) | `uv run python main.py -w music_bg "minimal techno groove, no vocals" --duration 20` | [Specs](docs/workflows_reference.md#43-music_bg--ai-music-loops-as-background-beds-minimax-music3--ace-step-15-gguf-vulkan) |
| **`chanson`** | Complete sung songs with French/English lyrics (`ACE-Step 1.5 xl-turbo`; `VocalRender-Pro` = `zh`-only) | `uv run python main.py -w chanson lyrics.txt --duration 180 -o song` | [Specs](docs/workflows_reference.md#410-chanson--full-songs-with-lyrics-ace-step-15-xl-turbo-vulkan) |
| **`musique_adn`** | Generates new music imposing the exact detected BPM and key of a reference (`-i` or `--ref-lib`) | `uv run python main.py -w musique_adn "gothic rock" -i ref.mp3 --duration 45` | [Specs](docs/workflows_reference.md#411-musique_adn--new-music-with-a-references-dna-auto-bpm--key-imposed-on-the-planner) |
| **`musique_ace_music`** | Direct text2music piece or song with vocals (ACE-Music V1 Flash q4_0, Vulkan; user-validated on metal and songs — add `--lyrics "[Verse]..."` for vocals) | `uv run python main.py -w musique_ace_music "melodic death metal, galloping riffs" --duration 30` | [Specs](docs/workflows_reference.md#428-musique_ace_music--direct-text2music-ace-music-v1-flash-vulkan) |
| **`audio_repaint`** | Surgical time-span repainting: `ACE-Step 1.5` bit-exact outside mask (MIT, `--lyrics`) or `SA3 Medium` fast Vulkan | `uv run python main.py -w audio_repaint --audio track.wav -p "brass solo" --repaint-start 12 --repaint-end 18` | [Specs](docs/workflows_reference.md#424-audio_repaint--surgical-time-span-audio-repainting-ace-step-15--sa3-medium) |
| **`audio_restaure`** | Speech repair (`RE-USE` Vulkan, OpenMDW-1.1) or 44.1 kHz music polish (`--restore-engine apollo`, `-1 dBTP` guard) | `uv run python main.py -w audio_restaure -i track.wav --restore-engine apollo` | [Specs](docs/workflows_reference.md#423-audio_restaure--audio-restoration-re-use-speech--apollo-441-khz-music) |
| **`audio_upscale`** | Audio super-resolution → 48 kHz mono (UniverSR: Vulkan ≤14 s + CPU fallback) | `uv run python main.py -w audio_upscale -i voice_16k.wav --upsr-variante speech` | [Specs](docs/workflows_reference.md#415-audio_upscale--audio-super-resolution--48-khz-universr) |
| **`voix_conversion`** | Re-voices a recording into another speaker timbre (Chatterbox `vc`, 24 kHz mono Vulkan) | `uv run python main.py -w voix_conversion --audio take.wav --voice-ref ref.wav` | [Specs](docs/workflows_reference.md#419-voix_conversion--re-voice-a-recording-chatterbox-voice-conversion) |
| **`voix_off`** | Expressive AI voice-over with voice cloning (Qwen3-TTS / VoxCPM2 / Drama 3 / KittenTTS2 / Phonon, `--voix-ref` or `--ref-lib`, −16 LUFS) | `uv run python main.py -w voix_off "Welcome!" --voix-ref speaker.wav` | [Specs](docs/workflows_reference.md#49-voix_off--expressive-ai-voice-over-with-voice-cloning-qwen3-tts--voxcpm2--fish-s2-pro--drama-3-gguf-vulkan) |
| **`voix_perso`** | Character voice lines with pitch shift, whisper filter, or hollow void effects | `uv run python main.py -w voix_perso "Halt!" --kokoro-voice am_onyx --hollow` | [Specs](docs/workflows_reference.md#417-voix_perso--english-character-voice-kokoro-preset-or-qwen3-voicedesign--validated-post-chains) |
| **`voix_robot`** | Metallic robot assistant voice (Kokoro + 120 Hz ring modulation) | `uv run python main.py -w voix_robot "System online. Initiating scan."` | [Specs](docs/workflows_reference.md#414-voix_robot--english-robot-voice-kokoro-82m--ring-modulation) |
| **`lfm3_tts`** | Fast local voice synthesis (LFM3-Audio-2B, llama.cpp Vulkan — faster than real time, FR/EN) | `uv run python main.py -w lfm3_tts "Bienvenue, voyageur." --tts-langue fr` | [Specs](docs/workflows_reference.md#421-lfm3_tts--fast-local-voice-synthesis-lfm3-audio-2b-llamacpp-vulkan) |
| **`indextts25_tts`** | IndexTTS2.5 zero-shot voice cloning (audio.cpp Vulkan — EN narration validated; reference loudness auto-normalized) | `uv run python main.py -w indextts25_tts "The night factory hums." --indextts-reference ref.wav` | [Specs](docs/workflows_reference.md#426-indextts25_tts--indextts25-voice-synthesis-audiocpp-vulkan-zero-shot-voice-cloning) |
| **`sous_titres`** | Word-timestamped subtitles (Qwen3-ForcedAligner Vulkan: `align` = exact transcript short clip, `asr` = long audio via Qwen3-ASR + Silero VAD) | `uv run python main.py -w sous_titres --audio narration.wav -p "Le transcript exact."` | [Specs](docs/workflows_reference.md#427-sous_titres--word-timestamped-subtitles-qwen3-forcedaligner-06b-audiocpp-vulkan) |
| **`retrait_voix`** | Vocal removal & stem separation: `htdemucs` (4 stems), `mel_roformer`/`bs_roformer` (SOTA 2-stem, `--apollo`), `sam` | `uv run python main.py -w retrait_voix -i track.mp3 --sep-engine mel_roformer --apollo` | [Specs](docs/workflows_reference.md#412-retrait_voix--vocal-removal--stem-separation-htdemucs-gguf-vulkan) |
| **`sfx`** | AI sound effect generation (Stable Audio 3, supports `--ref-lib` `web-assets` reference), procedural waveform synthesis, or curated CC0 SFX Kit (`--sfx-engine kit` + placement sidecar) | `uv run python main.py -w sfx "heavy sword slash metal impact" --duration 1.2` | [Specs](docs/workflows_reference.md#41-sfx--ai--procedural-sound-effects-synthesis) |
| **`sfx_track`** | Multi-event SFX track from the CC0 SFX Kit: sync-point placement (`start = moment − sync.at`), rate fitting, voiceover ducking, numpy mixdown | `uv run python main.py -w sfx_track --events events.json --voiceover "0.5-5.0"` | [Specs](docs/workflows_reference.md#41b-sfx_track--multi-event-sfx-track-from-the-wyzowl-sfx-kit-placement-methodology) |
| **`audio_ambience`**| Procedural seamless ambient soundscapes (dungeon, forest, storm) + Godot bus | `uv run python main.py -w audio_ambience "dark subterranean dungeon"` | [Specs](docs/workflows_reference.md#42-audio_ambience--procedural-seamless-looping-ambient-soundscapes) |
| **`beat_sync`** | Local beat/tempo analysis of a music file (numpy rms engine, no PyTorch) + beat-aligned cut/schedule plan | `uv run python main.py -w beat_sync -i music.mp3 --bpm 120` | [Specs](docs/workflows_reference.md#425-beat_sync--local-beat-analysis--beat-aligned-cut-plan-rms-engine-no-pytorch) |

---

### 👤 4. Humanoid 3D Characters (MakeHuman / MPFB2)
| Workflow | What it does | 1-Line Example | Reference |
| :--- | :--- | :--- | :---: |
| **`character3d`** | 2D portrait → rigged 3D body (.blend & .glb) with UV makeup, clothes & 4 studio renders | `uv run python main.py -w character3d --portrait face.png --character hero` | [Specs](docs/pipeline_personnages_3d.md) |
| **`makehuman_clothes`** | Generates modular quad wardrobe (.mhclo) adapting automatically to body morphology | `uv run python main.py -w makehuman_clothes "dark leather armor" --parts torso,pants` | [Specs](docs/pipeline_personnages_3d.md) |
| **`outfit`** | PBR retexturing of existing clothing meshes preserving 100% of sewing UV patterns | `uv run python main.py -w outfit --character hero --top "rough burlap tunic"` | [Specs](docs/pipeline_personnages_3d.md) |
| **`pose_control`** | Character sprite conditioned on OpenPose skeleton + rigged Godot scene (.tscn) | `uv run python main.py -w pose_control "dark knight" --pose slash_attack` | [Specs](docs/workflows_reference.md#25-pose_control--openpose-skeleton-guidance--rigged-godot-scenes) |
| **`animal_godot`** | Rigged animated animal pack (.blend) → Godot-ready `.glb` with verified `AN_*` clips | `uv run python main.py -w animal_godot -i wolf_rig.blend -o wolf_godot.glb` | [Specs](docs/workflows_reference.md#416-animal_godot--game-ready-animated-animal-pack-blend--glb-for-godot) |
| **`dance_sheet`** | Identity-consistent dance chain (VALIDATED end-to-end 2026-11-20): 16 dual-ref poses → numbered 2048² sheet → LTX-2.5 clip (zoom 1.0→1.0) → identity grid (~55 min, machine-local refs) | `uv run python main.py -w dance_sheet -o dance_v3` | [Specs](docs/workflows_reference.md#57-dance_sheet--identity-consistent-dance-sheet--clip-16-dual-ref-poses--2048-sheet--ltx-clip--identity-grid) |

---

### 🎨 5. 2D Sprites, Tiles & UI
| Workflow | What it does | 1-Line Example | Reference |
| :--- | :--- | :--- | :---: |
| **`generate`** | Isolated 2D game items with neural background removal, ControlNet++ Union ProMax (`--control-image`, `--control-type canny\|tile`, `--control-strength`), and Godot anchor centering | `uv run python main.py -w generate "gold shield with lion crest" --upscale` | [Specs](docs/workflows_reference.md#31-generate--standard-isolated-2d-game-asset) |
| **`qwen_image`** | Photorealistic T2I, compositing, `-r` VLM conditioning & `--multi-angles` orbit (`--qwen-turbo`, Research license) | `uv run python main.py -w qwen_image "ceramic vase" -i ref.png --multi-angles orbit` | [Specs](docs/workflows_reference.md#39-qwen_image--qwen-image-21-photorealistic-text-to-image-and-compositing-research-license) |
| **`moss_image`** | MOSS-Image-SFT text-to-image, strong in-image text rendering (Apache-2.0, commercial OK); default = VALIDATED 4-step LoRA ~97 s, `--no-lora` = 50-step CFG-3 teacher | `uv run python main.py -w moss_image "storefront sign 'MOSS'" --seed 42` | [Specs](docs/workflows_reference.md#310-moss_image--moss-image-sft-text-to-image-apache-20-in-image-text-rendering) |
| **`face_depth`** | Face-locked portrait: mediapipe depth pass from a reference face re-renders a NEW prompt with the same face pose AND close-up framing (fixes small-face melt; USER VALIDATED 2026-11-29) | `uv run python main.py -w face_depth -i portrait_ref.png -p "stern knight, dark fantasy" --seed 42` | [Specs](docs/workflows_reference.md#29-face_depth--face-locked-portrait-via-mediapipe-depth-pass) |
| **`spritesheet`** | 4-angle aligned character perspective sheet + Godot JSON frame atlas | `uv run python main.py -w spritesheet "undead skeleton warrior" --columns 4` | [Specs](docs/workflows_reference.md#32-spritesheet--multi-angle-character-sprite-sheet) |
| **`autotile_pack`** | 47-tile Wang / minimal 3×3 autotile atlas + pre-configured Godot 4 `TileSet.tres` | `uv run python main.py -w autotile_pack --biome-a "grass" --biome-b "dirt"` | [Specs](docs/workflows_reference.md#33-autotile_pack--47-tile-minimal-3x3-wang-autotile-atlas) |
| **`pixelart`** | Downsamples and quantizes sprites into retro hardware palettes (Pico-8, GameBoy) | `uv run python main.py -w pixelart -i item.png --palette pico8 --grid-size 64` | [Specs](docs/workflows_reference.md#35-pixelart--retro-palette-color-quantization--downsampling) |
| **`ui_9slice`** | Generates expandable UI frames/dialog boxes + Godot 4 `StyleBoxTexture.tres` | `uv run python main.py -w ui_9slice "golden fantasy dialog frame" --margin 32` | [Specs](docs/workflows_reference.md#37-ui_9slice--expandable-9-patch-frames--buttons) |
| **`rembg`** | Neural background removal (RMBG / BiRefNet ONNX) with zero white fringes | `uv run python main.py -w rembg -i sprite.png -o sprite_clean` | [Specs](docs/workflows_reference.md#38-rembg--high-precision-neural-background-removal) |
| **`alpha_qa`** | Alpha QA gate on a transparent PNG (fake checkerboard, coverage, border, specks, holes, halo — deterministic PASS/FAIL, exit 1 on FAIL) | `uv run python main.py -w alpha_qa -i sticker.png` | [Specs](docs/workflows_reference.md#55-alpha_qa--deterministic-alpha-qa-gate-on-transparent-assets) |
| **`icon_lottie`** | Animated icons (useAnimations 300 MIT Lottie icons) → transparent GIF / APNG / RGBA frames via node + python-lottie + resvg (exact tint `--lottie-color`, alpha QA report) | `uv run python main.py -w icon_lottie --icon heart --lottie-color 22c55e --size 128` | [Specs](docs/workflows_reference.md#56-icon_lottie--animated-icons-useanimations-lottie--transparent-gif--apng--frames) |
| **`upscale`** | AI Super-Resolution: ESRGAN Vulkan (alpha preserved) or **SeedVR2 3B** (`--upscale-mode seedvr2`) for images & video (auto QC gate, `--skip-qc` to override) | `uv run python main.py -w upscale -i clip.mp4 --upscale-mode seedvr2 --factor 2` | [Specs](docs/workflows_reference.md#52-upscale--4k-ai-super-resolution-esrgan-vulkan) |
| **`ocr_image`** | Local OCR on images & screenshots (MiniCPM-OCR-1.0 via llama-server — FR/EN, ~4 s/page, ~2 GB VRAM) | `uv run python main.py -w ocr_image -i screenshot.png` | [Specs](docs/workflows_reference.md#422-ocr_image--local-ocr-on-images--screenshots-minicpm-ocr-10-via-llamaserver) |
| **`image_vers_svg`** | Raster→SVG vectorizer (Unlimited-SVG 3.3B MoE via llama-server — stylized editable vectors, ≥1024 px auto-upscale, resvg PNG preview; NOT for precise polygon icons) | `uv run python main.py -w image_vers_svg -i keyframe.png --seed 42` | [Specs](docs/workflows_reference.md#311-image_vers_svg--rastersvg-vectorizer-unlimited-svg-llamaserver) |
| **`image_vers_pbr`** | Six-map PBR sets (base/depth/normal/roughness/metalness/AO) from existing textures (ComfyUI headless CPU, AI-free tensor math, 0 VRAM; metalness = weak heuristic map — `material3d` stays the PROD Godot path) | `uv run python main.py -w image_vers_pbr -i keyframe.png -d output/pbr_pack` | [Specs](docs/workflows_reference.md#19-image_vers_pbr--six-map-pbr-sets-from-existing-images-comfyui-headless) |

---

### 🧩 6. Craft Suite Integration (12 Headless Rust Apps)
15 workflows driving the open-source [Craft App Suite](https://getartcraft.com/apps) headless via CLI and MCP:
- **`miniature`** : YouTube thumbnails (1280×720) with gradient band and real typography (PhotoCraft).
- **`carte_fin`** : YouTube end cards with dark veil and centered CTA typography (PhotoCraft).
- **`icone_jeu`** : Scale-free flat vector icons in SVG + PNG for Godot UI (VectorCraft).
- **`rapport_deck`** : Benchmark measures → PDF deck with column charts (DeckCraft).
- **`doc_texte`** / **`classeur_donnees`** : Markdown to styled PDF (WordCraft) and CSV/JSON to XLSX (GridCraft).
- **`ocr_pdf`** : Text layer extraction & OCR fallback for scanned documents (PdfCraft).
- *See the [Craft Suite Reference](docs/workflows_reference.md#6-craft-suite-integration--12-headless-rust-apps) for the full list.*

---

<span id="quickstart"></span>
## ⚡ Quickstart in 3 Steps

### Step 1: One-Command Installation
Clone the repository and run the setup script for your OS (installs `uv`, syncs packages, and downloads pinned official Vulkan binaries):

```bash
git clone https://github.com/votre-compte/generator-assets.git
cd generator-assets

# Windows (PowerShell):
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1

# Linux / macOS (bash):
bash scripts/install_unix.sh
```

### Step 2: Download the Core Models
Download the lightweight base pack (~10 GB: Flux.1 Dev Q6_K, CLIP-L, T5-XXL, VAE, LFM2.5 Art Director):
```bash
uv run python scripts/download_models.py --pack base
```
*(Need video or music? Run `--pack video`, `--pack upscalers`, or see the [Model Download Guide](docs/installation.md#3-download-the-ai-models)).*

> 🔒 **Security first — see [Model Security (GGUF scanning)](#-security-every-gguf-model-is-scanned-before-its-first-run) below: every downloaded model file is statically scanned for hidden malware BEFORE its first run. Do not skip this.**

### Step 3: Produce Your First Asset!
```bash
# Generate a complete PBR material ready for Godot (or use --preset godot|doc2video):
uv run python main.py -w material3d "runic ancient dungeon stone floor" -s 1024 --preset godot

# Check prerequisites for a specific workflow before running:
uv run python main.py --check -w sous_titres

# Or launch the Web Console in your browser:
uv run python -m server    # → Opens http://127.0.0.1:8765
```

---

<span id="model-security"></span>
## 🔒 Security: Every GGUF Model Is Scanned Before Its First Run

> **⚠️ This is not optional.** GGUF files downloaded from community repositories are an attack surface: malware can be **hidden as an executable appended after the model weights** (a region model loaders never read) and **chat templates can be poisoned** with injected instructions that tell you — or your coding agent — to run commands or fetch remote scripts. Both threats are invisible at generation time.

The factory ships a static security gate around [`gguf-radar`](https://github.com/root0ne/gguf-radar) (MIT, YARA-based, **zero PyTorch** — it never executes the model or its template):

```bash
# Single file or folder (also works on a Hugging Face repo: gguf-radar scan <owner/name>):
gguf-radar scan <file-or-folder>          # exit 0 CLEAN · 2 SUSPICIOUS/MALICIOUS · 1 error

# Whole model park (C:\Modeles_LLM + D:\Modeles_LLM) with a sha256-keyed tracking file —
# unchanged files are never re-hashed or re-scanned; identical copies share one scan:
uv run python scripts/gguf_security_scan.py          # exit 0 park clean · 2 non-clean · 1 un-verdicted
uv run python scripts/gguf_security_scan.py --rescan # re-scan everything (e.g. after a gguf-radar update)
uv run python scripts/gguf_security_scan.py --prune  # drop entries for deleted files
```

**The rule (enforced in `AGENTS.md` §7):**
- Every GGUF newly downloaded or staged is scanned **BEFORE** its first run.
- `MALICIOUS` → **never run it** (delete + report back); `SUSPICIOUS` → manual review before any run; scanner `ERROR` → no verdict (re-attempted every run, origin check required).
- Tracking lives in `output/veille/gguf_security_scans.json` (verdict, sha256, architecture, overlay bytes, template risk per file).

Measured on the reference park: **100 GGUF files = 94 CLEAN, 0 suspicious, 0 malicious, 6 without verdict** (a known gguf-radar parser limit on large audio-model arrays — origin-checked manually instead). YARA signatures are an **additive filter, not a guarantee**: keep the gate, but treat model origins seriously too.

---

<span id="web-and-agents"></span>
## 🖥️ Web Console & AI Agent Interfaces

### 🌐 The Full-Python Web Console & `web-assets` Bridge
Prefer a visual dashboard over the CLI? Run `uv run python -m server`:
- Built with **FastAPI + Jinja2 + HTMX** (zero Node.js, zero npm, zero React bloat).
- Automatically inspects all 81 workflows and generates interactive forms.
- Features a **serialized GPU run queue** with automatic system load checks.
- Live log streaming (SSE), media gallery, and model inventory.
- **`web-assets` library integration**: resolve AI-eligible audio/image references (`--ref-lib`) or PBR material packs (`--from-lib`, `--pbr-group`) with `NO_AI` strictly excluded, and trigger optional library re-indexing via `--scan-web-assets`.

<span id="skill-ia"></span>
### 🤖 Built-in AI Agent Skill (`.agents/skills/generator-assets/`)
This repository is natively understood by AI coding agents (**ZCode, Claude Code, Gemini, Antigravity**):
- When an agent opens this workspace, it automatically loads `.agents/skills/generator-assets/SKILL.md`.
- You can prompt your agent in plain language: *"Generate a dark ambient music loop for my level and create a PBR stone material"*.
- The skill handles workflow routing, safety guardrails (VRAM load gate, English prompt formatting, fixed seeds), and output verification autonomously.

---

<span id="documentation"></span>
## 📚 In-Depth Documentation

To keep this landing page fast and readable, technical deep-dives have been organized into dedicated documentation modules:

- 📦 **[Complete Workflow Technical Reference](docs/workflows_reference.md)** — Exhaustive processes, inputs/outputs, and mathematical specs for all 75 pipelines.
- ⚡ **[Installation & System Setup Guide](docs/installation.md)** — OS requirements, Vulkan drivers, model pack tables, and environment variables.
- 🔄 **[Vulkan Engines Update & Build Manual](docs/guide_moteurs_vulkan.md)** — Automated builders, CMake scripts, backups, and rollbacks for `sd-cli` and `llama.cpp`.
- 🎬 **[Video Generation & 4K Mastering Architecture](docs/architecture_video.md)** — DiT architectures (Wan 2.2, LTX-2.5, H3), AMD AMF hardware encoder, and overnight rendering.
- 👤 **[Canonical 3D Character Pipeline](docs/pipeline_personnages_3d.md)** — MakeHuman / MPFB2 anatomical facial extraction, hm08 UV mapping, and wardrobe compilers.
- 🎮 **[Godot 4 Integration Guide](docs/workflows_reference.md#godot-4-integration)** — How to import `.tres`, `.glb`, and `.gdshader` files directly into your scenes.
- 🧠 **[Operational Memory Bank](docs/MEMORY_BANK.md)** — Hardware-measured benchmarks, validated recipes, and project lessons learned.

---

## 📂 Project Structure

```text
generator-assets/
├── core/                   # Engine core: config, CLI orchestrators, LLM enrichers, PBR generators
├── workflows/              # 83 autonomous media generation workflow implementations
├── godot_assets/           # Default output directory for engine-ready game assets
├── output/                 # Output directory for video renders, audio tracks, and contact sheets
├── scripts/                # Specialized helper utilities, downloaders, and Vulkan builders
├── data/                   # JSON registries, clothes catalogs, and color palettes
├── loras/                  # Local directory for SDXL and Flux LoRA models
├── docs/                   # Dedicated documentation modules, visual diagrams, and benchmarks
└── main.py                 # Unified CLI entrypoint and interactive shell
```

---

## 📄 License
This project is open-source under the **[MIT License](LICENSE)**.  
Model weights (Flux.1, Wan 2.2, LTX-2.5, MiniMax, Qwen) remain subject to their respective upstream licenses.
