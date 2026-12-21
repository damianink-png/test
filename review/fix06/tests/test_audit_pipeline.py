"""Cross-stage regressions for the 0.6.15 user diagnostic bottlenecks."""
import json
from dataclasses import replace
import numpy as np
import pytest
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Trsf, gp_Vec, gp_Ax1, gp_Pnt, gp_Dir
from OCP.TopLoc import TopLoc_Location
from dsac29.geometry import describe, _precise_world_bounds
from dsac29.parallel_import import write_cache, read_cache
from dsac29 import occurrence_identity, deferred_alignment
from dsac29.world_bounds import WorldBoundsCache
from dsac29.geometry_registry import GeometryRegistry


def test_memory_counters_for_native_diagnostic_journal():
    import sys
    from pathlib import Path
    from dsac29 import trace_r22

    rss, peak = trace_r22.memory_mib()
    if sys.platform == 'win32' or Path('/proc/self/status').exists():
        assert rss > 0 and peak >= rss


def test_replacing_diagnostic_journal_closes_previous_handle(tmp_path):
    import subprocess
    import sys
    script = """
import sys
from pathlib import Path
from dsac29 import trace_r22 as trace
base = Path(sys.argv[1])
trace.setup(base / 'first')
previous = trace._fault_log
assert previous and not previous.closed
trace.setup(base / 'second')
assert previous.closed
assert trace._fault_log and not trace._fault_log.closed
trace.mark('geometry', 'END')
"""
    subprocess.run([sys.executable, '-c', script, str(tmp_path)], check=True, timeout=30)
    journal = tmp_path / 'second' / '_ETAPY_DIAGNOSTYKA.jsonl'
    assert json.loads(journal.read_text(encoding='utf-8').splitlines()[-1])['event'] == 'END'


@pytest.mark.parametrize('mode', ['default', '1', '0'])
def test_journal_preserves_pair_order_and_syncs_errors_and_stage_changes(tmp_path, mode):
    """Keep process-global diagnostics and clock changes inside a disposable child."""
    import os
    import subprocess
    import sys

    script = """
import sys, os, json
from pathlib import Path
from unittest.mock import patch
from dsac29 import trace_r22 as trace
base = Path(sys.argv[1])
trace.setup(base)
path = base / '_ETAPY_DIAGNOSTYKA.jsonl'
with patch.object(trace.os, 'fsync') as sync, patch.object(trace.time, 'perf_counter', return_value=trace._start) as clock:
    for i in range(50):
        assert trace.brep_call('rigid', i, i, lambda: True)
    calls = [sync.call_count]
    clock.return_value += .35
    trace.brep_call('rigid', 50, 50, lambda: False)
    calls.append(sync.call_count)
    try:
        trace.brep_call('rigid', 51, 51, lambda: 1 / 0)
    except ZeroDivisionError:
        pass
    else:
        raise AssertionError('The journal swallowed a native failure')
    calls.append(sync.call_count)
    trace.mark('rigid', 'END')
    calls.append(sync.call_count)
    print(json.dumps(calls))
"""
    env = os.environ.copy()
    if mode == 'default':
        env.pop('DSCOMPARE_TRACE_BREP', None)
    else:
        env['DSCOMPARE_TRACE_BREP'] = mode
    output = subprocess.check_output([sys.executable, '-c', script, str(tmp_path)],
                                     env=env, text=True, timeout=30)
    events = [json.loads(line) for line in (tmp_path / '_ETAPY_DIAGNOSTYKA.jsonl')
              .read_text(encoding='utf-8').splitlines()]
    assert [row['event'] for row in events[-2:]] == ['PAIR_ERROR', 'END']
    assert events[-1]['brep_calls'] == 52
    if mode != '0':
        assert [(row['call'], row['event']) for row in events[1:-3]] == [
            (i, event) for i in range(1, 52) for event in ('PAIR_BEGIN', 'PAIR_END')]
        assert events[-3]['event'] == 'PAIR_BEGIN' and events[-3]['a_id'] == 51
    else:
        assert len(events) == 3
    assert json.loads(output) == {
        'default': [1, 2, 3, 4], '1': [100, 102, 104, 105], '0': [0, 0, 1, 2],
    }[mode]


