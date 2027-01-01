---
name: generator-assets
description: Generates any media with the local generator-assets factory (C++ Vulkan/GGUF engines, zero PyTorch, zero cloud) — 2D images, sprites, PBR textures, 3D meshes .glb, AI image→3D objects (TRELLIS.2), 360° skyboxes, MakeHuman characters, music loops, TTS voice-over, robot voice, SFX, ambiances, AI video (Wan/LTX/MiniMax-H3) and 4K upscaling, via `uv run python main.py -w <workflow>`. Use this skill whenever the user wants to create, generate or produce any media asset (image, texture, material, 3D model, character, music, sound, voice, video) in this repository or from a consumer repository (ai-doc2video, video-analys-ia), or asks what the factory can do — even if they name no workflow. Provides the need→workflow routing table, the mandatory guardrails (system load check before heavy generation, English prompts, fixed seed) and the validated recipes.
---

# generator-assets — generate media with the local factory

This repository is a **universal local AI media factory**: 81 workflows orchestrated by a single CLI,
executed by C++/GGUF Vulkan engines (sd-cli, llama.cpp, audio.cpp, trellis.cpp, FFmpeg) — no cloud or
CUDA dependency. Your mission when this skill triggers: translate a media need into **the right
workflow command**, respecting the guardrails, then deliver the produced files.

## 1. How to launch a workflow

Always from the repository root (`C:\GIT\generator-assets`):

```bash
uv run python main.py -w <workflow> "<prompt or args>" [options]
```

- `-o <name>`: base name of the outputs (otherwise derived from the prompt);
- `--seed <N>`: fixed seed for A/B reproducibility;
- `--preset godot|doc2video`: consumer export preset (applies validated defaults without overriding explicitly passed flags; `doc2video` also runs a commercial license check);
- `uv run python main.py --check [-w <workflow>]`: checks that engines and models are detected (targeted per-workflow check when `-w <workflow>` is passed);
- `uv run python main.py --interactive`: interactive console (81-workflow menu) for human exploration;
- **web console (2026-10-11)**: `uv run python -m server` → http://127.0.0.1:8765 —
  full-Python UI (FastAPI+Jinja2+HTMX) piloting all 81 workflows: auto-generated forms
  from the live registry, serialized queue (one heavy job at a time), automatic load
  gate, live log/progress (SSE), output library with thumbnails/waveforms, uploads.
  For the HUMAN user; agents keep using the CLI (same subprocess contract);
- outputs land in `output/` (or its `<workflow>/` subfolder — since 2026-09-25 the default is `output/` everywhere; `godot_assets/` = validated reference assets only).

The full detail of each workflow (inputs, outputs, options, examples) is in
[`references/catalogue_workflows.md`](references/catalogue_workflows.md) — consult it as soon as the
routing below is not enough (precise options, durations, produced formats).

## 2. Guardrails BEFORE launching a generation

These rules come from `AGENTS.md` and real incidents — they are not decorative:

1. **System load check before any heavy generation** (anything that goes through sd-cli video,
   audio.cpp or trellis.cpp: `video`, `monoplan_ia`, `h3_ref2va`, `music_bg`, `chanson`, AI `sfx`,
   `musique_*`, `voix_*`, `mesh_ia`…):
   ```bash
   uv run python scripts/check_charge_systeme.py
   ```
   Exit 1 = machine busy → **wait for a free slot, do not launch** (documented incident:
   measured RTF 3.3× too slow because of GPU contention).
2. **Only one heavy generation at a time** — AMD RX 6950 XT 16 GB GPU, the engines fight for VRAM.
3. **Model prompts always in English** (image, music, video, voice descriptions — even if
   the user speaks French, the command carries an English prompt).
4. **Always set `--seed`** so you can reproduce/compare.
5. Never launch a generation while a batch is running, and never kill a running
   `audiocpp_cli.exe` / `ffmpeg.exe` / `sd-cli.exe`.
