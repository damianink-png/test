"""Recover one repeated world witness before marking its occurrences unknown."""
from pathlib import Path
import sys
native=Path(sys.argv[1])/'dsac29/native_guard.py'
s=native.read_text()
changes=[
    ("operation='world_reexport'):", "operation='world_reexport', proof_stages_out=None):"),
    ("            trace.mark('native_world','PROOF_STAGES',proof_stages=stages if isinstance(stages,list) and all(isinstance(v,str) for v in stages) else [])",
     """            stages=stages if isinstance(stages,list) and all(isinstance(v,str) for v in stages) else []
            if proof_stages_out is not None:
                proof_stages_out.extend(stages)
            trace.mark('native_world','PROOF_STAGES',proof_stages=stages)"""),
    ("    if req.get('operation') == 'world_equivalent':",
     """    if req.get('operation') in ('world_fixed_partition', 'world_fixed_partition_baked'):
        from .fixed_pose_partition import same_partition
        match=same_partition(a_shape,b_shape,float(req['tolerance']),report,
                             baked=req['operation']=='world_fixed_partition_baked')
        response=dict(ok=True,match=bool(match),proof_stages=proof_stages)
    elif req.get('operation') == 'world_equivalent':"""),
    ('process_args=None, registered_reexport=False):',
     'process_args=None, registered_reexport=False, repeated_cells=False):'),
    ("'operation':'registered_rigid' if registered_reexport else 'rigid',",
     "'operation':'repeated_cells' if repeated_cells else ('registered_rigid' if registered_reexport else 'rigid'),"),
    ("    elif req.get('operation') == 'common':",
     """    elif req.get('operation') == 'repeated_cells':
        from .shared_cells import same_material_cells
        match=bool(same_material_cells(a_shape,b_shape,float(req['tolerance'])))
        response=dict(ok=True,match=match,
                      rotation=[[1,0,0],[0,1,0],[0,0,1]] if match else None,
                      translation=[0,0,0] if match else None)
    elif req.get('operation') == 'common':""")]
for old,new in changes:
    assert s.count(old)==1
    s=s.replace(old,new)
old="    elif req.get('operation') == 'world_reexport':"
assert s.count(old)==1
s=s.replace(old,"""    elif req.get('operation') in ('world_reexport','world_family_reexport','world_family_boundary'):
        if req['operation'] in ('world_family_reexport','world_family_boundary'):
            def inventory(text):
                try:
                    with Path(result_path).with_name('faces.txt').open('a',encoding='utf-8') as f:
                        print(text,file=f)
                except OSError:
                    pass
            report.inventory = inventory""")
anchor="        if not matched and bool(req.get('allow_solid_set_proof',False)) and not original_invalid:"
assert s.count(anchor)==1
s=s.replace(anchor,"""        if req['operation']=='world_family_boundary' and not matched and not original_invalid:
            from .original_boundary import equivalent as original_boundary_equivalent
            matched=original_boundary_equivalent(a_shape,b_shape,proof_tolerance,progress=report)
"""+anchor)
anchor="            if proof_stages_out is not None:"
assert s.count(anchor)==1
s=s.replace(anchor,"""            failure = sys.exc_info()[1]
            if isinstance(failure,NativeGeometryFailure):
                failure.proof_stages = stages
            if operation in ('world_family_reexport','world_family_boundary') and trace._path is not None:
                try:
                    txt=root/'faces.txt'
                    with (trace._path.parent/'DIAGNOSTYKA_SCIAN.txt').open('a',encoding='utf-8') as f:
                        print(f'\\n{a.path} / {b.path}',file=f)
                        if txt.exists():
                            print(txt.read_text(encoding='utf-8'),file=f)
                        else:
                            print('Weryfikacja nie dotarła do porównania poszczególnych ścian.',file=f)
                        if failure is not None:
                            print(f'Przerwano próbę B-Rep: {failure}',file=f)
                except OSError:
                    pass
"""+anchor)
old="response = dict(ok=True, match=matched, proof_stages=proof_stages)"
assert s.count(old)==1
s=s.replace(old,"""inventory_unresolved = getattr(report,'inventory_unresolved',False)
        different_in_place = False
        if req['operation']=='world_family_reexport' and not original_invalid and inventory_unresolved and not matched:
            from .original_boundary import separated_vertex
            try:
                witness = separated_vertex(a_shape,b_shape,proof_tolerance)
            except (ValueError, RuntimeError, ArithmeticError):
                witness = None
            if witness is not None:
                side, index, gap, limit = witness
                detail = f'boundary_separation_proven {side}[{index}] gap_mm={gap:.9g} limit_mm={limit:.9g}'
                report(detail)
                report.inventory(detail)
                different_in_place = True
        response = dict(ok=True, match=matched, proof_stages=proof_stages,
                        inventory_unresolved=inventory_unresolved,different_in_place=different_in_place)""")
anchor="        return data['match']"
idx=s.index(anchor,s.index('def guarded_world_reexport('))
s=s[:idx]+"""        if operation=='world_family_reexport' and not data['match'] and data.get('inventory_unresolved') and data.get('different_in_place') is not True:
            failure=NativeGeometryFailure('Nie potwierdzono rodziny po pełnym przeglądzie ścian')
            failure.proof_stages=(*stages,'family_inventory_unresolved')
            raise failure
"""+s[idx:]
compile(s,str(native),'exec')
native.write_text(s)

print('REPEATED_FIXED_WORLD_RECOVERY_PASS')
