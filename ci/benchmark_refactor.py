"""Reproduce the synthetic measurements in REFACTOR_SUMMARY.md.

Run once per assembled tree using PYTHONPATH. No STEP data or network needed.
"""

import gc
import json
import statistics
import time
import tracemalloc
from dataclasses import replace
from functools import wraps
from unittest.mock import patch

import numpy as np
from dsac29 import (
    compare,
    registration_gate,
    report,
    shared_mesh,
    step_io,
    step_reexport_tolerance,
)
from dsac29.geometry import describe
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Trsf, gp_Vec
from OCP.TopLoc import TopLoc_Location


def median_cpu_ms(run):
    run()
    samples = []
    for _ in range(7):
        begin = time.process_time_ns()
        run()
        samples.append(time.process_time_ns() - begin)
    return round(statistics.median(samples) / 1e6, 3)


def count_calls(fn):
    @wraps(fn)
    def measured(*args, **kwargs):
        measured.calls += 1
        return fn(*args, **kwargs)

    measured.calls = 0
    return measured


def registration(part):
    items = []
    for i in range(2500):
        move = gp_Trsf()
        move.SetTranslation(gp_Vec(5 * i, 0, 0))
        items.append(
            replace(
                part,
                shape=part.shape.Moved(TopLoc_Location(move)),
                center=part.center + [5 * i, 0, 0],
            )
        )
    cache = registration_gate.FrameProofCache()
    points = np.asarray([p.center for p in items])
    cache.lookup_points = (points, points.copy())
    counter = count_calls(step_reexport_tolerance.world_candidate)
    with patch.object(step_reexport_tolerance, "world_candidate", counter):
        for sample in (24, 48, 64):
            result = registration_gate._frame_support(
                items, items, 0.01, proofs=sample, proof_cache=cache
            )
            assert result["proofs"] == sample and result["count"] == len(items)
    return counter.calls


def coincident(part):
    # Distinct lists and occurrences exercise normal matching. Passing a single
    # list twice would take the shortcut reserved for a byte-identical input.
    old = [replace(part) for _ in range(160)]
    new = [replace(part) for _ in range(160)]

    def run():
        rows = compare.compare(
            old, new, 0.01, revision_only=True, exact_serialization=True
        )
        assert [(r.a_index, r.b_index, r.status) for r in rows] == [
            (i, i, "SAME") for i in range(160)
        ]

    milliseconds = median_cpu_ms(run)
    counter = count_calls(compare._location_matrix)
    with patch.object(compare, "_location_matrix", counter):
        run()
    assert counter.calls > 0
    return {"cpu_ms": milliseconds, "placement_calls": counter.calls}


def bom(changed):
    count = 50000
    groups = [list(range(i, count, 607)) for i in range(607)]
    rows = [compare.Record(i, count - i - 1, "SAME", "") for i in range(count)]
    if changed:
        rows[-1].status = "CHANGED"

    def run():
        if hasattr(report, "_verified_bom_transfer"):
            complete, result = report._verified_bom_transfer(groups, rows, count, count)
            assert complete == (not changed)
        else:
            result = report.reuse_verified_bom_groups(groups, rows, count, count)
            if result is None:
                result = report.partial_verified_bom_groups(groups, rows, count, count)
        transferred = sum(map(len, result))
        assert len(result) == len(groups) and transferred == count - int(changed)

    milliseconds = median_cpu_ms(run)
    tracemalloc.start()
    run()
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {"cpu_ms": milliseconds, "peak_python_bytes": peak}


def export_and_preview():
    blocks = [BRepPrimAPI_MakeBox(i + 1, 2, 3).Shape() for i in range(100)]
    document = step_io.ColoredDocument()
    counter = count_calls(document._serialized_brep_signature)
    with patch.object(document, "_serialized_brep_signature", counter):
        for i, shape in enumerate(blocks):
            document.add(shape, str(i), (0.1, 0.2, 0.3), source_name="pin")
    assert document.definitions_created == len(blocks)
    meshes = shared_mesh.SharedMesh()
    triangles = np.arange(9000, dtype=float).reshape(-1, 3, 3)
    tracemalloc.start()
    for shape in blocks:
        meshes.pack(shape, 0.15, np.zeros(3), lambda *args: triangles)
    assert meshes.definitions == len(blocks)
    gc.collect()
    retained = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    return {"serializations": counter.calls, "retained_mesh_python_bytes": retained}


if __name__ == "__main__":
    base = describe(BRepPrimAPI_MakeBox(8.0, 9.0, 10.0).Shape(), "pin", "pin")
    print(
        json.dumps(
            {
                "candidate_checks": registration(base),
                "coincident": coincident(base),
                "bom_same": bom(False),
                "bom_changed": bom(True),
                "export_preview": export_and_preview(),
            },
            indent=2,
        )
    )