6. **Never test or benchmark cold-stored models directly from `D:\`** (`D:\Modeles_LLM\` is a slow USB 3.0 HDD): temporarily copy the target model(s) onto `C:\Modeles_LLM\` (NVMe) before launching, run the test from `C:`, then remove the temporary `C:` copy once done unless promoted to PROD.
7. **Scan any newly downloaded/staged GGUF before its first run** (security gate, adopted 2026-12-01 from `/eval-repos` → `root0ne/gguf-radar` v0.1.6, MIT, zero PyTorch):
   ```bash
   gguf-radar scan <file-or-folder>   # exit 0 CLEAN / 2 SUSPICIOUS|MALICIOUS / 1 error
   ```
   MALICIOUS = never run (delete + restatement to the user); SUSPICIOUS = manual review first. Static
   YARA scan (hidden executables appended after the weights + poisoned chat templates) — an additive
   filter, not a safety verdict. Also accepts HF repos (`gguf-radar scan <owner/name>`, reads only
   metadata/template; `-t`/`HF_TOKEN` for gated models). Whole-park pass with sha256-keyed tracking
   (never re-scans an unchanged file): `uv run python scripts/gguf_security_scan.py` (`--rescan` after
   a gguf-radar update, `--prune` for deleted files). Adoption controls: 3/3 CLEAN (MEMORY_BANK §1.7ab).
8. Optional `web-assets` index integration: `--ref-lib <query>` (`sfx`, `musique_adn`, `voix_off`, `qwen_image`) and `--from-lib`/`--pbr-group` (`material3d`) exclude `NO_AI` licenses; `--scan-web-assets` triggers non-blocking local re-indexing.

Contract of the consumer repositories (ai-doc2video, video-analys-ia): they call this CLI as a
subprocess with `check=True` from this directory, with load checked + English prompt + fixed seed.
Any CLI evolution must preserve this contract.

## 3. Need → workflow routing

### 🎨 2D image, sprites, UI (Flux.1 Dev / SDXL Vulkan engine)

| Need | Workflow | Example |
| :--- | :--- | :--- |
| Isolated 2D asset (item, monster, scenery, background, or ControlNet++ Union SDXL ProMax `--control-image` + `--control-type canny\|tile`) | `generate` | `-w generate "healing potion, dark fantasy game icon" -t prop -o potion` |
| Photorealistic image, in-image text, multimodal ref (`--ref-image`), multi-angle orbit (`--multi-angles orbit`), RGBA via prompt (PERSONAL use — Qwen RESEARCH license; `--qwen-turbo` = 8-step distilled, ~2 min) | `qwen_image` | `-w qwen_image "ceramic teapot" -i ref.png --multi-angles orbit --width 512 --height 512 --seed 42` |
| In-image text rendering T2I, clean layouts (COMMERCIAL OK — Apache-2.0; default = 4-step LoRA ~97 s @1024², `--no-lora` = 50-step CFG-3 teacher ~36 min; small secondary text garbles) | `moss_image` | `-w moss_image "storefront sign that says 'MOSS'" --seed 42` — prompt-quality lever: `references/moss_prompting_methodology.md` (OpenMOSS skill distillation, verdict pending `moss_prompt_ab` night A/B) |
| Product compositing blend into a backdrop — contact shadow + consistent lighting (PERSONAL use — Qwen RESEARCH license, ~7 min; input = WHITE-KEYED cutout paste, trigger `pengyu` first) | `qwen_image` + `-i` + `-l` | `-w qwen_image "pengyu Apply consistent lighting to the product, ..." -i composite_cutout.png -l "Qwenimag21_c2-st2000:1.0" --seed 42` |
| Multi-angle sprite sheet of a character | `spritesheet` | `-w spritesheet "goblin scout" -o goblin` |
| Thematic variants (fire/ice/poison…) | `variations` | `-w variations "elemental sword" --themes fire,ice` |
| Tileable texture (TileMap tile) | `tileable` | `-w tileable "mossy cobblestone floor"` |
| Retro pixel art (Pico-8, Endesga-32…) | `pixelart` | `-w pixelart -i image.png --palette pico8` |
| 9-patch frames/buttons | `ui_9slice` | `-w ui_9slice "stone dialog frame"` |
| 47-tile Wang autotile atlas | `autotile_pack` | `-w autotile_pack "cave walls"` |
| Clean cutout (transparent background) | `rembg` | `-w rembg -i image.png` |
| Alpha QA verdict on a transparent PNG (fake checkerboard / coverage / specks / holes / halo — deterministic, exit 1 on FAIL) | `alpha_qa` | `-w alpha_qa -i sticker.png` |
| Animated icon overlays (300 MIT Lottie icons → transparent GIF/APNG/frames, exact tint; requires node + resvg) | `icon_lottie` | `-w icon_lottie --icon heart --lottie-color 22c55e` |
| AI upscale (ESRGAN 2x/4x/4K alpha preserved, or SeedVR2 3B image & video `--upscale-mode seedvr2`; pre-upscale black/frozen/short QC gate unless `--skip-qc`) | `upscale` | `-w upscale -i clip.mp4 --upscale-mode seedvr2 --factor 2` |
| JSON pack of batch generations | `batch` | `-w batch --recipe recipe.json` |
| Local OCR on images/screenshots (FR/EN, ~4 s/page) | `ocr_image` | `-w ocr_image -i screenshot.png` |
| Transparent GIF / APNG / RGBA frames from a video or PNG sequence + optional Godot sprite sheet (255-color palette invariant, alpha QA gate) | `gif_export` | `-w gif_export -i clip.mp4 --width 640` or `-w gif_export -i frames_dir --fps 12 --key FF00FF --sprite-sheet` |

### 🧱 PBR textures & 3D (Flux + DeepBump + Blender + TRELLIS.2)

| Need | Workflow | Example |
| :--- | :--- | :--- |
| Complete PBR material pack + Godot `.tres` (`--delight` specular/shadow flattening; `--from-lib`/`--pbr-group` `web-assets` import) | `material3d` | `-w material3d "ancient gothic stone tile with purple runes" -s 1024` |
| Parametric 3D mesh `.glb` (slab, chest, pillar…) | `mesh3d` | `-w mesh3d "ornate iron chest" --shape cube` |
| **AI 3D object with real volume** from prompt or image | `mesh_ia` | `-w mesh_ia "obsidian dragon skull" --res 512` or `-i helmet.png` (`--mesh-moteur pixal3d` = one-pass flat colors, VALIDATED 2026-10-02; the pixal3d.cpp fork is installed at `C:\pixal3d` — see `C:\pixal3d\README_POSTE.md`, SV single-image path CLOSED 28-11: silent death reproduced in a clean VRAM window, fork kept only for multiview releases watch) |
| 360° equirectangular skybox + IBL | `skybox` | `-w skybox "purple cosmic nebula"` |
| Voxel 3D model for GridMap | `voxel3d` | `-w voxel3d -i sprite.png --grid-size 32` |
| **Rigged packed animated animal for Godot** (Quaternius, mocap packs) | `animal_godot` | `-w animal_godot -i wolf.blend -o wolf_godot.glb` — dedicated skill `blender-rig` for AI rigging/animation |
| **Identity-consistent dance sheet + clip (VALIDATED e2e 2026-11-20)**: 16 dual-ref poses → numbered 2048² sheet → LTX clip → identity grid, ~55 min | `dance_sheet` | `-w dance_sheet -o dance_v3` (refs/prompts machine-local under `--dance-dir`; `--dance-no-clips` = sheet only) |
| Orthogonal sheet to model in Blender | `turnaround3d` | `-w turnaround3d "dwarven warrior"` |
| Water/lava flowmap + Godot shader | `flowmap` | `-w flowmap "lava river" --angle 45` |
| Standard CC0 prop or décor plate (YouTube) | `asset_blendkit` | `-w asset_blendkit --query "wooden barrel" --list-assets` |

**`mesh_ia` (TRELLIS.2) — recipe**: iterate at `--res 512` (~11 min), master at `--res 1024`
(~55 min); `--faces-cible 30000` for a Godot prop (10,000 = standard prop, 2-3,000 = repeated
clutter). From a prompt, `mesh_ia` automatically chains `generate` (image → cutout → 3D). Each
output includes a **control contact sheet** (4 EEVEE views) — look at it before delivering, never
ship an unseen GLB.

**3D prerequisites**: these workflows go through **Blender headless** — mandatory for `mesh3d`,
`voxel3d`, `asset_blendkit` and the whole MakeHuman suite (which additionally requires the MPFB2
addon); optional for `mesh_ia` (decimation/contact sheet skipped if Blender is absent). Executable
resolution: `BLENDER_PATH` → PATH → newest installed version under `C:\Program Files\Blender Foundation\Blender *\` (glob, follows upgrades — audit 25-12); `--check`
detects it. Godot game-ready standards (triangle budgets, `SM_`/`MAT_`/`T_` naming, LOD ratios,
texel density, `-colonly` collision, validation checklist, MPFB/BlendKit pitfalls):
[`references/pipeline_3d_blender.md`](references/pipeline_3d_blender.md).

### 👤 Humanoid characters (MakeHuman / MPFB2)

| Need | Workflow |
| :--- | :--- |
| 2D portrait → full 3D body (.blend/.glb, makeup, Mixamo rig, Cycles renders) | `character3d` / `character_makeup` |
| Modular quad MakeHuman clothing from a theme | `makehuman_clothes` |
| Recolor/retexture of an existing character's wardrobe | `outfit` |
| OpenPose-guided sprite (real ControlNet, validated 26/09) + rigged Godot scene | `pose_control` |
| Face-locked portrait: new style with the reference face's pose + close-up framing (mediapipe depth pass, USER VALIDATED 29-11) | `face_depth` |
| Multi-emotion portrait gallery for RPG dialogs | `rpg_portrait` |

**Validated face-depth recipe (2026-11-29, MEMORY_BANK 1.7z)**: `face_depth` conditions generation on a mediapipe-rasterized depth pass of a reference face via **ControlNet++ Union SDXL ProMax** (`--control-type depth`, strength 0.85, Juggernaut-XL-v9 Q8_0 split GGUF + clip_l/clip_g/sdxl_vae). Prefer the default `closeup_depth` pass (full-frame face at 70% canvas) — it is the validated fix for the small-face melt failure mode; `depth` (frame-relative) under-conditions small faces. Split SDXL GGUF checkpoints now route through their own `generer_image_vulkan` branch (`est_modele_sdxl_gguf`) instead of the Flux branch.

**Validated pose/animation recipe (2026-09-26, MEMORY_BANK §1.29)**: `pose_control` now
**REALLY** conditions generation on the skeleton via **ControlNet OpenPose SDXL xinsir**
(résolu par `chercher_fichier_modele` — fichier sur `D:\Modeles_LLM\` depuis le 29-11, 2,5 GB, `--control-strength 0.9`,
upstream prerequisite PR #1752 present in our pinned binaries) — if the file is missing, automatic
prompt-only fallback. For a **character animation** (multi-frame sprite): choreography of a GLB
rig → COCO keypoints per frame (Blender headless, scripts `scripts/proto_anim_controlnet/`),
frame-by-frame generation with **txt2img + ControlNet 1.0 + IP-Adapter Plus 0.45 on ONE appearance
reference aligned with the prompt**. ⚠️ Measured pitfalls: star-pattern img2img (init = frame 0)
**anchors the pose** (at 0.55 the character stops moving — use txt2img + IP-Adapter); **too-strong
IP-Adapter (≥ 0.7) also crushes the pose** (convergence towards the reference's pose → motionless
character) → stay ≤ 0.5 for a dynamic action; choose a **cyclic choreography, readable from the
side** (Run > Punch — a FRONT-view attack is foreshortened, nearly static 2D skeleton); non-cyclic
loop → assemble as a ping-pong GIF. Cost: ~50 s/frame at 768×1024, VRAM ~9 GB.

→ The detailed guide (absolute UV/`.mhclo` rules, bilingual 177-model catalog) is in
[`GUIDE_AGENT_IA_HABILLAGE.md`](../../../GUIDE_AGENT_IA_HABILLAGE.md) — read it for any MakeHuman
work.

### 🔊 Audio, music, voice (audio.cpp / qwentts.cpp / FFmpeg)

| Need | Workflow | Example |
| :--- | :--- | :--- |
| Background music loop (−30 LUFS bed, game or YouTube voice-over) | `music_bg` | `-w music_bg "dark ambient drone, 70 BPM" --bpm 70` |
| Complete song WITH lyrics (FR/EN via ACE-Step `xl-turbo`; VocalRender-Pro is `zh`-only) | `chanson` | `-w chanson --paroles "..." --style "synthpop"` |
| New music with the DNA of a reference (imposed BPM/key; `-i` or `--ref-lib`) | `musique_adn` | `-w musique_adn -i track.wav` |
| Music with the essence of a reference (SA3 init_audio) | `musique_essence` | `-w musique_essence -i track.wav` |
| Direct text2music piece/song with vocals (ACE-Music V1 Flash, Vulkan; validated on metal and songs — `--lyrics "[Verse]..."` for vocals, caption auto-instructs singing) | `musique_ace_music` | `-w musique_ace_music "melodic death metal..." --duration 30` |
| Re-style an existing track (ACE-Step cover, duration locked, CPU) | `acestep_cover` | `-w acestep_cover --audio track.wav -p "<style>" --seed 42` |
| Surgical time-span repainting (`ACE-Step 1.5` bit-exact MIT or `SA3 Medium` fast Vulkan) | `audio_repaint` | `-w audio_repaint --audio track.wav -p "cello break" --repaint-start 4 --repaint-end 9` |
| Beat/tempo analysis of a music file + beat-aligned cut plan (numpy rms engine, no PyTorch — review beats.json: half/double-tempo risk) | `beat_sync` | `-w beat_sync -i music.mp3 --bpm 120 --beats-per-cycle 2` |
| Vocal removal / stem separation (`htdemucs`, `mel_roformer`, `bs_roformer`, optional `--apollo`, or `sam`) | `retrait_voix` | `-w retrait_voix -i track.wav --sep-engine mel_roformer --apollo` |
| Expressive FR voice-over (qwen3-tts/VoxCPM2/Fish/Drama 3 cloning, kitten2/phonon zero-shot; `--voix-ref` or `--ref-lib`) | `voix_off` | `-w voix_off "Bonjour"` `--voix-ref voice.wav` |
| EN character voice (Kokoro preset or Qwen3 VoiceDesign + pitch/whisper/hollow) | `voix_perso` | `-w voix_perso "..." --kokoro-voice am_onyx` |
| Fast local voice synthesis, faster than real time (LFM3-Audio-2B, llama.cpp Vulkan, FR default) | `lfm3_tts` | `-w lfm3_tts "Bienvenue, voyageur." --tts-langue fr --tts-voix female` |
| IndexTTS2.5 zero-shot voice cloning (audio.cpp Vulkan, EN narration validated; mandatory `--indextts-reference`, loudness auto-normalized) | `indextts25_tts` | `-w indextts25_tts "The night factory hums." --indextts-reference ref.wav --indextts-seed 42` |
| Word-timestamped subtitles from audio (ForcedAligner Vulkan; `align` = exact transcript short clip via `-p`, `asr` = long audio via Qwen3-ASR + Silero VAD) | `sous_titres` | `-w sous_titres --audio narration.wav -p "Le transcript exact."` or `--st-mode asr` |
| Re-voice a recording in another voice (Chatterbox VC, 24 kHz) | `voix_conversion` | `-w voix_conversion --audio take.wav --voice-ref target_voice.wav` |
| EN robot voice (validated kokoro + ringmod recipe) | `voix_robot` | `-w voix_robot --texte "..."` |
| Audio super-resolution → 48 kHz (16k voice / 24k music) | `audio_upscale` | `-w audio_upscale -i voice_16k.wav --upsr-variante speech` |
| Audio restoration — speech repair (`RE-USE` OpenMDW) or 44.1 kHz music (`--restore-engine apollo`, `-1 dBTP` guard, MIT) | `audio_restaure` | `-w audio_restaure -i track.wav --restore-engine apollo` |
| Emotional character voice + Godot lip-sync | `tts_dialogue` | `-w tts_dialogue --texte "..." --emotion angry` |
| SFX sound effect (procedural or AI; optional `--ref-lib` `web-assets` sample; CC0 curated kit: `--sfx-engine kit` + `--sfx-kit-id` or prompt search, placement `.kit.json` sidecar) | `sfx` | `-w sfx "sword swing whoosh"` · `-w sfx --sfx-engine kit --sfx-kit-id data-countup-medium` |
| Multi-event SFX track from the CC0 kit (sync-point placement, voiceover ducking, rate fit, numpy mixdown) | `sfx_track` | `-w sfx_track --events events.json --voiceover "0.5-5.0"` · inline `--events '[{"sound":"impact-light-firm","moment":1.3}]'` |
| Seamless loopable sound ambiance | `audio_ambience` | `-w audio_ambience "forest night, wind"` |

**Validated audio recipes**: `music_bg` → `[Instrumental]` (no vocals) for instrumental beds; the
production output is a −30 LUFS bed with possible ducking; `voix_robot` = fixed validated recipe
(kokoro `af_heart`, pitch +30%, ringmod 120 Hz, atempo 0.65, gain −4 dB) — do not improvise other
settings without user agreement; `audio_upscale` = UniverSR validated for voice ("perfect") and
music ("very good") — Vulkan first + CPU fallback (v0.9.4: Vulkan bit-equivalent but capped at
~14 s of input, longer falls back to CPU RTF ~41-50), **MONO output**, refuse inputs > 24 kHz
(already full band); `audio_restaure` = RE-USE NemotronLabs F32 Vulkan validated on degraded voice ("OK") —
output = input rate/channels/length, F32 package MANDATORY on Vulkan (F16/Q8 broken), deterministic
within a binary version (ggml arithmetic changes across audio.cpp versions alter the floats); **Apollo** (`--restore-engine apollo` / `--apollo` on `retrait_voix`) validates 44.1 kHz Vulkan restoration (`RTF ~0.074`) with mandatory `-1.0 dBTP` peak normalization; **`retrait_voix --sep-engine mel_roformer`** runs ~7.2x faster than `bs_roformer`; **`audio_repaint`** gives bit-exact outside-mask preservation via `acestep` (MIT CPU) or ~27x faster coherent variations via `sa3` (Vulkan, Community License); **VocalRender-Pro** (`core/chant_score.py`) is `zh`-only (keep FR/EN singing on `chanson` ACE-Step 1.5).

### 🎬 AI video (Wan 2.1/2.2, LTX-2.5, MiniMax-H3 — sd-cli Vulkan)

| Need | Workflow | Example |
| :--- | :--- | :--- |
| Cinematic shot from a still image (slow-mo, designed zoom, `--hires` native 1216×704) | `monoplan_ia` | `-w monoplan_ia -i frame.png --prompt "camera slowly pans..."` |
| Video from prompt or image (Wan/LTX, .webm) | `video` | `-w video "cyberpunk street, neon rain"` |
| **Motion-locked video** (ref image + `--control-video` frames or `--source-video` + `--control-extract canny\|edges_bold\|depth_proxy`, Wan 2.1 VACE LightX2V distilled 8 steps — VALIDATED 2026-10-01) | `video_vace` | `-w video_vace -i ref.png --control-video skeletons/ -p "a knight running through a misty forest"` |
| **Multi-cut video + soundtrack** (several named cuts in ONE LTX-2.5 T2V generation, audio continuity across cuts — VALIDATED 2026-10-02; `--hires` 1216×704 @ 33f VALIDATED 2026-11-14) | `video_multishot` | `-w video_multishot -p "wide shot of a keeper on a pier. A hard cut transitions to a lantern close-up. The storm ambience continues across the cut, with waves and distant thunder"` |
| **Speech-to-Video talking portrait** (portrait `-i` + speech `--audio`, Wan2.2-S2V 14B Q4_K_M + wav2vec2 + LightX2V 4 steps, 512×512 33f@16fps, auto cold `D:→C:` NVMe staging, `.webm`+`.mp4` — VALIDATED 2026-11-14) | `video_s2v` | `-w video_s2v -i portrait.png --audio speech.wav -p "A person speaking calmly and clearly..."` |
| **Continue an existing video (`-i`) or morph keyframes (`--init-img`/`--end-img`) + SOUND** (MiniMax-H3 — FL2VA 22f VALIDATED 2026-11-14; use expressive keyframes/motion rather than plain turnaround) | `h3_ref2va` | `-w h3_ref2va -i clip.webm --prompt "..." --turbo` |
| 60 fps interpolation (RIFE) | `rife_interp` | `-w rife_interp -i clip.webm` |
| 4×4 VFX particle sheet | `vfx_flipbook` | `-w vfx_flipbook "fire explosion"` |
| Animated texture/shader loop | `anim_loop` | `-w anim_loop -i texture.png` |
| Procedural storm-sea backdrop loop (WebGL2 physics ocean, MIT; silent; GPU-light ~1.5 min/10 s 1080p24; loops need `lightning=0` in `--ow-params`) | `open_water` | `-w open_water --ow-loop` |
| Procedural 6-second look clip from the cpp-3d-styles catalogue (630 styles — photoreal to paper-craft; pure C++20 software raytracing, CPU-only, no model, GPU stays free; ~2 min/clip 1024×576; auto Windows port + ffprobe-verified 144 frames; USER VALIDATED 2026-12-15) | `cpp_3d_styles` | `-w cpp_3d_styles --style-number 503` or `--style-query "rain soaked neon reflections" --style-preview 76` |
| Style consistency across assets (IP-Adapter) | `ip_adapter` | `-w ip_adapter -i reference.png` |

**`h3_ref2va`: ALWAYS `--turbo`** (distilled 8-step LoRA, user-validated: ~38 min instead of
~70 min for 22 frames, quality ≥ baseline). The 20-step mode is only for explicit quality A/B
requests. 4K YouTube masters go through `scripts/conform_youtube_hd.py`.

**⚠️ Common video pitfall (state as of 2026-11-14 — `sd-cli` pinned at `master-1092-5d78740`, 6/6 legs PASS; check `docs/MEMORY_BANK.md` §1.16-1.19 & §1.56 before any video render)**: MiniMax-H3 (Ref2VA + FL2VA `--init-img`) and **LTX-2.5** (`video_multishot` T2V + `monoplan_ia` I2V) both run cleanly on the main build (`C:\SD\sd-cli.exe`, `#2181` small-BAR heap mask; `DEFAULT_SD_CLI_LTX` resolves to the same binary). **SeedVR2 3B** (`-M dgl`) runs natively on Vulkan0 (`--upscale-mode seedvr2`), and `#2341` enables `<image:...>` vision mmproj on Qwen. **LTX prompt pitfall (10-08): an OOD hybrid-humanoid subject ("scarecrow with a glowing carved pumpkin head…") collapses the model to its talking-person prior — prompt ignored, photoreal man rendered; use objects/scenes/standard humans as subjects**:
```bash
# monoplan_ia / video_multishot (LTX routes): run directly — NO override since 2026-10-23:
uv run python main.py -w monoplan_ia ...
```
`h3_ref2va` runs on the main build directly (workflow default — NO override). Reliable video:
**Wan T2V/I2V ≤ ~20 frames with `--vae-on-cpu`** (`video`
workflow, validated 23-24/09). Rule: **any sd-cli matrix/validation runs on a freshly rebooted
machine** (an LTX/H3 verdict can depend on the VRAM held by the desktop).

