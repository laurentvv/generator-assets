# 3D pipeline: Blender headless → GLB → Godot

Prerequisites, game-ready standards and pitfalls for any 3D asset produced by the factory
(`mesh3d`, `mesh_ia`, `voxel3d`, `asset_blendkit`, MakeHuman suite
`character3d`/`makehuman_clothes`/`outfit`). Standards adapted from the blender-skills pack
(arjun988, MIT) — only the engine-agnostic part was retained: here everything is **headless CLI**
(`blender --background --python`), no MCP addon. The budgets are "AAA-informed" orders of
magnitude, to be adjusted per project.

## 1. Prerequisites (blocking depending on the workflow)

| Component | Required by | Detail |
| :--- | :--- | :--- |
| **Blender (any installed version)** | `mesh3d`, `voxel3d`, `asset_blendkit` (blocking); `mesh_ia` (optional: decimation + control contact sheet silently skipped if absent); MakeHuman suite (blocking) | Resolution `core/blender_ops.py::trouver_blender()`: env `BLENDER_PATH` → `blender` in the PATH → newest `C:\Program Files\Blender Foundation\Blender *\blender.exe` (glob over installed versions — a hardcoded enumeration broke at the 5.2→5.3 upgrade, audit P0 2026-12-25). `uv run python main.py --check` detects it |
| **MPFB2 addon** | `character3d`, `character_makeup`, `makehuman_clothes`, `outfit` | Extension `bl_ext.user_default.mpfb` installed in Blender; data dir = highest installed version's `%APPDATA%\Blender Foundation\Blender\<latest>\mpfb\data\data` (env override `MPFB_DATA_DIR`, cf. `core/config.py::mpfb_data_dir`) |
| **BlenderKit addon connected** | `asset_blendkit` | Login done **once in the GUI** (the API key is only readable inside the Blender process, never out of process); the code forces the CC0 license |
| **Falling Leaves addon** | (GUI only — autumn foliage ambience plates, no workflow) | Extension `bl_ext.user_default.falling_leaves` v1.7.0 (GPL-3.0+, official platform) installed 2026-11-17, smoke-tested (MEMORY_BANK §1.64). **BUG: `add_wind` resets Leaf Count to 25 — apply wind first or re-apply settings after**; wind strength on the `Wind_FallingLeaves` field, not the panel props |

Blender is always invoked as a headless subprocess with generated bpy scripts
(`--background --python`); success is detected via stdout markers (`SUCCESS:`,
`RENDERS_RESULT_JSON:`) — always check the announced output files, not only the return code.

## 2. Game-ready standards (Godot 4 target)

### Units, axes, scale
- **1 Blender unit = 1 meter**; export as **GLB, +Y up** (already the case: `export_yup=True` on
  the MPFB side, GLB everywhere else).
- Check the scale at Godot import with a known reference (door ≈ 2 m tall, floor at y = 0).

### Naming (engine prefixes)
| Type | Prefix | Example |
| :--- | :--- | :--- |
| Mesh | `SM_` | `SM_Weapon_Rifle_A`, `SM_Prop_Crate_Wood_01` |
| Material | `MAT_` | `MAT_Metal_Painted_Red` |
| Texture | `T_` | `T_Console_BC`, `T_Console_N`, `T_Console_ORM` |
| Animation | `AN_` | `AN_Door_Open` |
| Armature | `ARM_` | `ARM_Robot_Loader` |

Rules: PascalCase + underscores, `_01` (not `_1`), descriptive (not `SM_Thing`), **≤ 64
characters**. Texture suffixes: `_BC` albedo, `_N` normal, `_ORM` packed (R=AO, G=Roughness,
B=Metallic), `_E` emission. NB: this repo's `material3d` outputs use their own suffixes
(`_albedo/_normal/_orm…`) — rename to the convention above when integrating into the game.

**Godot collision**: at GLB import, Godot 4 automatically generates collision shapes for nodes
suffixed `-col`, `-colonly` (trimesh), `-convcol`, `-convcolonly` (convex) — not the `COL_`/`UCX_`
convention (Unreal). For a simple decorative prop, prefer `-convcolonly` on a low-poly proxy
rather than the full trimesh.

