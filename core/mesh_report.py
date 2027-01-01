#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Numeric health gate for a GLB: parse it and grade mesh invariants.

The numeric twin of scripts/render_turntable.py: the turntable answers "does
it LOOK right from every angle" (user verdict on the validation page), this
answers "is the GEOMETRY sane" with numbers, not adjectives. Every metric is
emitted through core.checks.Checks as named rows and saved as a sibling
report.json, so the blind-review brief and the validation page can quote them.

Ported pattern from github.com/toyxyz/Anime-Character-AI-Guide (MIT), adapted
2027-01-01 (/pepites): the Face Lab check_*.cjs gates (numeric thresholds,
"fold is 1 if any face's area <= 0 in the front-projected triangles",
winding/normals invariants, staged --full matrices) inspire the metric set;
the port keeps the stdlib-only GLB parser and the checks.py report contract
of this repo. No node transforms applied: all metrics are topology
invariants, the bbox uses raw accessor min/max — units stay whatever the
export wrote (compare against the same asset family, not against metres).

CLI: scripts/mesh_report.py. Exit 0 = every gate passes, 1 = at least one
failing check (a gate, like the source repo's check scripts).
"""

import json
import math
import os
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.checks import Checks, format_rows

# glTF spec constants (binary chunk types, component types, accessor types)
_MAGIC_GLB = 0x46546C67
_MAGIC_JSON = 0x4E4F534A
_MAGIC_BIN = 0x004E4942
_COMP = {
    5120: ("b", 1),   # BYTE
    5121: ("B", 1),   # UBYTE
    5122: ("h", 2),   # SHORT
    5123: ("H", 2),   # USHORT
    5125: ("I", 4),   # UINT
    5126: ("f", 4),   # FLOAT
}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class GlbError(ValueError):
    """Raised for a GLB this parser cannot read (never silently skipped)."""


def _read_accessor(gltf: Dict[str, Any], blob: bytes, index: int, fmt: str, size: int) -> List[Any]:
    """One accessor as a flat python list (tightly packed or strided view)."""
    acc = gltf["accessors"][index]
    view = gltf["bufferViews"][acc["bufferView"]]
    base = (view.get("byteOffset") or 0) + (acc.get("byteOffset") or 0)
    ncomp = _NCOMP[acc["type"]]
    stride = view.get("byteStride") or ncomp * size
    count = acc["count"]
    out: List[Any] = []
    for i in range(count):
        off = base + i * stride
        out.append(tuple(struct.unpack_from(fmt, blob, off + c * size)[0] for c in range(ncomp)))
    return out


def parse_glb(path: str) -> Dict[str, Any]:
    """Parse a binary glTF: return primitives with world-free geometry.

    Returns ``{"name", "bytes", "primitives": [{"vertices", "indices", "min",
    "max"}], "nodes", "meshes", "mode_skipped"}`` where ``vertices`` is a list
    of (x, y, z) floats and ``indices`` a list of vertex offsets. Non-triangle
    primitives (points/lines/strips) are counted in ``mode_skipped`` and
    dropped — the gates below only make sense on triangles.
    """
    data = Path(path).read_bytes()
    if len(data) < 12 or struct.unpack_from("<I", data, 0)[0] != _MAGIC_GLB:
        raise GlbError(f"{path}: not a GLB (missing glTF magic)")
    version = struct.unpack_from("<I", data, 4)[0]
    if version != 2:
        raise GlbError(f"{path}: glTF version {version} unsupported (need 2)")
    gltf: Optional[Dict[str, Any]] = None
    blob = b""
    off = 12
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        body = data[off + 8: off + 8 + clen]
        if ctype == _MAGIC_JSON:
            gltf = json.loads(body.decode("utf-8"))
        elif ctype == _MAGIC_BIN:
            blob = body
        off += 8 + clen
    if gltf is None:
        raise GlbError(f"{path}: JSON chunk missing")
    if "accessors" not in gltf:
        raise GlbError(f"{path}: no accessors (geometry-less GLB?)")

    primitives: List[Dict[str, Any]] = []
    skipped = 0
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4 or prim.get("attributes", {}).get("POSITION") is None:
                skipped += 1
                continue
            verts = _read_accessor(gltf, blob, prim["attributes"]["POSITION"], "<" + _COMP[5126][0], _COMP[5126][1])
            if prim.get("indices") is not None:
                ctype = gltf["accessors"][prim["indices"]]["componentType"]
                fmt, size = _COMP[ctype]
                idx = [i[0] for i in _read_accessor(gltf, blob, prim["indices"], "<" + fmt, size)]
            else:
                idx = list(range(len(verts)))
            lo, hi = gltf["accessors"][prim["attributes"]["POSITION"]].get("min"), \
                gltf["accessors"][prim["attributes"]["POSITION"]].get("max")
            primitives.append({"vertices": verts, "indices": idx, "min": lo, "max": hi})
    if not primitives:
        raise GlbError(f"{path}: no triangle primitive found")
    return {
        "name": os.path.basename(path),
        "bytes": len(data),
        "primitives": primitives,
        "nodes": len(gltf.get("nodes", [])),
        "meshes": len(gltf.get("meshes", [])),
        "mode_skipped": skipped,
    }


def _bbox(primitives: Sequence[Dict[str, Any]]) -> Tuple[Optional[List[float]], Optional[List[float]]]:
    """Union of the raw accessor min/max across primitives (transform-free)."""
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    seen = False
    for prim in primitives:
        if prim["min"] and prim["max"]:
            seen = True
            for a in range(3):
                lo[a] = min(lo[a], prim["min"][a])
                hi[a] = max(hi[a], prim["max"][a])
    return ([round(v, 6) for v in lo], [round(v, 6) for v in hi]) if seen else (None, None)


def _diagonal(primitives: Sequence[Dict[str, Any]]) -> float:
    lo, hi = _bbox(primitives)
    if lo is None or hi is None:
        return 0.0
    return math.dist(lo, hi) or 0.0


def mesh_report(
    scene: Dict[str, Any],
    *,
    degenerate_gate: float = 0.001,
    flipped_gate: int = 0,
    nonmanifold_gate: Optional[int] = None,
    dup_gate: Optional[float] = None,
    islands_gate: int = 32,
) -> Checks:
    """Grade the parsed scene into checks.py rows (numbers, not adjectives).

    Gates (a gate = hard pass/fail; the rest are recorded evidence):
    - ``degenerate_gate``: max ratio of zero-area / repeated-index triangles.
    - ``flipped_gate``:   max edges shared by two faces running the SAME way
      (winding flip — the numeric cousin of the source repo's "fold" metric).
    - ``nonmanifold_gate``: max edges used by 3+ faces (None = evidence only).
    - ``dup_gate``: max ratio of exactly duplicated vertex positions
      (None by default: UV unwrapping legitimately splits vertices).
    - ``islands_gate``: max connected components across the whole file.
    """
    checks = Checks(artifact=scene["name"], meta={"source": "core.mesh_report", "bytes": scene["bytes"]})
    prims = scene["primitives"]
    total_v = sum(len(p["vertices"]) for p in prims)
    total_t = sum(len(p["indices"]) // 3 for p in prims)
    diag = _diagonal(prims)
    lo, hi = _bbox(prims)

    checks.add("counts", True, "evidence", primitives=len(prims), meshes=scene["meshes"],
               vertices=total_v, triangles=total_t, nodes=scene["nodes"],
               non_triangle_prims_skipped=scene["mode_skipped"])

    # --- degenerate triangles: repeated indices or (near) zero area ----------
    degen = 0
    eps = (diag * 1e-9) ** 2 if diag else 0.0
    for prim in prims:
        v = prim["vertices"]
        idx = prim["indices"]
        for t in range(len(idx) // 3):
            a, b, c = idx[3 * t], idx[3 * t + 1], idx[3 * t + 2]
            if a == b or b == c or a == c:
                degen += 1
                continue
            p, q, r = v[a], v[b], v[c]
            u = (q[0] - p[0], q[1] - p[1], q[2] - p[2])
            w = (r[0] - p[0], r[1] - p[1], r[2] - p[2])
            cx = u[1] * w[2] - u[2] * w[1]
            cy = u[2] * w[0] - u[0] * w[2]
            cz = u[0] * w[1] - u[1] * w[0]
            if cx * cx + cy * cy + cz * cz <= eps:
                degen += 1
    ratio = degen / total_t if total_t else 0.0
    checks.add("degenerate_triangles", ratio <= degenerate_gate,
               f"{degen} of {total_t} triangles (gate {degenerate_gate:.4%})",
               degenerate=degen, total=total_t, ratio=round(ratio, 6))

    # --- winding + non-manifold edges via undirected edge census ------------
    # A consistently wound manifold edge is used twice, once per direction:
    # counts (1,1). Same direction twice = a face is flipped; more than two
    # uses overall = a non-manifold seam. Classify per edge, once.
    flipped = 0
    nonmanifold = 0
    for prim in prims:
        keyed: Dict[Tuple[int, int], List[int]] = {}  # (lo, hi) -> [a->b, b->a]
        idx = prim["indices"]
        for t in range(len(idx) // 3):
            a, b, c = idx[3 * t], idx[3 * t + 1], idx[3 * t + 2]
            for e in ((a, b), (b, c), (c, a)):
                k = (e[0], e[1]) if e[0] < e[1] else (e[1], e[0])
                entry = keyed.setdefault(k, [0, 0])
                entry[0 if e[0] < e[1] else 1] += 1
        for counts in keyed.values():
            if counts[0] + counts[1] > 2:
                nonmanifold += 1
            elif max(counts) >= 2:
                flipped += 1
    checks.add("winding_flipped_edges", flipped <= flipped_gate,
               "edges traversed twice in the same direction (flipped faces)" if flipped else "winding consistent",
               flipped_edges=flipped)
    checks.add("nonmanifold_edges", nonmanifold_gate is None or nonmanifold <= nonmanifold_gate,
               "evidence (no gate)" if nonmanifold_gate is None else f"gate {nonmanifold_gate}",
               nonmanifold_edges=nonmanifold)

    # --- duplicated positions (per primitive, exact match) ------------------
    dup = 0
    for prim in prims:
        seen: Dict[Tuple[float, float, float], int] = {}
        for v in prim["vertices"]:
            seen.setdefault(v, 0)
            seen[v] += 1
        dup += sum(n - 1 for n in seen.values() if n > 1)
    dup_ratio = dup / total_v if total_v else 0.0
    checks.add("duplicate_vertices", dup_gate is None or dup_ratio <= dup_gate,
               "informational (UV splits are legitimate)" if dup_gate is None else f"gate {dup_gate:.4%}",
               duplicates=dup, vertices=total_v, ratio=round(dup_ratio, 6))

    # --- islands: connected components over triangle adjacency --------------
    islands = 0
    for prim in prims:
        parent = list(range(len(prim["vertices"])))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        idx = prim["indices"]
        for t in range(len(idx) // 3):
            a, b, c = find(idx[3 * t]), find(idx[3 * t + 1]), find(idx[3 * t + 2])
            if a != b:
                parent[b] = a
            if a != c:
                parent[c] = a
        islands += len({find(i) for i in range(len(prim["vertices"]))})
    checks.add("islands", islands <= islands_gate,
               f"vertex-connected components in index space (UV seams split, gate {islands_gate})",
               islands=islands)

    checks.add("bbox", True, "evidence (raw accessor bounds, no node transform)",
               min=list(lo) if lo else None,
               max=list(hi) if hi else None,
               diagonal=round(diag, 6))
    return checks


def check_file(path: str, out: Optional[str] = None, **gates: Any) -> Dict[str, Any]:
    """Parse + grade + save the sibling report; return the summary dict.

    Default output: ``<glb>.mesh_report.json`` next to the asset (explicit
    name so it never collides with a pipeline's own report.json). Exit code is
    the caller's job: ``summary["failed"] == 0`` means green.
    """
    scene = parse_glb(path)
    checks = mesh_report(scene, **gates)
    target = out or (str(path) + ".mesh_report.json" if str(path).endswith(".glb")
                     else str(Path(path).with_suffix(".mesh_report.json")))
    checks.save(target)
    summary = checks.summary()
    summary["report"] = target
    return summary


if __name__ == "__main__":
    raise SystemExit("use scripts/mesh_report.py")