**LTX-2.5 prompting (official docs.ltx.io rules, 2026-10-01)**: single flowing paragraph,
present-tense action verbs, 4-8 sentences; ALWAYS add an audio sentence (ambience / music /
speech — dialogue in quotation marks with the language) since the model generates the soundtrack
from it. Frame count = 1 + a multiple of 8. CFG stays 1.0-1.5 max (distilled; negative prompt
inert at 1.0). Multi-shot prompts: name the cut in prose ("A hard cut transitions to..."),
re-identify recurring subjects, and state audio continuity across the cut.

## 4. Durations and expectations (RX 6950 XT, order of magnitude)

| Generation | Typical duration |
| :--- | :--- |
| Flux image 1024² | ~1-2 min |
| `music_bg` 30 s loop | ~1-3 min |
| `mesh_ia` res 512 / res 1024 | ~11 min / ~55 min |
| `monoplan_ia` 5 s shot | ~10-30 min |
| `h3_ref2va` 22 frames turbo | ~38 min |
| `video_s2v` 33 frames 512×512 (4 steps) | ~24.1 min compute (+2.9 min cold `D:→C:` stage) |

Warn the user about the duration before launching; propose a low-resolution iteration when one
exists.

## 5. After generation

- Deliver the produced file paths (not just "it's done") + the seed used;
- **Subjective rendering (music, voice, aesthetics): systematically submit for user
  listening/validation** before any industrialization;