def test_abrupt_native_exit_keeps_the_last_started_pair(tmp_path):
    import os
    import subprocess
    import sys
    script = """
import os, sys
from dsac29 import trace_r22 as trace
trace.setup(sys.argv[1])
trace.brep_call('rigid', 5, 6, lambda: True)
trace.brep_call('rigid', 7, 8, lambda: os._exit(47))
"""
    env = os.environ.copy()
    env.pop('DSCOMPARE_TRACE_BREP', None)
    child = subprocess.run([sys.executable, '-c', script, str(tmp_path)], env=env, timeout=30)
    assert child.returncode == 47
    last = json.loads((tmp_path / '_ETAPY_DIAGNOSTYKA.jsonl').read_text(encoding='utf-8').splitlines()[-1])
    assert (last['event'], last['a_id'], last['b_id']) == ('PAIR_BEGIN', 7, 8)


@pytest.mark.parametrize('status, expected', [
    ('VmHWM:\t3072 kB\nVmRSS:\t2048 kB\n', (2., 3.)),
    ('VmHWM:\tbad\nVmRSS:\t2048 kB\n', (2., None)),
    ('VmRSS:\n', (None, None)),
])
def test_unavailable_memory_counter_does_not_interrupt_geometry(monkeypatch, status, expected):
    from io import StringIO
    from types import SimpleNamespace
    from dsac29 import trace_r22

    monkeypatch.setattr(trace_r22, 'sys', SimpleNamespace(platform='linux'))
    monkeypatch.setattr(trace_r22, 'open', lambda *args, **kwargs: StringIO(status), raising=False)
    assert trace_r22.memory_mib() == expected


def copies(count=12):
    shape = BRepPrimAPI_MakeBox(7., 11., 13.).Shape()
    rows = []
    for i in range(count):
        tr = gp_Trsf(); tr.SetTranslation(gp_Vec(i*20., i*3., 0.))
        part = describe(shape.Moved(TopLoc_Location(tr)), 'part', str(i))
        part.step_definition_key = ('immutable-import-A', '0:1:1:10', 1)
        rows.append(part)
    return rows


@pytest.mark.parametrize("value", [0., 1.00001, float("nan"), float("inf")])
def test_invalid_tolerance_rejected_before_touching_step_or_results(tmp_path, value):
    from dsac29 import cli
    with pytest.raises(ValueError, match="Tolerancja"):
        cli.process(tmp_path/'a.step', tmp_path/'b.step', tmp_path/'results', tolerance=value)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("outcome", ["interrupt", "positive", "negative", "error"])
def test_slow_bom_proof_preserves_result_errors_and_interrupts(monkeypatch, outcome):
    from dsac29 import report
    parts = copies(3)
    ctx = GeometryRegistry()
    now, checks = [0.0], []
    monkeypatch.setattr(report, "perf_counter", lambda: now[0])
    monkeypatch.setattr(ctx, "definition", lambda part: part.path)
    monkeypatch.setattr(ctx, "exact_digest", lambda part: None)

    def check(left, right, tolerance):
        checks.append((left.path, right.path))
        now[0] += 6.0
        if outcome == "interrupt":
            raise KeyboardInterrupt("cancelled")
        if outcome == "error":
            raise RuntimeError("native error")
        return outcome == "positive"

    monkeypatch.setattr(ctx, "rigid_equivalent", check)
    if outcome == "interrupt":
        with pytest.raises(KeyboardInterrupt, match="cancelled"):
            report.geometry_groups(parts, context=ctx, time_budget_s=5)
        return
    groups = report.geometry_groups(parts, context=ctx, time_budget_s=5)
    assert groups == ([[0, 1], [2]] if outcome == "positive" else [[0], [1], [2]])
    assert len(checks) == 1
    assert ctx.stats["bom_budget_exhausted"] == 1
    assert len(ctx.bom_errors) == int(outcome == "error")


@pytest.mark.parametrize('bad_groups', [[[0], [2]], [[-1, 0, 1]], [[0, 2, 3]], [[0, 0, 2]]])
def test_malformed_source_bom_never_seeds_partial_or_complete_transfer(bad_groups):
    from dsac29.compare import Record
    from dsac29.report import reuse_verified_bom_groups, partial_verified_bom_groups
    records = [Record(i, 2-i, 'SAME', '') for i in range(3)]
    assert reuse_verified_bom_groups(bad_groups, records, 3, 3) is None
    assert partial_verified_bom_groups(bad_groups, records, 3, 3) == []