### Triangle budgets
| Category | Tier | Tris |
| :--- | :--- | :--- |
| Props | Hero (held, close-up) | 15,000–50,000 |
| Props | Standard (scene, medium distance) | 5,000–15,000 |
| Props | Background / clutter | 500–5,000 |
| Props | Small (pieces, debris) | 100–500 |
| Characters | Hero | 50,000–100,000 |
| Characters | NPC | 20,000–40,000 |
| Characters | Crowd | 5,000–10,000 |
| Environment | 2 m modular wall / floor slab | 200–800 / 100–400 |
| Environment | Hero building / hero rock | 5,000–20,000 / 1,000–5,000 |
| Environment | Realistic / stylized tree | 5,000–15,000 / 200–2,000 |

Direct mapping onto `mesh_ia --faces-cible`: **30000 = hero prop, 10000 = standard prop,
2,000–3,000 = repeated clutter, ≥ 8000 if the silhouette is highly curved**. Lowpoly style: −50
to −90%.

If over budget: remove internal/non-visible faces, move detail to the normal map, build a LOD
chain before final validation.

### LOD
| LOD | % tris | Distance |
| :--- | :--- | :--- |
| LOD0 | 100% | 0–10 m |
| LOD1 | 50% | 10–25 m |
| LOD2 | 25% | 25–50 m |
| LOD3 | 10% | 50 m+ |

In this repo, decimation goes through `mesh_ia --faces-cible` (Decimate **COLLAPSE**, delimiters
`SHARP`/`UV` — preserves UVs). In manual Blender: `planar` suits hard-surface, `collapse` for
organic. Naming `SM_Asset_LOD0…LOD3`.

### Textures & materials
| Tier | Resolution | Texel density |
| :--- | :--- | :--- |
| Hero | 2048–4096 | 512–1024 px/m |
| Standard | 1024–2048 | 256–512 px/m |
| Background | 512–1024 | 128–256 px/m |

Texel density = resolution ÷ physical size (m) — e.g. 1024 px over 2 m = 512 px/m; stay
consistent across assets in the same scene. Materials per asset: hero 3–5, standard 1–2, modular
kit 1 (atlas). The repo pipeline produces **Principled BSDF** → natively converted to glTF/Godot
PBR; the expected ORM packing is R=AO, G=Roughness, B=Metallic.

## 3. Pre-delivery validation checklist (headless)

1. **Look at the asset** — never deliver an unseen GLB: `mesh_ia` control contact sheet (4 EEVEE
   orbital views 900²), `character3d` Cycles renders, `asset_blendkit` preview. Subjective
   render → submit to the user (repo rule).
2. **Audit**: triangle count vs budget (was `--faces-cible` really applied?), material count,
   scale, no visible inverted normals on the sheet.
3. **Godot import test**: correct scale (known reference), imported materials
   (StandardMaterial3D), collision if required (`-colonly`), readable silhouette at gameplay
   distance, animations as named clips if applicable.

Typical report: PASS/FAIL status, polycount (vs budget), material count, dimensions, issue(s)
found + fix applied, views checked.

## 4. Consolidated pitfalls (Blender / MPFB / BlendKit)

- **Mixamo rig order BEFORE the `.mhclo`**: otherwise the clothes are not skinned
  (`creer_corps_personnage_mpfb` guarantees the order — respect it in any derived script).
- **Area lights**: add `TRACK_TO` constraints toward the target (they point in −Z by default).
- **MPFB head renders**: disable the "delete" MASK modifiers before rendering.
- **MakeHuman face UVs (hm08)**: the face island lives in X ∈ [1450..2000] — do not move it
  during MakeUp ink layers.
- **Headless BlendKit**: the addon's local daemon is unusable with `--background` → go through
  `scripts/blendkit_blender_job.py`; read the API key from the preferences **before**
  `read_factory_settings` (which resets them); **absolute** paths in the job JSON; EEVEE
  saturates some scenes → switch the render to Cycles HIP.
- **Blender absent**: `mesh_ia` silently returns `None` for decimation/contact sheet
  (non-blocking) — check that the expected outputs exist before announcing delivery.

## 5. Mini brief before any 3D game asset ("director" pattern)

