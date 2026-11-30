"""Recover one repeated world witness before marking its occurrences unknown."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'dsac29/compare.py';s=p.read_text()
a="    trace.mark('signature_cache','END',definitions_a=len(set(group_a)),definitions_b=len(set(group_b)))"
assert s.count(a)==1
s=s.replace(a,a+'''
    from .repeated_world_recovery import RepeatedWorldRecovery
    repeated_world_recovery=RepeatedWorldRecovery(a,b,group_a,group_b,tolerance,geometry_context)''')
start=s.index('                    except NativeGeometryFailure as exc:',s.index("trace.mark('world_matching_pair','BEGIN'"))
end=s.index('                    except Exception as exc:',start)
old=s[start:end]
body=old.split('\n',1)[1]
new='''                    except NativeGeometryFailure as exc:
                        recovered=repeated_world_recovery.recover(i,j,exc,progress)
                        if recovered is True:
                            same=True
                        else:
'''+''.join('    '+l+'\n' for l in body.splitlines())
s=s[:start]+new+s[end:]
s=s.replace("if world_probe_failures[family]>=2:",
            "if world_probe_failures[family]>=2 or (i,j) in repeated_world_recovery.exhausted_pairs:")
# Allow one independent copy after the first expensive proof failed.
# Keep the existing per-pose guard once that bounded alternative is consumed.
anchor="for aa,bb in world_probe_pairs.get((gs,gt),()))):"
assert s.count(anchor)==1
s=s.replace(anchor,"""for aa,bb in world_probe_pairs.get((gs,gt),()))
                      and not (retry_pair := repeated_world_recovery.alternative(
                          i,j,world_probe_pairs[(gs,gt)]))):""")
anchor="                gs, gt = group_a[i], group_b[j]"
assert s.count(anchor)==1
s=s.replace(anchor,anchor+"\n                retry_pair = None")
anchor="                        if representations.differs(s,b[j],gs,gt):"
assert s.count(anchor)==1
s=s.replace(anchor,"""                        if retry_pair == (i,j):
                            same=repeated_world_recovery.verify_alternative(i,j,progress)
                        elif representations.differs(s,b[j],gs,gt):""")
anchor="    if progress:progress('Etap 1/3: sprawdzanie identycznych brył w tym samym miejscu')"
assert s.count(anchor)==1
s=s.replace(anchor,"""    if progress:
        position='po wyrównaniu' if registered_frame else 'w oryginalnym położeniu'
        progress(f'Etap 1/3: sprawdzanie {position} w dwóch przebiegach doboru par')""")
anchor="""    for names_equal in (True, False):
        for i, s in enumerate(a):
            if i not in free_a: continue
            if cancelled and cancelled(): raise Cancelled('Przerwano analizę')
            nearby=list(_nearby(cells,lookup_a[i],lookup_radius))
            if registered_lookup:nearby.extend(_nearby(mass_cells,s,lookup_radius))
"""
assert s.count(anchor)==1
s=s.replace(anchor,"""    empty_neighborhoods=set()
    total_positions=2*len(a)
    for name_pass,names_equal in enumerate((True,False)):
        for i,s in enumerate(a):
            if cancelled and cancelled():raise Cancelled('Przerwano analizę')
            if i in free_a and i not in empty_neighborhoods:
                nearby=list(_nearby(cells,lookup_a[i],lookup_radius))
                if registered_lookup:nearby.extend(_nearby(mass_cells,s,lookup_radius))
                if not nearby:empty_neighborhoods.add(i)
            else:
                nearby=()
""")
anchor="""            if progress and (i+1)%25 == 0:
                progress(f'Etap zgodności: {i+1}/{len(a)}; B-Rep: {checks}; pamięć: {memo_hits}; {perf_counter()-started:.1f}s')"""
assert s.count(anchor)==1
s=s.replace(anchor,"""            completed=name_pass*len(a)+i+1
            if progress and (completed%25==0 or completed==total_positions):
                progress(f'Etap zgodności: {completed}/{total_positions}; B-Rep: {checks}; pamięć: {memo_hits}; {perf_counter()-started:.1f}s')""")
# Record the full face inventory in the native session of the first mixed
# representative. Keep the normal verification chain and all its proofs.
old="""                            same=trace.brep_call('mixed_export_boundary',i,j,
                                bounded_reexport,s,b[j],tolerance)"""
assert s.count(old)==1
s=s.replace(old,"""                            if repeated_world_recovery.first_inventory(i,j):
                                same=trace.brep_call('mixed_export_boundary',i,j,guarded_world_reexport,
                                    s,b[j],tolerance,timeout_s=120.,operation='world_family_reexport',
                                    allow_solid_set_proof=True)
                            else:
                                same=trace.brep_call('mixed_export_boundary',i,j,
                                    bounded_reexport,s,b[j],tolerance)""")

# In an unregistered large assembly, Common on coincident copies can time
# out before the oriented boundary verifier ever sees the pair.
old = """                            same=trace.brep_call(
                                'equivalent_world_isolated' if max(len(a),len(b))>=80 else 'equivalent_world',
                                i,j,(bounded_world if max(len(a),len(b))>=80 else equivalent_world),
                                s,b[j],tolerance)"""
assert s.count(old) == 1
s=s.replace(old,"""                            isolated = max(len(a),len(b)) >= 80
                            same = False
                            if isolated and repeated_world_recovery.first_inventory(i,j):
                                try:
                                    same = trace.brep_call('repeated_stationary_boundary',i,j,guarded_world_reexport,
                                        s,b[j],tolerance,operation='world_family_boundary',timeout_s=60.)
                                except NativeGeometryFailure as exc:
                                    trace.mark('repeated_stationary_boundary','INCONCLUSIVE',a_id=i,b_id=j,error=str(exc))
                            if not same:
                                same=trace.brep_call('equivalent_world_isolated' if isolated else 'equivalent_world',
                                    i,j,bounded_world if isolated else equivalent_world,s,b[j],tolerance)""")

old = 'test {checks}; ograniczenie 25 s na pojedynczą próbę.'
assert s.count(old) == 1
s=s.replace(old, 'test {checks}.')
compile(s,str(p),'exec');p.write_text(s)
print('REPEATED_FIXED_WORLD_RECOVERY_PASS')

native=p.with_name('native_guard.py')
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