- **User-verdict deliverable = self-contained VALIDATION HTML page** (pattern:
  `output/tests_nuit/build_validation_html_20261124.py` — base64 media, players,
  ✅/❌/⚠️ verdict buttons + note, localStorage, copy-back recap), generated at test
  end and opened in the browser + sound. A raw file path is NOT a validation deliverable;
- **Verdict vocabulary for subjective outputs** (ported from the humanoit fitting skills):
  **PASS** = the user cleared THIS exact version (evidence named: file + seed) — an interim
  render or "improved vs last try" is NOT a PASS; **REWORK** = a visible/audible defect
  remains → fix and re-run the SAME comparison; **UNVERIFIED** = proof missing (no listen,
  no screenshot, no gate run) → obtain it before reporting done. Measured numbers (RTF,
  VRAM, gate exits, durations) never confer subjective-quality approval — only listening or
  looking does. Metrics decide deterministic gates (`alpha_qa`, QC pre-upscale, load check),
  humans decide looks;
- Repository rule: a user-validated test becomes a workflow; a non-validated test is recorded in
  `docs/MEMORY_BANK.md` — never create a workflow for a non-validated recipe;
- Operational pitfall encountered → record it in `docs/MEMORY_BANK.md` (section of the relevant
  domain).

## 6. Going further