Four questions before launching — they determine workflow and budget:
1. **Type**: prop / character / environment / voxel?
2. **Tier**: hero (close-up), standard (scene), background (clutter)? → triangle + texture
   budget §2.
3. **Target**: Godot game (GLB + §2 standards) or YouTube render (raw quality, flexible
   budgets)?
4. **Animated/rigged?** → rig required (`character3d`), `AN_*` clips, plan topology margin on
   the deformation zones.

Typical hero-prop chain: `generate` (concept) → `mesh_ia --res 512` iteration (~11 min) →
`mesh_ia --res 1024` master (~55 min) → `--faces-cible 30000` → §3 checklist. After user
validation, the recipe becomes a workflow (repo rule).

## 6. IA-mesh finish pipeline (concepts from AssetFurnace — inspiration, not adoption)

Source: [Bingeljell/image-to-3dlab](https://github.com/Bingeljell/image-to-3dlab) ("AssetFurnace",
Apache-2.0, eval 2026-11-26): an orchestrator turning prompt/image into a rigged + animated GLB.
**Not runnable here** — every 3D backend it drives needs Metal / CUDA-Linux / HIP-Linux (RDNA3),
and its TRELLIS.2/Hunyuan paths are PyTorch + CUDA-only extensions (flash-attn, nvdiffrast,
spconv). Only the *pipeline concepts* below are ported, as headless bpy steps applied to the raw
GLB our own Vulkan engines emit (`trellis-cli` = pwilkin/trellis.cpp `C:\trellis`; Pixal3D fork =
raven38/pixal3d.cpp `C:\pixal3d`, SV mode `--sv-image RGBA.png -m <sv-set-dir>`, FOV 20° gauge,
seed 42).

1. **Pixel Match (source-pixel reprojection)** — AssetFurnace paints every mesh surface visible
   from the source image with the image's *real pixels* (text/logos/faces stay sharp where the
   texture-flow repaint would blur them). Port: bake the source RGBA onto the GLB atlas from the
   front gauge camera (SV = FOV 20°, mesh_scale 1.0; bpy camera + `object.bake` diffuse), keep the
   flow-textured output as the occluded-region fallback. Highest value on heraldry/face details
   for game assets (evaluated per asset — flat 2D sprites may not benefit).
2. **Finish (retopo + texture compression)** — engines already quadric-decimate (300k @1024
   default; `--decim` legacy grid alternative). For game tiers add a Blender Decimate pass to the
   §2 budget, and drop the atlas a tier for standard/background assets (2048→1024); GLB textures
   are already WebP-compressed by trellis-cli (`--webp on` default) — keep `gltfpack` in mind for
   split props.
3. **Auto-rig + animation presets** — AssetFurnace's SkinTokens + 21 presets are model-based (not
   portable). Our chain stays MPFB/`character3d` for humanoids; for props/creatures, watch
   upstream trellis.cpp (multiview merges landed upstream 2026-11-24) before hand-rigging. GLB
   animations land as `AN_*` clips (§2).
4. **Prop sheets** — one concept image → several props with LODs: decompose on the 2D side first
   (qwen_edit_2511 object isolation, same family as the n2m sprite pipeline), then one engine run
   per prop with the §2 tier budgets.
5. **Provenance** — AssetFurnace emits a `.provenance.json` per run (hashes, settings, license
   class). Our equivalent: the workflow journal + night-run legs already record seed/res/weights;
   keep recording the engine commit (version.json discipline) next to each delivered GLB.

Status: concepts recorded 2026-11-26; none promoted to a workflow yet — each needs a validated
bpy recipe on a real asset before adoption (repo rule).

## 7. Blind visual review before the user verdict (ported from Haoming9527/realistic, MIT — 2026-12-31, /pepites)

Machine step BETWEEN "real renders exist" and "user verdict on the validation HTML page"
(repo rule 2026-12-31). Tools: `scripts/blind_review.py` (log) + `scripts/blind_ab.py`
(masked A/B). Both stdlib-only; tests `tests/test_blind_review.py` / `test_blind_ab.py`.

1. **Prepare the packet** — 1 render (`--still`), 2-3 film frames (`--frame N png`,
   same size) or 2-3 interactive views (`--view N png`, per-view size). The packet
   strips ALL metadata and pixel-hashes the images; filenames carry nothing.
   Track the scene/grade files with `--input LABEL FILE`.
