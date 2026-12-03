#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests for the image_vers_svg workflow and its core.usvg bridge.

Per repo test policy, every external boundary is mocked: the llama-server
HTTP layer (fake urlopen responses), the server lifecycle (stubs), resvg
(fake binary writing a stub PNG) and the system load gate (fake run_engine).
"""

import json
from pathlib import Path

import pytest
from PIL import Image

from core.usvg import extract_svg, request_svg, vectorize_images
from workflows.image_vers_svg import ImageVersSvgWorkflow, _normalize_side

VALID_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><path fill="#fff" d="M0 0H10V10H0Z"/></svg>'


class _FakeResponse:
    """Minimal urllib response: context manager returning JSON bytes."""

    def __init__(self, payload: dict):
        self._payload = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _completion(content: str, finish_reason: str = "stop", tokens: int = 10) -> dict:
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
        "usage": {"completion_tokens": tokens},
        "timings": {"prompt_ms": 100.0, "predicted_ms": 50.0},
    }


# ---------------------------------------------------------------- extract_svg


def test_extract_svg_valid():
    text = f"Here is your drawing:\n{VALID_SVG}\nDone."
    assert extract_svg(text) == VALID_SVG


def test_extract_svg_missing_block():
    with pytest.raises(RuntimeError, match="No <svg>"):
        extract_svg("The model rambled but produced no SVG.")


def test_extract_svg_broken_xml():
    truncated = VALID_SVG[:-10]  # cut before the closing tag
    with pytest.raises(RuntimeError, match="max-tokens"):
        extract_svg(truncated)


# ---------------------------------------------------------------- request_svg


def test_request_svg_ok(tmp_path, monkeypatch):
    image = tmp_path / "in.png"
    Image.new("RGB", (8, 8), "#101010").save(image)
    captured = {}

    def fake_urlopen(call, timeout=None):
        captured["body"] = json.loads(call.data.decode("utf-8"))
        captured["url"] = call.full_url
        return _FakeResponse(_completion(VALID_SVG))

    monkeypatch.setattr("core.usvg.urllib.request.urlopen", fake_urlopen)
    result = request_svg(str(image), port=1234, temperature=0.1, seed=42)

    assert result["svg"] == VALID_SVG
    assert result["truncated"] is False
    assert result["tokens"] == 10
    assert result["encode_s"] == pytest.approx(0.1)
    assert captured["url"].endswith(":1234/v1/chat/completions")
    content = captured["body"]["messages"][0]["content"]
    assert content[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert content[1]["text"] == "SVG:"
    assert captured["body"]["temperature"] == 0.1
    assert captured["body"]["seed"] == 42


def test_request_svg_truncated_but_valid(tmp_path, monkeypatch):
    image = tmp_path / "in.png"
    Image.new("RGB", (8, 8), "#101010").save(image)
    monkeypatch.setattr(
        "core.usvg.urllib.request.urlopen",
        lambda call, timeout=None: _FakeResponse(
            _completion(VALID_SVG, finish_reason="length", tokens=16000)
        ),
    )
    result = request_svg(str(image), port=1)
    assert result["truncated"] is True
    assert result["svg"] == VALID_SVG


# ----------------------------------------------------------- vectorize_images


class _FakeProcess:
    def __init__(self):
        self.stopped = False

    def poll(self):
        return 0

    def terminate(self):
        self.stopped = True


def test_vectorize_images_batch_and_teardown(monkeypatch):
    process = _FakeProcess()
    monkeypatch.setattr("core.usvg.start_server", lambda *a, **k: (process, 4321, "log"))
    monkeypatch.setattr("core.usvg.stop_server", lambda proc: setattr(proc, "stopped", True))
    seen = []
    monkeypatch.setattr(
        "core.usvg.request_svg",
        lambda image, port, **k: seen.append(image) or {"image": image, "svg": VALID_SVG,
                                                        "tokens": 1, "truncated": False,
                                                        "encode_s": 0.0, "generation_s": 0.0},
    )
    result = vectorize_images(["a.png", "b.png"])
    assert [item["image"] for item in result["items"]] == ["a.png", "b.png"]
    assert seen == ["a.png", "b.png"]
    assert process.stopped is True
    assert result["server_log"] == "log"


def test_vectorize_images_stops_server_on_error(monkeypatch):
    process = _FakeProcess()
    monkeypatch.setattr("core.usvg.start_server", lambda *a, **k: (process, 1, "log"))
    monkeypatch.setattr("core.usvg.stop_server", lambda proc: setattr(proc, "stopped", True))

    def boom(*a, **k):
        raise RuntimeError("server died mid-batch")

    monkeypatch.setattr("core.usvg.request_svg", boom)
    with pytest.raises(RuntimeError, match="server died"):
        vectorize_images(["a.png"])
    assert process.stopped is True  # VRAM released even on error


def test_vectorize_images_empty_list():
    with pytest.raises(ValueError, match="No image"):
        vectorize_images([])


# ------------------------------------------------------------- workflow layer


@pytest.fixture
def workflow():
    return ImageVersSvgWorkflow(config={})


def _patch_workflow(monkeypatch, items, gate_returncode=0):
    """Stubs the gate, the bridge and resvg for workflow-level tests."""
    monkeypatch.setattr(
        "workflows.image_vers_svg.run_engine",
        lambda cmd, **k: type("R", (), {"returncode": gate_returncode})(),
    )
    monkeypatch.setattr(
        "workflows.image_vers_svg.vectorize_images",
        lambda images, **k: {"items": [
            dict(item, image=image) for item, image in zip(items, images)
        ], "server_log": "server.log"},
    )
    monkeypatch.setattr(
        "workflows.image_vers_svg.render_preview",
        lambda svg, png, width=512: Path(png).write_bytes(b"png") or str(png),
    )


def test_workflow_run_single(workflow, tmp_path, monkeypatch):
    source = tmp_path / "asset.png"
    Image.new("RGB", (64, 64), "#333").save(source)
    out = tmp_path / "out"
    items = [{"svg": VALID_SVG, "tokens": 5, "truncated": False,
              "encode_s": 0.1, "generation_s": 0.2}]
    _patch_workflow(monkeypatch, items)

    result = workflow.run({"input": str(source), "output_dir": str(out),
                           "render_width": 256, "seed": 42})

    svg_file = out / "asset.svg"
    preview = out / "asset_svg_preview.png"
    assert Path(result["output_file"]) == svg_file
    assert svg_file.read_text(encoding="utf-8").startswith("<svg")
    assert preview.exists()
    assert str(preview) in result["files"]


def test_workflow_run_directory(workflow, tmp_path, monkeypatch):
    for name in ("b.png", "a.png"):
        Image.new("RGB", (32, 32), "#111").save(tmp_path / name)
    out = tmp_path / "out"
    items = [{"svg": VALID_SVG, "tokens": 1, "truncated": False,
              "encode_s": 0.0, "generation_s": 0.0}] * 2
    _patch_workflow(monkeypatch, items)

    result = workflow.run({"input": str(tmp_path), "output_dir": str(out),
                           "render_width": 0})
    assert len(result["files"]) == 2
    assert (out / "a.svg").exists() and (out / "b.svg").exists()


def test_workflow_gate_aborts_on_busy_machine(workflow, tmp_path, monkeypatch):
    source = tmp_path / "asset.png"
    Image.new("RGB", (8, 8), "#000").save(source)
    _patch_workflow(monkeypatch, [], gate_returncode=1)
    with pytest.raises(RuntimeError, match="Busy machine"):
        workflow.run({"input": str(source), "output_dir": str(tmp_path / "out")})


def test_workflow_requires_input(workflow):
    with pytest.raises(ValueError, match="requires an input"):
        workflow.run({})


def test_normalize_side_upscales_small_images(tmp_path):
    source = tmp_path / "small.png"
    Image.new("RGB", (256, 128), "#222").save(source)
    dest = _normalize_side(source, side_min=1024, work_dir=tmp_path)
    assert dest.name == "small_upscaled.png"
    assert max(Image.open(dest).size) == 1024


def test_normalize_side_keeps_large_images(tmp_path):
    source = tmp_path / "big.png"
    Image.new("RGB", (2048, 1024), "#222").save(source)
    assert _normalize_side(source, side_min=1024, work_dir=tmp_path) == source


# ------------------------------------------------------------ input helpers


def test_collect_images_missing_path(tmp_path):
    with pytest.raises(ValueError, match="Input not found"):
        from workflows.image_vers_svg import _collect_images

        _collect_images(str(tmp_path / "ghost.png"))


def test_collect_images_empty_directory(tmp_path):
    from workflows.image_vers_svg import _collect_images

    (tmp_path / "notes.txt").write_text("not an image")
    with pytest.raises(ValueError, match="No image found"):
        _collect_images(str(tmp_path))


def test_collect_images_rejects_duplicate_stems(tmp_path):
    from workflows.image_vers_svg import _collect_images

    Image.new("RGB", (8, 8), "#111").save(tmp_path / "a.png")
    Image.new("RGB", (8, 8), "#111").save(tmp_path / "a.jpg")
    with pytest.raises(ValueError, match="Duplicate stem 'a'"):
        _collect_images(str(tmp_path))
