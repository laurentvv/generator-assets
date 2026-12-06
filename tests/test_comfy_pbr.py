#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for the image_vers_pbr pipeline (core/comfy_pbr graph builder)."""

from __future__ import annotations

import pytest

from core.comfy_pbr import (
    DEFAULT_NODE_PARAMS,
    PBR_MAPS,
    PBR_NODE_NAME,
    build_pbr_graph,
)


def test_build_pbr_graph_pins_all_node_params():
    graph = build_pbr_graph("in.png", "pbr_workflow", "pbr_cat", {})
    pbr_inputs = graph["2"]["inputs"]
    # The graph always pins every knob explicitly: upstream default drift must
    # not silently change our output (repo contract: reproducible routes).
    assert set(pbr_inputs) == {"image", *DEFAULT_NODE_PARAMS}
    assert pbr_inputs["image"] == ["1", 0]
    assert graph["1"]["inputs"]["image"] == "pbr_workflow/in.png"
    assert graph["2"]["class_type"] == PBR_NODE_NAME


def test_build_pbr_graph_root_image_has_no_subfolder_slash():
    graph = build_pbr_graph("in.png", "", "pbr_cat", {})
    assert graph["1"]["inputs"]["image"] == "in.png"


def test_build_pbr_graph_one_saveimage_per_map_in_return_order():
    graph = build_pbr_graph("in.png", "", "pbr_cat", {})
    save_nodes = [graph[str(3 + i)] for i in range(len(PBR_MAPS))]
    prefixes = [n["inputs"]["filename_prefix"] for n in save_nodes]
    assert prefixes == [f"pbr_cat_{m}" for m in PBR_MAPS]
    for index, node in enumerate(save_nodes):
        assert node["inputs"]["images"] == ["2", index]
        assert node["class_type"] == "SaveImage"


def test_build_pbr_graph_overrides_and_rejects_unknown_params():
    graph = build_pbr_graph("in.png", "", "pbr_cat", {"normal_strength": 5.0})
    assert graph["2"]["inputs"]["normal_strength"] == 5.0
    assert graph["2"]["inputs"]["metalness_strength"] == DEFAULT_NODE_PARAMS["metalness_strength"]
    with pytest.raises(ValueError, match="Unknown PBR node parameter"):
        build_pbr_graph("in.png", "", "pbr_cat", {"normal_strngth": 5.0})