2. **One fresh independent reviewer per round** — spawn a NEW sub-agent (ZCode Agent
   tool) with ONLY the printed neutral brief and the packet images (A.png/B.png…).
   No prompt history, no project paths, no prior findings.
3. **Record the JSON report** — the verdict is derived from three checks per picture
   (frame / subject / elsewhere, each [photographic|rendered, evidence]); placeholders
   and conflicts are rejected by the validator. Blind fail → repair, resubmit CHANGED
   pixels (the log refuses identical or even re-encoded images), fresh reviewer again.
4. **User verdict stays separate** — on blind pass, show the SAME pixels on the
   validation page, `ask` then `human accept`/`revise`. `status` exit 0 (approved /
   accepted) gates delivery and full-film renders.
5. **Masked A/B for model benches** — `blind_ab.py prepare source/{before,after}` gives
   an anonymous A/B packet + 6-axis ballot; `report` unmasks and lists per-axis
   regressions. Use for TTS/music/video before-after verdicts (user judges blind).

Status: TESTED 2026-12-31 (21 tests green), not yet used in a real production — first
real use with a user verdict promotes the recipe (repo rule).

## 8. Numeric review kit — checks, verify, closeups, loudness, evidence (ported 2026-12-31, /pepites x8)

Numbers instead of adjectives, attached to every produced artifact. All modules
pytest-covered (512 suite green); validated on a real turntable render the same day.

1. **Self-checks** — `core/checks.py`: each render job appends `{check, pass, detail,
   values}` rows and writes a sibling `report.json`. `assert_all()` is the gate
   (ValueError naming failures); "numbers, not adjectives". The blind-review brief
   consumes "every check in report.json passes" as ground truth (from
   github.com/dannystuart/sketch-to-3d).
2. **Frame-sequence verify** — `core/video_verify.py` / `scripts/video_verify.py verify`:
   motion INSIDE the object mask with an ABSOLUTE floor (mean_step >= 1.0 on top of
   >=40% moving frames — a dead render passes any purely relative threshold), loop
   seam <= 1.5x mean step, soft alpha required (>200 partial-alpha px), dual
   light/dark contact sheet (from github.com/samyost1/3dicon). Exit 1 on any fail.
3. **Close-up discipline** — `core/closeups.py` / `scripts/closeups.py`: fixed grid of
   4x zoomed region crops (every junction gets looked at) + labeled moments strip;
   `closeup_report` flags blank regions (from github.com/wheresryan22/anatomy).
4. **Loudness + mastering** — `core/loudness.py` / `scripts/loudness.py`: BS.1770-4
   integrated LUFS + interpolated true peak, ZERO deps (pytest-able without ffmpeg),
   plus the tanh drive ladder (1.2..4.0): drive rises only when the TP ceiling would
   be crossed; a sparse mix ships quieter rather than crushed with `sparse=True`
   naming the cure. Calibration: full-scale 1 kHz stereo sine reads 0.0 LUFS (verified
   against ffmpeg ebur128 2026-12-31) (from github.com/Nyxera0x/cutaway).
5. **Provenance** — `core/evidence.py`: tag every parameter measured / estimated /
   guessed + basis + error; the markdown table lists UNTAGGED records too — "nothing
   invented hides". Hand it to the blind reviewer with the renders (from
   github.com/TiElixir/blender-anything).
6. **Turntable renderer** — `scripts/render_turntable.py`: exact 360 deg orbit of a GLB
   through headless EEVEE (film transparent, RGBA PNGs), the input contract of the
   verify/closeups kit. Blender 5.3 gotchas: engine enum `BLENDER_EEVEE` (no _NEXT),
   `scene.camera` must be assigned, and `blender -b --python` exits 0 EVEN on script
   tracebacks — the produced-frame count is the real gate.

Status: TESTED 2026-12-31 on a real casque_3d_prop.glb turntable (10/10 checks) and a
real WAV mastering (−16.0 LUFS on target); user verdict pending on the validation page.

## 8. Numeric mesh gate + interactive 3D validation page (ported from toyxyz/Anime-Character-AI-Guide, MIT — 2027-01-01, /pepites)