def test_only_verified_pairs_seed_partial_bom_preserving_occurrence_order():
    from dsac29.compare import Record
    from dsac29.report import reuse_verified_bom_groups, partial_verified_bom_groups
    groups = [[5, 2, 1], [4, 3], [0]]
    records = [Record(i, 5-i, status, '') for i, status in enumerate(
        ('UNCERTAIN', 'RENAMED', 'MOVED', 'CHANGED', 'SAME', 'SAME'))]
    assert reuse_verified_bom_groups(groups, records, 6, 6) is None
    assert partial_verified_bom_groups(groups, records, 6, 6) == [[0, 3, 4], [1]]
    for bad in (Record(0, 1, 'MOVED', ''), Record(2, 5, 'SAME', ''), Record(0, 6, 'SAME', '')):
        assert partial_verified_bom_groups(groups, [*records, bad], 6, 6) == []


def test_import_transport_preserves_definitions_and_distinct_placements(tmp_path, monkeypatch):
    original = copies()
    write_cache(tmp_path, original, {'solids': len(original)})
    restored, stats = read_cache(tmp_path)
    assert stats['solids'] == len(original)
    assert [x.step_definition_key for x in restored] == [x.step_definition_key for x in original]
    assert np.allclose([x.center for x in restored], [x.center for x in original])
    calls = []
    canonical = occurrence_identity._canonical
    def counted(*args):
        calls.append(1)
        return canonical(*args)
    monkeypatch.setattr(occurrence_identity, '_canonical', counted)
    result = occurrence_identity.prepare_occurrence_identities(restored, [])
    assert len(calls) == 1
    assert result['xcaf_reuse'] == len(original)-1
    from dsac29.compare import _location_matrix
    assert not np.allclose(_location_matrix(restored[0]), _location_matrix(restored[1]))


def test_old_transport_schema_and_invalid_identity_are_rejected(tmp_path):
    write_cache(tmp_path, copies(1), {})
    path = tmp_path/'shapes.json'
    meta = json.loads(path.read_text())
    meta['schema'] = 1; path.write_text(json.dumps(meta))
    with pytest.raises(RuntimeError, match='wersja'):
        read_cache(tmp_path)
    meta['schema'] = 2
    meta['solids'][0]['step_definition_key'] = ['wrong']
    path.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match='XCAF'):
        read_cache(tmp_path)


def test_native_normalization_cache_does_not_lose_wrapper_identity(monkeypatch):
    rows = copies(30)
    for part in rows:
        del part.step_definition_key
    calls = []
    canonical = occurrence_identity._canonical
    def counted(*args):
        calls.append(1)
        return canonical(*args)
    monkeypatch.setattr(occurrence_identity, '_canonical', counted)
    result = occurrence_identity.prepare_occurrence_identities(rows, [])
    assert len(calls) == 1
    assert result['native_reuse'] == 29


def test_exact_bounds_shared_across_stages_and_translated_instances():
    rows = copies(30); context = GeometryRegistry()
    first = WorldBoundsCache.shared(context)
    for part in rows:
        assert first.bounds(part) == pytest.approx(_precise_world_bounds(part.shape), abs=1e-8)
    second = WorldBoundsCache.shared(context)
    assert first is second
    for part in rows:
        second.bounds(part)
    assert first.calculations == 1
    assert first.hits == 59


def test_bounds_rotation_and_replaced_geometry_do_not_reuse_stale_box():
    part = copies(1)[0]; cache = WorldBoundsCache()
    cache.bounds(part)
    tr = gp_Trsf(); tr.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(0, 0, 1)), .7)
    rotated = replace(part, shape=part.shape.Moved(TopLoc_Location(tr)))
    assert cache.bounds(rotated) == pytest.approx(_precise_world_bounds(rotated.shape))
    part.shape = BRepPrimAPI_MakeBox(50., 11., 13.).Shape()
    assert cache.bounds(part) == pytest.approx(_precise_world_bounds(part.shape))
    assert cache.calculations == 3


@pytest.mark.parametrize('change_pose', [False, True])
def test_retry_retains_finished_negatives_only_for_identical_pose(monkeypatch, change_pose):
    from test_incomplete_registration_retry import scene
    from dsac29.registration_search import continue_registration
    a, b, rows, state = scene(monkeypatch)
    snapshots = []
    def support(*args, **kwargs):
        cache = kwargs['proof_cache']
        snapshots.append(set(cache.completed_negative_pairs))
        if len(snapshots) == 1:
            cache.completed_negative_pairs.add((0, 0))
            cache.failed_pairs.add((1, 1))
            cache.native_errors[1, 1] = 'fixture timeout'
        return dict(count=8, checked=8, proofs=0)
    monkeypatch.setattr(deferred_alignment, 'frame_support', support)
    deferred_alignment.propose(a, b, rows, .01, search_state=state)
    assert state.failures[0]['completed_negative_pairs'] == [(0, 0)]
    if change_pose:
        state.failures[0]['offset'][0] += .04
    continue_registration(a, b, .01, state)
    assert snapshots[1] == (set() if change_pose else {(0, 0)})


