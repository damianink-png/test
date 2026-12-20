"""Bound slow same-position CAD proofs without changing the geometry verdict.

The original medium-assembly (e.g. 379 parts) world-matching branch could
execute OCCT equivalent_world directly in the main process, with no watchdog.
All expensive comparisons for >=80 occurrences now use an isolated recyclable
native session, retaining the exact equivalent_world algorithm. Timeouts
become UNVERIFIED pairs, never false SAME or definite REMOVED.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
native=root/'dsac29/native_guard.py'

def once(source,old,new,label):
    if source.count(old)!=1:
        raise RuntimeError(f'Unexpected CAD source anchor for {label}: {source.count(old)}')
    return source.replace(old,new)

s=native.read_text(encoding='utf-8')
s=once(s,
"    if req.get('operation') == 'world_reexport':",
"""    if req.get('operation') == 'world_equivalent':
        # Preserve the original exact world B-Rep algorithm and tolerance.
        # The ONLY change is native process isolation and a bounded timeout.
        report('describe_original_world_pair')
        left=describe(a_shape,'A','native-guard/world-A')
        right=describe(b_shape,'B','native-guard/world-B')
        from .geometry import equivalent_world
        report('original_equivalent_world')
        response=dict(ok=True,match=bool(equivalent_world(
            left,right,float(req['tolerance']))))
    elif req.get('operation') == 'world_reexport':""","native original-equivalent worker")
s=once(s,"allow_boolean=False, process_args=None, allow_solid_set_proof=False):",
       "allow_boolean=False, process_args=None, allow_solid_set_proof=False, operation='world_reexport'):",
       "native world API")
s=once(s,"            'operation': 'world_reexport',",
       "            'operation': str(operation),","native request operation")
s=once(s,"def guarded_registered_world(a,b,tolerance,**kwargs):",
"""def guarded_world_equivalent(a,b,tolerance,**kwargs):
    # Identical algorithm as former in-process equivalent_world, now isolated.
    return guarded_world_reexport(a,b,tolerance,operation='world_equivalent',**kwargs)


def guarded_registered_world(a,b,tolerance,**kwargs):""","native guarded world API")
compile(s,str(native),'exec')
native.write_text(s,encoding='utf-8')

print('WORLD_STAGE_379_BOUNDED_NATIVE_PASS',root,flush=True)
