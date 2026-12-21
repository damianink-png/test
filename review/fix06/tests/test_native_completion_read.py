"""Windows completion mailbox retry is bounded and fail-closed."""
import json
import sys
import tempfile
from pathlib import Path
import pytest
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from dsac29 import native_guard
from dsac29.geometry import describe
from dsac29.native_session import WorldSession, world_session
from dsac29.native_guard import NativeGeometryFailure, guarded_rigid

class LiveChild:
    def poll(self): return None
    def terminate(self): pass
    def wait(self, **kwargs): return 0

@pytest.mark.parametrize("failures,expected", [(2,True),(1000,False)])
def test_completion_read_lock(tmp_path,monkeypatch,failures,expected):
    session=WorldSession()
    session.directory=tempfile.TemporaryDirectory(dir=tmp_path)
    session.process=LiveChild()
    root=Path(session.directory.name)
    request=tmp_path/"request.json";request.write_text("{}")
    reply=tmp_path/"reply.json";reply.write_text("{}")
    completion=root/"completed_00000001.json"
    completion.write_text(json.dumps({"sequence":1}))
    original=Path.read_text
    attempts=[0]
    def read(self,*args,**kwargs):
        if self==completion and attempts[0]<failures:
            attempts[0]+=1
            raise PermissionError(13,"Windows temporary sharing violation")
        return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,"read_text",read)
    try:
        if expected:
            session.execute(request,reply,2)
            assert attempts[0]==failures
        else:
            with pytest.raises(NativeGeometryFailure,match="potwierdzenie"):
                session.execute(request,reply,2)
            assert session.process is None
    finally:
        session.close()


def box(height=8):
    return describe(BRepPrimAPI_MakeBox(4, 6, height).Shape(), 'part', 'fixture')


def test_rigid_proofs_have_independent_verdicts_and_honour_explicit_process():
    left = box()
    with world_session() as session:
        assert guarded_rigid(left, box(), .01)[0] is True
        assert guarded_rigid(left, box(9), .01)[0] is False
        assert session.starts == 1 and session.sequence == 2
        child = session.process
        # A caller requesting an explicit child must still get one.
        with pytest.raises(NativeGeometryFailure, match='91'):
            guarded_rigid(left, left, .01, process_args=[sys.executable, '-c', 'raise SystemExit(91)'])
        assert child is session.process and session.sequence == 2
        assert guarded_rigid(left, box(), .01)[0] is True
        assert session.starts == 1 and session.sequence == 3
    assert child.poll() is not None


def test_failed_rigid_request_discards_child_and_preserves_next_proof():
    part = box()
    with world_session() as session:
        with pytest.raises(NativeGeometryFailure):
            guarded_rigid(part, part, .01, timeout_s=.0001)
        assert session.process is None and session.directory is None
        assert guarded_rigid(part, box(9), .01)[0] is False
        assert session.starts == 2 and session.sequence == 1


@pytest.mark.parametrize('operation', ['rigid', 'world'])
@pytest.mark.parametrize('payload', [[], {'ok': True, 'match': 1}])
def test_invalid_proof_reply_invalidates_session(monkeypatch, operation, payload):
    def malformed(request, reply, timeout_s):
        Path(reply).write_text(json.dumps(payload), encoding='utf-8')

    part = box()
    with world_session() as session:
        session.process = LiveChild()
        monkeypatch.setattr(session, 'execute', malformed)
        check = guarded_rigid if operation == 'rigid' else native_guard.guarded_world_reexport
        with pytest.raises(NativeGeometryFailure):
            check(part, part, .01)
        assert session.process is None


@pytest.mark.parametrize('payload', [[], {'ok': True, 'common_volume': True}])
def test_common_rejects_malformed_reply_even_when_volume_is_one(payload):
    # The mock child returns a real B-Rep of volume 1. True compares equal to
    # 1 in Python but is not a valid JSON volume.
    shape = BRepPrimAPI_MakeBox(1, 1, 1).Shape()
    script = (
        "import json,shutil,sys,pathlib;"
        "r=json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'));"
        "shutil.copyfile(r['a'],r['common_shape']);"
        f"pathlib.Path(sys.argv[2]).write_text({json.dumps(payload)!r},encoding='utf-8')"
    )
    with pytest.raises(NativeGeometryFailure):
        native_guard.guarded_common(shape, shape, .01, process_args=[sys.executable, '-c', script])