def test_expired_anchor_search_keeps_previous_diagnostics():
    from types import SimpleNamespace
    from dsac29.unique_anchors import proven_translations
    evidence = {'proven': 2, 'anchors': [{'a': 0, 'b': 1}]}
    state = SimpleNamespace(unique_anchor_diagnostics=evidence)
    assert proven_translations([], [], .01, state, 0, clock=lambda: 1) == []
    assert state.unique_anchor_diagnostics is evidence


def test_retry_uses_other_diverse_witnesses_without_shrinking_sample():
    from dsac29.registration_gate import _select_retry_proof_pairs
    parts = copies(80); pairs = [(i, i) for i in range(80)]
    initial = _select_retry_proof_pairs(pairs, parts, 24, set())
    slow = set(initial[:18])
    retry = _select_retry_proof_pairs(pairs, parts, 24, slow)
    assert len(retry) == len(set(retry)) == 24
    assert not slow.intersection(retry)
    assert {i for i, j in retry} != {i for i, j in initial}
    full = _select_retry_proof_pairs(pairs, parts, 80, slow)
    assert set(full) == set(pairs)  # exhausted alternatives must not hide failures
    assert set(full[-18:]) == slow


def test_persistent_import_namespace_survives_cache_but_not_changed_source(tmp_path, monkeypatch):
    from pathlib import Path
    from dsac29.import_cache import load_step_persistent
    monkeypatch.setenv('DSCOMPARE_IMPORT_CACHE', 'on')
    monkeypatch.setenv('DSCOMPARE_CACHE_DIR', str(tmp_path/'cache'))
    source = Path(__file__).resolve().parents[1]/'samples'/'RAMA_REV_03.step'
    path = tmp_path/'input.step'; path.write_bytes(source.read_bytes())
    first = load_step_persistent(path)
    cached = load_step_persistent(path)
    assert [p.step_definition_key for p in first] == [p.step_definition_key for p in cached]
    path.write_bytes(path.read_bytes().replace(b'ISO-10303-21;', b'ISO-10303-21;\n/* changed */', 1))
    changed = load_step_persistent(path)
    assert first[0].step_definition_key != changed[0].step_definition_key


def test_expanded_frame_sample_keeps_all_preliminary_witnesses():
    from test_r13_deferred_alignment import models
    from dsac29.registration_gate import frame_support, FrameProofCache
    a, _ = models(count=80, stable=80, shift=0)
    cache = FrameProofCache()
    initial = frame_support(a, a, .01, proofs=24, proof_cache=cache)
    saved = list(cache.sample_pairs)
    expanded = frame_support(a, a, .01, proofs=48, proof_cache=cache)
    assert initial['proofs'] == 24 and expanded['proofs'] == 48
    assert cache.sample_pairs[:24] == saved
    assert len(set(cache.sample_pairs)) == 48
    assert cache.proof_calls == 48


def test_broad_bounds_contain_exact_bounds_without_extrema(monkeypatch):
    from dsac29 import geometry
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    part = describe(BRepPrimAPI_MakeCylinder(6., 17.).Shape(), 'cylinder', '0')
    tr = gp_Trsf(); tr.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(1, 1, 0)), .7)
    part.shape = part.shape.Moved(TopLoc_Location(tr))
    exact = geometry._precise_world_bounds(part.shape)
    def forbidden(*args):
        raise AssertionError('Broad phase must not compute precise extrema')
    monkeypatch.setattr(geometry, '_precise_world_bounds', forbidden)
    cache = WorldBoundsCache()
    broad = cache.broad_bounds(part)
    assert np.all(broad[:3] <= exact[:3] + 1e-8)
    assert np.all(broad[3:] >= exact[3:] - 1e-8)
    delta = np.array([130., 280., 410.])
    tr = gp_Trsf(); tr.SetTranslation(gp_Vec(*delta))
    moved = replace(part, shape=part.shape.Moved(TopLoc_Location(tr)))
    assert cache.broad_bounds(moved) == pytest.approx(broad + np.tile(delta, 2))
    assert cache.calculations == 0
    assert cache.broad_calculations == 1
    assert cache.broad_hits == 1