| Question | Where to look |
| :--- | :--- |
| Full workflow detail (inputs/outputs/options/examples) | [`references/catalogue_workflows.md`](references/catalogue_workflows.md) |
| Game-ready 3D standards (budgets, naming, LOD, checklist), Blender/MPFB/BlendKit prerequisites, pitfalls, **§6 IA-mesh finish pipeline (Pixel Match / retopo / prop-sheet concepts from AssetFurnace)**, **§7 blind visual review (scripts/blind_review.py + blind_ab.py, ported from Haoming9527/realistic)**, **§8 numeric review kit (checks/video_verify/closeups/loudness/evidence + scripts/render_turntable.py, ported 2026-12-31 /pepites x8)** | [`references/pipeline_3d_blender.md`](references/pipeline_3d_blender.md) |
| Reference doc, showcases, installation procedures | [`README.md`](../../../README.md) & [`docs/workflows_reference.md`](../../../docs/workflows_reference.md) |
| MakeHuman clothing/texturing | [`GUIDE_AGENT_IA_HABILLAGE.md`](../../../GUIDE_AGENT_IA_HABILLAGE.md) |
| Validated stacks & pitfalls per domain | [`docs/MEMORY_BANK.md`](../../../docs/MEMORY_BANK.md) |
| Post-generation video/audio editing (cut/join, 9:16 reframe, captions, loudness, platform export+compliance) | skill `ffmpeg-skill` (vendored kajisho5/ffmpeg-skill v2.7.0, smoke-tested 2026-10-09; vendored copy no longer on disk — see MEMORY_BANK §1.41 for the history) (MEMORY_BANK §1.41; run its scripts with `python`, not `python3`) |
| Repository conventions, watch, engine update process | [`AGENTS.md`](../../../AGENTS.md) |
| Local engines (versions, validated commands) | `C:\SD\README.md`, `C:\audio-cpp\README.md`, `C:\ffmpeg\README.md`, `C:\trellis\README.md` |
