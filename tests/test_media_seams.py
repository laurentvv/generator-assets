#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seam, compositing and robustness invariants of the core media helpers.

Every test here reproduces a defect found during the 2026-12-22 review. Loop
tests measure the largest sample-to-sample step over the REPEATED loop: a
seamless loop never steps further than its source material does.
"""

import sqlite3
import subprocess
import sys
import threading
import time

import numpy as np
import pytest
from PIL import Image

from core import audio_ops, cinema, config, diffusion, image_ops, interpolation, loop_ops
from core import music_ai, pbr_deep, process, segmentation, shader_maps, sprite_postprocess, voix_off
from core import upscaler, web_assets
from core.job_runner import JobError, run_job

SR = 48000


def _largest_step(audio: np.ndarray) -> float:
    """Largest step between consecutive samples, loop wrap included."""
    repeated = np.concatenate([audio, audio[:1]])
    return float(np.abs(np.diff(repeated, axis=0)).max())


def _tones(duration: float, sr: int = SR) -> np.ndarray:
    """Stereo tones whose periods never line up with a bar or a second."""
    t = np.arange(int(duration * sr)) / sr
    left = 0.4 * np.sin(2 * np.pi * 110.37 * t) + 0.2 * np.sin(2 * np.pi * 273.91 * t)
    right = 0.4 * np.cos(2 * np.pi * 97.13 * t) + 0.2 * np.sin(2 * np.pi * 311.7 * t)
    return np.column_stack([left, right])


# ---------------------------------------------------------------- audio loops

def test_ambient_loop_has_no_step_at_the_wrap_nor_after_the_crossfade():
    audio = _tones(10.3)
    loop, _ = music_ai.fabriquer_boucle_ambiante(audio, SR, crossfade_s=1.0)
    assert _largest_step(loop) < 2.0 * np.abs(np.diff(audio, axis=0)).max()


@pytest.mark.parametrize("duration", [20.0, 12.0])
def test_percussive_loop_has_no_step_and_keeps_its_bar_length(duration):
    """12.0 s = the loop spans the whole take: no spare audio on either side."""
    audio = _tones(duration)
    loop, _ = music_ai.fabriquer_boucle_percussive(audio, SR, bpm=120.0, duree_cible=12.0)
    assert _largest_step(loop) < 2.0 * np.abs(np.diff(audio, axis=0)).max()
    assert abs(len(loop) / SR / 2.0 - round(len(loop) / SR / 2.0)) < 0.02


def test_estimer_bpm_returns_none_on_a_clip_shorter_than_one_window():
    assert music_ai.estimer_bpm(np.zeros((500, 2)), SR) is None


@pytest.mark.parametrize("kind", ["space", "dungeon", "forest", "storm", "campfire"])
def test_ambience_wraps_without_a_click(kind):
    np.random.seed(3)
    audio = audio_ops.synthetiser_ambiance(kind, duree=3.0, sr=22050)
    assert audio.shape == (66150, 2)
    steps = np.abs(np.diff(audio, axis=0)).max(axis=1)
    wrap = np.abs(audio[0] - audio[-1]).max()
    assert wrap <= steps.max()
    # The junction of the crossfaded head with the body must not step either.
    elsewhere = np.delete(steps, np.s_[11000:11050]).max()
    assert steps[11000:11050].max() <= 1.2 * elsewhere


def test_ambience_shorter_than_its_crossfade_does_not_crash():
    assert audio_ops.synthetiser_ambiance("space", duree=0.4, sr=22050).shape == (8820, 2)


# --------------------------------------------------------------- frame loops

def test_temporal_loop_hides_the_cut_of_a_non_periodic_sequence():
    """A linear ramp jumps by its full range when repeated: the loop must not."""
    frames = [Image.new("RGBA", (4, 4), (i * 16, 0, 0, 255)) for i in range(16)]
    looped = [t.getpixel((0, 0))[0] for t in loop_ops.creer_boucle_temporelle_circulaire(frames)]
    steps = [abs(looped[i] - looped[(i + 1) % 16]) for i in range(16)]
    assert max(steps) <= 48


def test_loop_shader_hides_each_sample_while_it_resets(tmp_path):
    """At t1 = 0 the first sample jumps, weight = 1: only the second may show."""
    shader, _ = loop_ops.exporter_shader_loop_godot("fx", str(tmp_path))
    code = open(shader, encoding="utf-8").read()
    assert "mix(tex1, tex2, weight)" in code


# --------------------------------------------------------- alpha compositing

def _half_transparent(size: int = 32) -> Image.Image:
    return Image.new("RGBA", (size, size), (200, 100, 50, 128))


def test_centering_keeps_soft_alpha_untouched():
    out = image_ops.centrer_et_recadrer(_half_transparent(), redimensionner=0)
    assert out.getpixel((out.width // 2, out.height // 2)) == (200, 100, 50, 128)


def test_spritesheet_keeps_soft_alpha_and_accepts_rgb_frames():
    frames = [_half_transparent(), Image.new("RGB", (32, 32), (1, 2, 3))]
    sheet, _ = image_ops.assembler_spritesheet(frames, ["a", "b"], colonnes=2)
    assert sheet.getpixel((16, 16)) == (200, 100, 50, 128)
    assert sheet.getpixel((48, 16)) == (1, 2, 3, 255)


def test_frame_registration_keeps_soft_alpha():
    out = sprite_postprocess.register_frames_constant_scale([_half_transparent()], cell_size=64)[0]
    assert np.allclose(out.getpixel((32, 32)), (200, 100, 50, 128), atol=2)  # resize rounding


def test_cutout_falls_back_to_floodfill_when_the_model_fails(monkeypatch):
    """Without the ONNX model the white background must still disappear."""
    monkeypatch.setattr(segmentation, "resoudre_modele_onnx", lambda *a, **k: None)
    image = Image.new("RGB", (64, 64), (255, 255, 255))
    image.paste((200, 30, 30), (20, 20, 44, 44))
    out = image_ops.post_process_asset(image, redimensionner=0)
    assert out.width < 40  # cropped to the 24 px square, not to the full frame


# --------------------------------------------------------------- normal maps

class _FakeDeepBump:
    """Constant tilted normal; records whether a patch contains any contrast."""

    def __init__(self):
        self.contrasts = []

    def get_inputs(self):
        return [type("Input", (), {"name": "x"})]

    def run(self, _outputs, feeds):
        patch = feeds["x"]
        self.contrasts.append(float(np.ptp(patch)))
        out = np.empty((1, 3, 256, 256), dtype=np.float32)
        out[0, 0], out[0, 1], out[0, 2] = 0.6, 0.5, 0.95
        return [out]


@pytest.fixture
def deepbump(tmp_path, monkeypatch):
    session = _FakeDeepBump()
    model = tmp_path / "deepbump.onnx"
    model.write_bytes(b"m")
    monkeypatch.setattr(pbr_deep, "resoudre_modele_onnx", lambda *a: str(model))
    monkeypatch.setattr(pbr_deep, "get_onnx_session", lambda path: session)
    return session


@pytest.mark.parametrize("size", [128, 400])
def test_normal_strength_applies_to_every_size(deepbump, size):
    image = Image.new("L", (size, size), 200)
    soft = pbr_deep.estimer_normal_deepbump(image, strength=1.0).getpixel((9, 9))[0]
    strong = pbr_deep.estimer_normal_deepbump(image, strength=3.0).getpixel((9, 9))[0]
    assert strong > soft + 10


def test_normal_padding_invents_no_edge(deepbump):
    """A flat image has no relief, its padded border must not create one."""
    pbr_deep.estimer_normal_deepbump(Image.new("L", (400, 300), 200))
    assert max(deepbump.contrasts) == 0.0


# --------------------------------------------------------------- 16:9 opener

@pytest.mark.parametrize("size", [(600, 600), (400, 900), (1600, 600)])
def test_16_9_opener_never_adds_black_bands(tmp_path, size):
    source, target = tmp_path / "in.png", tmp_path / "out.png"
    Image.new("RGB", size, (220, 180, 140)).save(source)
    cinema.conformer_amorce_16_9(str(source), str(target))
    with Image.open(target) as out:
        assert out.size == (832, 480)
        assert min(low for low, _ in out.getextrema()) > 100


# ---------------------------------------------------------- missing inputs

def test_missing_init_image_stops_before_a_long_render(tmp_path, monkeypatch):
    monkeypatch.setattr(process.subprocess, "run", lambda *a, **k: pytest.fail("engine started"))
    with pytest.raises(FileNotFoundError, match="nope.png"):
        diffusion.generer_image_vulkan("x", sd_cli="sd", init_img=str(tmp_path / "nope.png"))


@pytest.mark.parametrize("argument", ["init_img", "end_img", "control_video_dir"])
def test_missing_video_guide_stops_before_a_long_render(tmp_path, monkeypatch, argument):
    model = tmp_path / "wan.gguf"
    model.write_bytes(b"m")
    monkeypatch.setattr(process.subprocess, "run", lambda *a, **k: pytest.fail("engine started"))
    with pytest.raises(FileNotFoundError, match="nope"):
        diffusion.generer_video_vulkan(
            "x", sd_cli="sd", model_path=str(model),
            output_path=str(tmp_path / "o.webm"), **{argument: str(tmp_path / "nope")},
        )


# ------------------------------------------------------------ smaller fixes

def test_interpolation_factor_is_honoured(monkeypatch):
    monkeypatch.setattr(interpolation, "interpoler_paire_rife", lambda a, b, **k: a)
    frames = [Image.new("RGBA", (2, 2))] * 4
    assert len(interpolation.interpoler_sequence(frames, facteur=4)) == 16
    assert len(interpolation.interpoler_sequence(frames, facteur=8)) == 32
    with pytest.raises(ValueError, match="power of two"):
        interpolation.interpoler_sequence(frames, facteur=3)


def test_shader_noise_does_not_reseed_the_global_generator():
    np.random.seed(1)
    expected = np.random.rand()
    np.random.seed(1)
    shader_maps.generer_flowmap(type_flux="river", resolution=16)
    assert np.random.rand() == expected


def test_web_assets_connection_is_closed(tmp_path):
    db_path = tmp_path / "assets.db"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE assets (id INTEGER)")
    con.commit()
    con.close()
    with web_assets._connecter_ro(str(db_path)) as con:
        con.execute("SELECT 1 FROM assets").fetchone()
    with pytest.raises(sqlite3.ProgrammingError):
        con.execute("SELECT 1")


def test_engine_timeout_still_writes_the_log(tmp_path):
    log = tmp_path / "engine.log"
    code = "import sys,time; print('loaded', flush=True); time.sleep(30)"
    with pytest.raises(process.EngineError, match="timeout"):
        process.run_engine([sys.executable, "-c", code], timeout=1.5, log_path=str(log))
    assert "loaded" in log.read_text(encoding="utf-8")


def test_job_runner_kills_the_worker_when_a_callback_raises(monkeypatch):
    started = []
    real_popen = subprocess.Popen

    def spy(*args, **kwargs):
        started.append(real_popen(*args, **kwargs))
        return started[-1]

    monkeypatch.setattr("core.job_runner.subprocess.Popen", spy)
    code = "import sys,time; sys.stdin.read(); print('{\"progress\": \"a\"}', flush=True); time.sleep(30)"

    def boom(_label):
        raise RuntimeError("callback failed")

    with pytest.raises(RuntimeError, match="callback failed"):
        run_job([sys.executable, "-u", "-c", code], on_progress=boom)
    assert started[0].wait(timeout=5) is not None


def test_job_runner_survives_a_worker_that_talks_before_reading():
    """Both pipes larger than the OS buffer: writing first would deadlock."""
    code = ("import sys,json\n"
            "for i in range(4000): print(json.dumps({'progress': 'x' * 100}), flush=True)\n"
            "n = len(sys.stdin.read())\n"
            "print(json.dumps({'result': n}), flush=True)\n")
    outcome = {}

    def call():
        try:
            outcome["result"] = run_job([sys.executable, "-u", "-c", code], payload="y" * 400_000, total_timeout=15)
        except JobError as exc:
            outcome["error"] = exc

    thread = threading.Thread(target=call, daemon=True)
    thread.start()
    thread.join(timeout=20)
    assert outcome.get("result") == 400_002


def test_voice_reference_is_converted_again_when_the_source_changes(tmp_path, monkeypatch):
    source, work = tmp_path / "voice.mp3", tmp_path / "work"
    source.write_bytes(b"first")

    def fake_engine(cmd, **kwargs):
        with open(cmd[-1], "wb") as out:
            out.write(open(cmd[cmd.index("-i") + 1], "rb").read())

    monkeypatch.setattr(voix_off, "run_engine", fake_engine)
    monkeypatch.setattr(voix_off, "resoudre_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(voix_off, "mesurer_niveau_db", lambda p: {"mean": -18.0, "max": -1.0})
    converted = voix_off.preparer_reference(str(source), str(work))
    transcript = tmp_path / "work" / "ref_voice_transcript.txt"
    transcript.write_text("first words", encoding="utf-8")
    time.sleep(0.05)
    source.write_bytes(b"second")
    assert voix_off.preparer_reference(str(source), str(work)) == converted
    assert open(converted, "rb").read() == b"second"
    monkeypatch.setattr(voix_off, "MODELE_QWEN3_ASR", str(tmp_path / "absent.gguf"))
    with pytest.raises(FileNotFoundError):  # the old transcript no longer matches
        voix_off.transcrire_reference(converted, str(work))


def _ffmpeg_or_skip() -> str:
    try:
        subprocess.run([config.DEFAULT_FFMPEG, "-version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("ffmpeg not available")
    return config.DEFAULT_FFMPEG


def test_lanczos_video_upscale_keeps_the_sound(tmp_path):
    ffmpeg = _ffmpeg_or_skip()
    clip = tmp_path / "clip.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x48:r=8:d=1",
                    "-f", "lavfi", "-i", "sine=d=1", "-shortest", str(clip)], check=True)
    out = upscaler.upscale_video(str(clip), str(tmp_path / "up.mp4"), mode="lanczos", log_fn=lambda m: None)
    assert upscaler._video_possede_audio(ffmpeg, out)


# ---------------------------------------------------------------- workflows

def test_variations_honours_the_seed(tmp_path, monkeypatch):
    from workflows import variations

    seen = []
    monkeypatch.setattr(variations, "generer_image_vulkan",
                        lambda **kw: seen.append(kw.get("seed")) or Image.new("RGB", (8, 8)))
    monkeypatch.setattr(variations, "post_process_asset", lambda image, **kw: image)
    variations.VariationsWorkflow({}).run(
        {"prompt": "sword", "themes": "fire,ice", "seed": 7, "output_dir": str(tmp_path)})
    assert seen == [7, 7]


def test_batch_continues_after_an_unknown_workflow(tmp_path, monkeypatch):
    from workflows import batch

    class Fake:
        def __init__(self, config):
            pass

        def run(self, params):
            return {"ok": params["prompt"]}

    def get(name):
        if name != "generate":
            raise ValueError(f"unknown workflow {name}")
        return Fake

    monkeypatch.setattr(batch.WorkflowRegistry, "get", staticmethod(get))
    recipe = tmp_path / "r.json"
    recipe.write_text('[{"prompt": "a", "workflow": "typo"}, {"prompt": "b"}]', encoding="utf-8")
    out = batch.BatchWorkflow({}).run(
        {"file": str(recipe), "continue_on_error": True, "output_dir": str(tmp_path)})
    assert out["completed"] == 1 and len(out["echecs"]) == 1


def test_explicit_short_and_abbreviated_flags_beat_presets():
    from cli.parser import construire_parseur, dests_explicites

    parser = construire_parseur()
    assert "size" in dests_explicites(parser, ["-w", "generate", "x", "-s1024"])
    assert "guidance" in dests_explicites(parser, ["-w", "generate", "x", "--guid", "4"])
    assert "size" not in dests_explicites(parser, ["-w", "generate", "x", "--guidance", "4"])