@pytest.mark.parametrize('worker', [False, True])
def test_disabled_import_cache_does_not_repeat_key_lookup(tmp_path, monkeypatch, worker):
    from dsac29 import import_cache, parallel_import, step_io

    model = tmp_path / 'model.step'
    model.write_bytes(b'validated by stub')
    monkeypatch.setenv('DSCOMPARE_IMPORT_CACHE', 'off')
    calls = []
    original = import_cache.cache_key

    def counted(path, **kw):
        calls.append(path)
        return original(path, **kw)

    monkeypatch.setattr(import_cache, 'cache_key', counted)
    monkeypatch.setattr(step_io, 'load_step', lambda *args, **kwargs: copies(1))
    if worker:
        parallel_import.import_worker(model, tmp_path / 'worker', 2)
    else:
        assert len(import_cache.load_step_persistent(model)) == 1
    assert len(calls) <= 1


def test_malformed_persistent_import_index_falls_back_to_real_source(tmp_path, monkeypatch):
    from dsac29 import import_cache, step_io

    monkeypatch.setenv('DSCOMPARE_IMPORT_CACHE', 'on')
    monkeypatch.setenv('DSCOMPARE_CACHE_DIR', str(tmp_path / 'cache'))
    source = tmp_path / 'p.step'
    source.write_bytes(b'model')
    key = import_cache.cache_key(source)[0]
    folder = import_cache.root_dir() / key[:2] / key
    folder.mkdir(parents=True)
    (folder / 'READY.json').write_text('[]')
    original = copies(2)
    monkeypatch.setattr(step_io, 'load_step', lambda *args, **kw: original)
    assert import_cache.load_step_persistent(source) is original


def test_parallel_import_keeps_split_utf8_and_final_worker_messages(tmp_path, monkeypatch):
    from dsac29 import parallel_import as worker

    models = [tmp_path / 'A.step', tmp_path / 'B.step']
    for model in models:
        model.write_bytes(b'model')
    monkeypatch.setattr(worker, '_worker_command', lambda path, folder, count: folder)
    monkeypatch.setattr(worker.time, 'sleep', lambda delay: None)
    monkeypatch.setattr(worker, 'read_cache', lambda folder: (copies(1), {}))

    class Process:
        def __init__(self, path, **kwargs):
            self.events = path / '_POSTEP_V37.jsonl'
            (path / 'import_timing.json').write_text('{"import_s":0.1}')
            self.polls = 0
            self.returncode = None

        def poll(self):
            self.polls += 1
            if self.polls == 1:
                self.events.write_bytes(b'{"tekst":"Za' + bytes([0xc5]))
            if self.polls == 2:
                with self.events.open('ab') as stream:
                    stream.write(bytes([0x82]) + b'adowano"}\n{bad}\n{"tekst":"Gotowe"}')
                self.returncode = 0
            return self.returncode

        def terminate(self):
            self.returncode = 1

        def wait(self, timeout=None):
            return self.returncode

    monkeypatch.setattr(worker.subprocess, 'Popen', Process)
    messages = []
    worker.load_pair(*models, tmp_path / 'out', progress=messages.append)
    for role in 'AB':
        assert [m for m in messages if m.startswith(f'Model {role}: ')] == [
            f'Model {role}: Załadowano', f'Model {role}: Gotowe']


def test_cli_passes_bom_timing_without_reloading_summary(tmp_path, monkeypatch):
    from pathlib import Path
    from dsac29 import cli
    from dsac29.step_io import ColoredDocument

    source = tmp_path / 'test.step'
    output = tmp_path / 'report'
    doc = ColoredDocument()
    doc.add(copies(1)[0].shape, 'part', (.2, .5, .7))
    doc.write(source)
    read = Path.read_text
    reads = []

    def spy(path, *args, **kwargs):
        if path.name == 'PODSUMOWANIE.json':
            reads.append(path)
        return read(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', spy)
    cli.process(str(source), str(source), str(output), step=False, diff_step=False,
                revision_style=True, full_bom=True, progress=None)
    summary = json.loads(read(output / 'PODSUMOWANIE.json', encoding='utf-8'))
    timings = json.loads(read(output / 'CZASY_ANALIZY.json', encoding='utf-8'))
    assert summary['statuses'] == {'SAME': 1}
    assert summary['bom_seconds'] == timings['bom_grouping_s']
    assert not reads