The source repo couples an agent modelling guide with a Node "Face Lab" engine whose
check_*.cjs scripts grade mesh invariants numerically ("fold is 1 if any face's area <= 0
in the front-projected triangles", winding/normals invariants, staged --full matrices) and
its QA-6 checklist demands multi-angle inspection before any verdict. What was ported:

1. **Numeric mesh gate** — `core/mesh_report.py` / `scripts/mesh_report.py`: stdlib-only GLB
   parser (magic + chunks + accessors, no node transforms — topology-only metrics) grading
   checks.py rows: degenerate triangles (repeated index or zero area), **flipped winding**
   (edge traversed twice the same direction = the numeric cousin of the source "fold"
   metric), non-manifold edges, duplicated positions (UV splits are legitimate — evidence
   only by default), islands (vertex-connected components in index space: UV seams split),
   bbox. Sibling `<glb>.mesh_report.json`, exit 1 on any gate fail. Proven 2027-01-01: a
   synthetic 2-triangle GLB flips from exit 0 to exit 1 (flipped_edges 1) after reversing
   ONE triangle; real assets: casque green, marc_novice/pilier fail the strict default
   islands gate (272/34 — MPFB UV shells + flat-shaded facets; raise `--islands-gate`, the
   evidence rows stay meaningful). Run it next to `render_turntable.py` before putting an
   asset on a validation page: turntable = looks right, mesh_report = geometry sane.
2. **Interactive 3D validation page** — `docs/templates/page_validation_3d.html`: the
   classic validation-page machinery (localStorage verdicts, note inputs, recap copy with
   the DOUBLE clipboard fallback) plus an OFFLINE GLB inspector: drag-drop / file picker,
   local parse (no upload), canvas 2D painter's-algorithm renderer, double-sided by design
   (openings must be visible from inside), auto-rotate + drag orbit + wheel zoom + wireframe
   toggle. The user turns the REAL produced GLB under every angle (QA-6 "check from
   multiple angles") before voting — a complement to the fixed renders of
   page_validation.html, never a replacement (a still does not verify motion; an
   interactive viewer does not verify lighting either). Verified 2027-01-01 with real
   browser clicks: parse identical to the Python gate (10000 verts / 19602 tris), orbit +
   zoom + wireframe + verdicts + note persistence across reload + recap copy all green.
   Improvement over the proven template: `saveNote()` now calls `render()` so the note
   lands in the recap immediately (backportable to page_validation.html on request).
3. **QA-6 delivery checklist (distilled, ideas not text — source CC BY 4.0, credit toyxyz)**:
   count geometry at the agreed stage (label base faces vs exported triangles); compare
   registered silhouette/landmarks through intermediate angles; fix at the FIRST failing
   stage of a revision and re-run the failing view + the closest previously-passing view;
   distinguish passed / failed / untested / inapplicable — "a native preview does not verify
   an exported file" (reopen the export); vertex travel ≠ shape drift (sample both surfaces
   against each other); a good whole-body average hides one failing quad — keep the worst
   location visible; shape questions first, materials last ("a wireframe, a mesh count or a
   list of shader names alone cannot establish final appearance").

Status: TESTED 2027-01-01 — mesh_report on 3 real GLBs + synthetic flip proof (exit codes
verified), page verified by real browser clicks (parse/render/orbit/wireframe/verdicts/
note/copy). USER VALIDATED 2027-01-01 ("c validé", chat verdict on the port).

## 9. Bounded doc reader (Sections.json pattern — same source, 2027-01-01)

`scripts/doc_sections.py`: `list <doc>` / `show <doc> "<title prefix>"` / `index <doc>
--out <file.json>` over any big markdown (MEMORY_BANK...). The source repo hand-maintains
Sections.json (topic → 1-based inclusive line ranges of Guide.md) so an agent reads only
"the common sections, the requested topic and the final review" of a 129 KB guide; the
port GENERATES the index from the headings at each call (can never go stale) and adds the
reader command. Sections span to the next heading of same-or-higher level (a `##` includes
its `###`). Use it instead of re-grepping MEMORY_BANK whole when hunting one § entry.
TESTED 2027-01-01: list/show/index on docs/MEMORY_BANK.md (104 sections), head-pipe safe.
