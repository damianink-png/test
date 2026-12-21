"""Crash-contained OCCT rigid equality for large assemblies.

The parent NEVER turns native crashes, timeouts or malformed replies into SAME.
Each request has independent B-Rep inputs, a deadline and a validated reply.
An isolated child may handle successive proofs in a bounded session. A crash
cannot terminate the coordinator and an incomplete reply is never a proof.
"""
from __future__ import annotations
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
from . import native_session


_negative_saved=0

class NativeGeometryFailure(RuntimeError):
    """The pair has no valid proof. The caller must not infer a verdict."""


def _preserve_failure(root,operation):
    if os.getenv('DSCOMPARE_SAVE_FAILED_BREP','0')!='1':return
    try:
        import shutil
        from . import trace_r22 as trace
        if trace._path is None:return
        destination=trace._path.parent/'FAILED_BREP'/operation
        destination.mkdir(parents=True,exist_ok=True)
        # Stop after the first failure of each operation; preserve exact bytes.
        if (destination/'request.json').exists():return
        for file in Path(root).iterdir():
            if file.is_file():shutil.copy2(file,destination/file.name)
    except OSError:pass



_active_capture_counter=0
_active_capture_lock=__import__('threading').Lock()

def _capture_active_world(root,a,b,tolerance):
    """Durably keep the last two world-proof requests for native crash analysis.

    Uses locked two-slot updates and already-serialized B-Rep bytes. This is
    evidence only; never returns a geometry verdict.
    """
    if os.getenv('DSCOMPARE_CAPTURE_ACTIVE_BREP','0')!='1':return
    from . import trace_r22 as trace
    if trace._path is None:return
    import shutil
    global _active_capture_counter
    # Keep both B-Rep files and their metadata as one synchronized snapshot.
    # Without this lock another thread could overwrite a slot midway and
    # leave a mismatched A/B pair in the crash evidence.
    with _active_capture_lock:
        _active_capture_counter += 1
        count = _active_capture_counter
        slot = count % 2
        destination = trace._path.parent / 'FAILED_BREP' / 'active_world'
        try:
            destination.mkdir(parents=True, exist_ok=True)
            # Keep the existing two-slot evidence format for CI readers.
            # Remove the completion marker before overwriting either input.
            marker = destination / f'slot{slot}.complete'
            marker.unlink(missing_ok=True)
            for name in ('A', 'B'):
                temporary = destination / f'.slot{slot}_{name}_{count}.partial'
                try:
                    shutil.copyfile(Path(root) / (name + '.brep'), temporary)
                    os.replace(temporary, destination / f'slot{slot}_{name}.brep')
                finally:
                    temporary.unlink(missing_ok=True)
            metadata = {'sequence': count, 'slot': slot,
                        'a_path': str(a.path), 'b_path': str(b.path),
                        'tolerance_mm': float(tolerance)}
            temporary = destination / f'.current_{count}.partial'
            try:
                temporary.write_text(json.dumps(metadata, ensure_ascii=False), encoding='utf-8')
                os.replace(temporary, destination / 'current.json')
            finally:
                temporary.unlink(missing_ok=True)
            marker.write_text(str(count), encoding='ascii')
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            trace.mark('native_world_capture', 'ERROR', reason=str(exc), sequence=count)

def _load_brep(path):
    from .brep_transport import read_brep
    return read_brep(path)


def _worker_unchecked(request_path, result_path, *, initialize_trace=True):
    """Dedicated EXE dispatch mode; no Qt and no export files are loaded."""
    req = json.loads(Path(request_path).read_text(encoding='utf-8'))
    from . import trace_r22 as trace
    if initialize_trace:
        trace.setup(Path(result_path).parent)
    from .geometry import describe, equivalent_rigid
    if req.get('operation') == 'common_exclusion':
        from .common_exclusion import worker as exclude_worker
        return exclude_worker(req,result_path)
    if req.get('operation') == 'material_regions':
        from .material_guard import worker as material_worker
        try:
            return material_worker(req,result_path)
        except Exception as exc:
            # An unproven repair is not a PyInstaller fatal exception.
            # Never turn failed B-Rep proof into a positive material result.
            from .brep_safety import UnprovenRepair
            error_code=('INVALID_BREP_AFTER_REPAIR' if isinstance(exc,UnprovenRepair)
                        else 'MATERIAL_BOOLEAN_UNVERIFIED')
            response=dict(ok=False,error_code=error_code,
                          error=f'{type(exc).__name__}: {exc}')
            try:
                target=Path(result_path)
                temporary=target.with_suffix('.partial')
                temporary.write_text(json.dumps(response,ensure_ascii=False),encoding='utf-8')
                temporary.replace(target)
            except OSError:
                pass
            sys.stderr.write(error_code+': '+response['error']+'\n')
            sys.stderr.flush()
            # Avoid unsafe OCCT/PyInstaller teardown after invalid topology.
            # The parent treats exit 70 as an incomplete proof.
            os._exit(70)
    if req.get('operation') in ('registration_face_features','registration_face_proofs'):
        from .surface_registration import native_worker
        return native_worker(req,result_path)
    if req.get('operation') == 'world_session':
        from .native_session import serve
        return serve(req['directory'])
    proof_stages=[]
    def report(phase):
        if len(proof_stages)<128 and (not proof_stages or proof_stages[-1]!=phase):
            proof_stages.append(phase)
        stages_path=Path(result_path).with_suffix('.stages.json')
        pending=stages_path.with_suffix('.tmp')
        pending.write_text(json.dumps(proof_stages),encoding='utf-8')
        pending.replace(stages_path)
        Path(result_path).with_suffix('.phase').write_text(phase,encoding='utf-8')
    report('load_brep')
    a_shape = _load_brep(req['a'])
    b_shape = _load_brep(req['b'])
    if req.get('operation') in ('world_fixed_partition', 'world_fixed_partition_baked'):
        from .fixed_pose_partition import same_partition
        match=same_partition(a_shape,b_shape,float(req['tolerance']),report,
                             baked=req['operation']=='world_fixed_partition_baked')
        response=dict(ok=True,match=bool(match),proof_stages=proof_stages)
    elif req.get('operation') == 'world_equivalent':
        # Preserve the original exact world B-Rep algorithm and tolerance.
        # The ONLY change is native process isolation and a bounded timeout.
        report('describe_original_world_pair')
        left=describe(a_shape,'A','native-guard/world-A')
        right=describe(b_shape,'B','native-guard/world-B')
        from .geometry import equivalent_world
        report('original_equivalent_world')
        response=dict(ok=True,match=bool(equivalent_world(
            left,right,float(req['tolerance']))))
    elif req.get('operation') in ('world_reexport','world_family_reexport','world_family_boundary'):
        if req['operation'] in ('world_family_reexport','world_family_boundary'):
            def inventory(text):
                try:
                    with Path(result_path).with_name('faces.txt').open('a',encoding='utf-8') as f:
                        print(text,file=f)
                except OSError:
                    pass
            report.inventory = inventory
        from .step_reexport_tolerance import reexport_equivalent_world
        from .boundary_descriptor import describe_boundary
        hints=req.get('boundary_properties') or {}
        from .brep_safety import is_valid,validated_copy
        valid_a=is_valid(a_shape)
        valid_b=is_valid(b_shape)
        original_invalid=not valid_a or not valid_b
        proof_tolerance=float(req['tolerance'])
        direct_same=False
        if not valid_a and not valid_b:
            # Serialized full world B-Rep identity is exact, including
            # location, topology, trims and geometric definitions. No
            # bbox, mass or volume heuristic and no tolerance relaxation.
            from .exact_brep_identity import identical_serialized_brep
            if identical_serialized_brep(Path(req['a']),Path(req['b'])):
                report('exact_invalid_world_brep_proven')
                direct_same=True
        if original_invalid and not direct_same:
            # Full original-oriented face AND trimming-wire identity is
            # sufficient for SAME even when a STEP re-export changes formal
            # validity on only one side. Every original surface and trim
            # must still pass; invalidity alone never establishes equality. No volume-only or bbox shortcut.
            # An unproven result falls through to copy-only repair.
            report('direct_invalid_pair_oriented_proof')
            original_a=describe_boundary(a_shape,hints.get('a'))
            original_b=describe_boundary(b_shape,hints.get('b'))
            direct_same=bool(reexport_equivalent_world(
                original_a,original_b,proof_tolerance,
                allow_boolean=False,_original_boundary_only=True,progress=report))
        if direct_same:
            report('direct_invalid_pair_proven')
            matched=True
        else:
            if original_invalid:
                # validated_copy proves original->copy within 0.25t per
                # side; final repaired-to-repaired proof uses 0.50t.
                repair_tolerance=proof_tolerance/2.
                from .brep_safety import UnprovenRepair
                try:
                    report('validate_copy_repair_A')
                    a_shape,_=validated_copy(a_shape,repair_tolerance,max_source_tolerance=proof_tolerance)
                    report('validate_copy_repair_B')
                    b_shape,_=validated_copy(b_shape,repair_tolerance,max_source_tolerance=proof_tolerance)
                except UnprovenRepair as exc:
                    # Fail BEFORE invalid OCCT objects unwind; otherwise
                    # native teardown can consume the entire 90-second cap.
                    # This is an INCOMPLETE proof, never a negative match.
                    error=f'UnprovenRepair: {exc}'
                    report('repair_rejected')
                    try:
                        Path(result_path).write_text(json.dumps(dict(ok=False,error=error)),encoding='utf-8')
                    except OSError:
                        pass  # Native failure remains authoritative even if diagnostic disk I/O fails.
                    sys.stderr.write(error+'\n')
                    sys.stderr.flush()
                    os._exit(70)
                proof_tolerance/=2.
            report('describe_shapes')
            a = describe_boundary(a_shape,None if original_invalid else hints.get('a'))
            b = describe_boundary(b_shape,None if original_invalid else hints.get('b'))
            matched = bool(reexport_equivalent_world(
                a, b, proof_tolerance,
                allow_boolean=(bool(req.get('allow_boolean', False)) and not original_invalid),
                _repair_boundary_only=False,progress=report))
        if req['operation']=='world_family_boundary' and not matched and not original_invalid:
            from .original_boundary import equivalent as original_boundary_equivalent
            matched=original_boundary_equivalent(a_shape,b_shape,proof_tolerance,progress=report)
        if not matched and bool(req.get('allow_solid_set_proof',False)) and not original_invalid:
            # STEP can split faces without changing the solid set. Only
            # validated originals and two empty native differences prove it.
            from .step_reexport_tolerance import _verified_difference_empty
            from OCP.TopExp import TopExp_Explorer
            from OCP.TopAbs import TopAbs_SOLID
            if TopExp_Explorer(a_shape,TopAbs_SOLID).More() and TopExp_Explorer(b_shape,TopAbs_SOLID).More():
                from .same_domain import equivalent as same_domain_equivalent
                try:
                    matched=same_domain_equivalent(a_shape,b_shape,proof_tolerance,progress=report,properties=(a,b))
                except (RuntimeError,ValueError):
                    # Optional normalization failure must retain the original
                    # solid-set proof, never become a positive result.
                    report('same_domain_normalization_unavailable')
                    matched=False
                if matched:
                    report('same_domain_boundary_proven')
                else:
                    from .nurbs_boundary import equivalent as nurbs_boundary_equivalent
                    try:
                        matched=nurbs_boundary_equivalent(a_shape,b_shape,proof_tolerance,progress=report,properties=(a,b))
                    except (RuntimeError,ValueError):
                        report('nurbs_boundary_unavailable')
                        matched=False
                    if matched:
                        report('nurbs_boundary_proven')
                if not matched:
                    report('validated_solid_symmetric_difference')
                    matched=bool(_verified_difference_empty(a_shape,b_shape,proof_tolerance))
                    report('solid_symmetric_difference_proven' if matched else 'solid_symmetric_difference_unproven')
        inventory_unresolved = getattr(report,'inventory_unresolved',False)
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
                        inventory_unresolved=inventory_unresolved,different_in_place=different_in_place)
    elif req.get('operation') == 'repeated_cells':
        from .shared_cells import same_material_cells
        match=bool(same_material_cells(a_shape,b_shape,float(req['tolerance'])))
        response=dict(ok=True,match=match,
                      rotation=[[1,0,0],[0,1,0],[0,0,1]] if match else None,
                      translation=[0,0,0] if match else None)
    elif req.get('operation') == 'common':
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
        from .material_deltas import operate, volume
        report('common_analytic_probe')
        from .analytic_bore_delta import try_added_bore
        analytic=try_added_bore(a_shape,b_shape,float(req['tolerance']))
        if analytic is not None:
            # Strict original-boundary proof and independent subset checks
            # establish A as the true intersection of A and B.
            common=analytic[0]
            report('common_analytic_proven')
        else:
            report('common_operate')
            os.environ['DSCOMPARE_COMMON_FAILFAST_REPLY']=str(result_path)
            try:
                common = operate(BRepAlgoAPI_Common,a_shape,b_shape,float(req['tolerance']))
            except Exception as exc:
                error=f'{type(exc).__name__}: {exc}'
                report('common_rejected')
                try:
                    Path(result_path).write_text(json.dumps(dict(ok=False,error=error)),encoding='utf-8')
                except OSError:
                    pass
                sys.stderr.write(error+'\n')
                sys.stderr.flush()
                os._exit(70)
        report('common_write')
        from .brep_transport import write_brep
        write_brep(common,req['common_shape'])
        report('common_volume')
        common_volume=float(volume(common))
        report('common_done')
        response = dict(ok=True, common_volume=common_volume)
    else:
        a = describe(a_shape, 'A', 'native-guard/A')
        b = describe(b_shape, 'B', 'native-guard/B')
        if req.get('operation') == 'registered_rigid':
            from .registered_rigid import prove_native_placement
            match,r,t=prove_native_placement(a,b,float(req['tolerance']))
            if not match:
                match,r,t=equivalent_rigid(a,b,float(req['tolerance']))
        else:
            match,r,t=equivalent_rigid(a,b,float(req['tolerance']))
        response = dict(ok=True, match=bool(match),
                        rotation=None if r is None else r.tolist(),
                        translation=None if t is None else t.tolist())
    target = Path(result_path)
    tmp = target.with_suffix('.partial')
    tmp.write_text(json.dumps(response),encoding='utf-8')
    tmp.replace(target)
    return 0


def worker(request_path, result_path, *args, **kwargs):
    """Worker entry: publish a durable UNKNOWN result before a forced reset.

    PyInstaller must never open an uncaught Python exception dialog. The
    coordinator sees failure code 70, discards the native session and MUST NOT
    count this as a successful SAME or completed negative comparison.
    """
    try:
        from .boundary_work import descriptor_scope
        with descriptor_scope():
            return _worker_unchecked(request_path, result_path, *args, **kwargs)
    except Exception as exc:
        import traceback
        reply=Path(result_path)
        # The material worker already publishes an explicit fail-closed reply
        # before its real os._exit(70). Do not replace that reply in tests
        # where os._exit is deliberately patched to raise an exception.
        try:
            prior=json.loads(reply.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError, TypeError):
            prior={}
        if isinstance(prior,dict) and prior.get('ok') is False:
            raise
        phase=reply.with_suffix('.phase')
        try:
            stage=phase.read_text(encoding='utf-8') if phase.exists() else 'unknown'
        except (OSError, UnicodeError):
            stage='unavailable'
        try:
            req=json.loads(Path(request_path).read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError, TypeError):
            req={}
        if not isinstance(req,dict):
            req={}
        error=str(exc)
        code=('INVALID_MATERIAL_VOLUME' if 'invalid material volume' in error.lower()
              else 'NATIVE_PROOF_INCOMPLETE')
        payload={'ok':False,'status':'UNVERIFIED','error_code':code,
                 'error':type(exc).__name__+': '+error,
                 'operation':req.get('operation','unknown'),
                 'a':req.get('a'),'b':req.get('b'),
                 'stage':stage,'traceback':traceback.format_exc()[-5000:]}
        try:
            reply.parent.mkdir(parents=True,exist_ok=True)
            partial=reply.with_suffix('.unverified')
            partial.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
            partial.replace(reply)
        except (OSError, TypeError):
            pass
        # Frozen Windows GUI executables may have no stderr. Diagnostics are
        # best-effort; a missing or broken stream must not prevent the reset.
        try:
            if sys.stderr is not None:
                sys.stderr.write(code+': '+payload['error']+'; stage='+stage+'\n')
                sys.stderr.flush()
        except (OSError, ValueError):
            pass
        os._exit(70)


def _run_isolated(request, reply, timeout_s, process_args, session=None):
    """Return exit status and stderr after a complete request, never just a reply file."""
    if session is not None:
        session.execute(request, reply, timeout_s)
        return 0, b''
    argv = process_args or (
        [sys.executable, '--native-brep-compare'] if getattr(sys, 'frozen', False)
        else [sys.executable, '-m', 'dsac29.native_guard'])
    result = subprocess.run([*argv, str(request), str(reply)], timeout=timeout_s,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
    return result.returncode, result.stderr or b''


def _read_reply(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Nieprawidłowa odpowiedź procesu B-Rep')
    return data


def _failure_detail(reply):
    try:
        data = _read_reply(reply)
    except (OSError, ValueError):
        return ''
    if data.get('ok') is not False:
        return ''
    return ' '.join(str(data[key]) for key in ('error_code', 'error') if key in data)[:2000]


def _invalid_proof(session, root, operation):
    # The mailbox can be complete even if its payload is corrupt. Discard the
    # child as well, so the next pair always starts from a known clean state.
    if session is not None:
        session.close(preserve_to=root)
    _preserve_failure(root, operation)


def guarded_rigid(a, b, tolerance, *, timeout_s=35, process_args=None, registered_reexport=False, repeated_cells=False):
    """Serialized independent B-Rep check with a hard per-call timeout.

    The OCC shape data is passed via binary .brep files, not Python pickles.
    A child can crash without changing the source parts or recording a match.
    """
    import numpy as np
    from . import trace_r22 as trace
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='dscompare_rigid_') as td:
        root=Path(td)
        for name,part in (('A',a),('B',b)):
            from .brep_transport import write_brep
            write_brep(part.shape,root/(name+'.brep'))
        request=root/'request.json'; reply=root/'reply.json'
        request.write_text(json.dumps({'a':str(root/'A.brep'), 'b':str(root/'B.brep'),
                                       'operation':'repeated_cells' if repeated_cells else ('registered_rigid' if registered_reexport else 'rigid'),
                                       'tolerance':float(tolerance)}),encoding='utf-8')
        session = native_session.current() if process_args is None else None
        trace.mark('native_guard','BEGIN',timeout_s=timeout_s)
        try:
            code, stderr = _run_isolated(request, reply, timeout_s, process_args, session)
        except subprocess.TimeoutExpired as exc:
            _preserve_failure(root,'rigid')
            trace.mark('native_guard','TIMEOUT',seconds=round(time.monotonic()-started,2))
            raise NativeGeometryFailure('Przekroczono limit odizolowanego testu B-Rep '+str(timeout_s)+' s; analiza niekompletna') from exc
        except NativeGeometryFailure as exc:
            _preserve_failure(root,'rigid')
            trace.mark('native_guard','INCOMPLETE',seconds=round(time.monotonic()-started,2),error=str(exc))
            detail = _failure_detail(reply)
            if detail:
                raise NativeGeometryFailure(f'{exc}; {detail}') from exc
            raise
        if code != 0 or not reply.exists():
            _invalid_proof(session, root, 'rigid')
            trace.mark('native_guard','CRASH',exit_code=code)
            err = _failure_detail(reply) or stderr[-700:].decode('utf-8',errors='replace')
            raise NativeGeometryFailure(f'Proces B-Rep zakończył się błędem {code}; {err}')
        try:
            data = _read_reply(reply)
            if not isinstance(data.get('match'),bool) or data.get('ok') is not True:
                raise ValueError('Nieprawidłowy wynik child B-Rep')
            r=None if data.get('rotation') is None else np.asarray(data['rotation'],float)
            t=None if data.get('translation') is None else np.asarray(data['translation'],float)
            if data['match'] and (r is None or r.shape!=(3,3) or t is None or t.shape!=(3,) or not np.isfinite(r).all() or not np.isfinite(t).all()):
                raise ValueError('Nieprawidłowa transformacja testu B-Rep')
            if data['match'] and (not np.allclose(r.T@r,np.eye(3),rtol=0,atol=1e-9) or abs(np.linalg.det(r)-1.)>1e-9):
                raise ValueError('Transformacja B-Rep nie jest właściwym obrotem')
        except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:
            _invalid_proof(session, root, 'rigid')
            raise NativeGeometryFailure('Wynik procesu geometrycznego uszkodzony — brak rozstrzygnięcia') from exc
        trace.mark('native_guard','END',seconds=round(time.monotonic()-started,2),match=data['match'])
        return data['match'],r,t


if __name__ == '__main__':
    if len(sys.argv)!=3:raise SystemExit(2)
    raise SystemExit(worker(sys.argv[1],sys.argv[2]))


def guarded_common(shape_a, shape_b, tolerance, *, timeout_s=90, process_args=None):
    """Boolean Common in an isolated native process; return validated B-Rep shape.

    Any failed or slow native operation aborts the comparison. Returning zero
    intersection when a worker crashed would conceal real material changes.
    """
    from . import trace_r22 as trace
    with tempfile.TemporaryDirectory(prefix='dscompare_common_') as td:
        root=Path(td)
        for name,shape in (('A',shape_a),('B',shape_b)):
            from .brep_transport import write_brep
            write_brep(shape,root/(name+'.brep'))
        common=root/'common.brep'
        req=root/'request.json'; reply=root/'reply.json'
        req.write_text(json.dumps(dict(operation='common',a=str(root/'A.brep'),
            b=str(root/'B.brep'),common_shape=str(common),tolerance=float(tolerance))),encoding='utf-8')
        trace.mark('native_common','BEGIN',timeout_s=timeout_s)
        try:
            # Common retries explicitly require a fresh OCCT process.
            code, stderr = _run_isolated(req, reply, timeout_s, process_args)
        except subprocess.TimeoutExpired as exc:
            _preserve_failure(root,'common')
            trace.mark('native_common','TIMEOUT',timeout_s=timeout_s)
            raise NativeGeometryFailure('Timeout odizolowanej operacji Common — wynik rewizji niekompletny') from exc
        if code != 0 or not reply.exists() or not common.exists():
            _preserve_failure(root,'common')
            trace.mark('native_common','CRASH',exit_code=code)
            error = _failure_detail(reply) or stderr[-2000:].decode('utf-8', errors='replace')
            raise NativeGeometryFailure(f'Odizolowany OCC Common zakończył się błędem {code} {error}')
        try:
            data = _read_reply(reply)
            if data.get('ok') is not True or type(data.get('common_volume')) not in (int,float):
                raise ValueError('Nieprawidłowa odpowiedź')
            import math
            if not math.isfinite(data['common_volume']) or data['common_volume']<0:
                raise ValueError('Invalid Common reply volume')
            result=_load_brep(common)
            from .material_deltas import volume
            if abs(volume(result)-float(data['common_volume']))>max(1.e-5,abs(data['common_volume'])*1.e-6):
                raise ValueError('Weryfikacja przekazanego kształtu Common nie powiodła się')
        except (ValueError,OSError,TypeError,OverflowError) as exc:
            _preserve_failure(root,'common')
            raise NativeGeometryFailure('Nie udało się zweryfikować odizolowanego Common') from exc
        trace.mark('native_common','END',common_volume=data['common_volume'],native_operations=_worker_metrics(root))
        return result


def guarded_world_reexport(a, b, tolerance, *, timeout_s=90,
                           allow_boolean=False, process_args=None, allow_solid_set_proof=False, operation='world_reexport', proof_stages_out=None):
    """Subprocess-only B-Rep world equivalence proof for large STEP assemblies.

    A crash/timeout is always INCOMPLETE, never SAME, CHANGED or REMOVED.
    """
    from . import trace_r22 as trace
    if not 0 < float(tolerance) <= 1:
        raise ValueError('Invalid B-Rep tolerance')
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='dscompare_world_') as td:
        root = Path(td)
        for name, part in (('A', a), ('B', b)):
            from .brep_transport import write_brep
            write_brep(part.shape,root/(name+'.brep'))
        request = root / 'request.json'
        reply = root / 'reply.json'
        request.write_text(json.dumps({
            'operation': str(operation),
            'a': str(root / 'A.brep'),
            'b': str(root / 'B.brep'),
            'tolerance': float(tolerance),
            'allow_boolean': bool(allow_boolean),
            'allow_solid_set_proof': bool(allow_solid_set_proof),
            'boundary_properties': {key: {'volume':getattr(part,'volume',None),'area':getattr(part,'area',None)} for key,part in (('a',a),('b',b))},
        }), encoding='utf-8')
        # Save current B-Rep pair BEFORE a possible native access violation.
        _capture_active_world(root,a,b,tolerance)
        session = native_session.current() if process_args is None else None
        trace.mark('native_world', 'BEGIN', timeout_s=timeout_s)
        try:
            code, _ = _run_isolated(request, reply, timeout_s, process_args, session)
        except subprocess.TimeoutExpired as exc:
            _preserve_failure(root,'world')
            trace.mark('native_world', 'TIMEOUT',
                       seconds=round(time.monotonic()-started, 2))
            raise NativeGeometryFailure(
                'Timeout odizolowanej weryfikacji STEP — analiza niekompletna; etap: '+
                (reply.with_suffix('.phase').read_text(encoding='utf-8') if reply.with_suffix('.phase').exists() else 'start procesu')) from exc
        except NativeGeometryFailure as exc:
            _preserve_failure(root,'world')
            phase=reply.with_suffix('.phase')
            detail=phase.read_text(encoding='utf-8') if phase.exists() else 'start procesu'
            # A child can publish a complete negative diagnostic then exit 70.
            # The session completion mailbox is intentionally never written.
            problem = _failure_detail(reply)
            if problem:
                detail += '; ' + problem
            raise NativeGeometryFailure(f'{exc}; etap: {detail}; A: {a.path}; B: {b.path}') from exc
        finally:
            try:
                stages=json.loads(reply.with_suffix('.stages.json').read_text(encoding='utf-8'))
            except (OSError,ValueError):
                stages=[]
            stages=stages if isinstance(stages,list) and all(isinstance(v,str) for v in stages) else []
            failure = sys.exc_info()[1]
            if isinstance(failure,NativeGeometryFailure):
                failure.proof_stages = stages
            if operation in ('world_family_reexport','world_family_boundary') and trace._path is not None:
                try:
                    txt=root/'faces.txt'
                    with (trace._path.parent/'DIAGNOSTYKA_SCIAN.txt').open('a',encoding='utf-8') as f:
                        print(f'\n{a.path} / {b.path}',file=f)
                        if txt.exists():
                            print(txt.read_text(encoding='utf-8'),file=f)
                        else:
                            print('Weryfikacja nie dotarła do porównania poszczególnych ścian.',file=f)
                        if failure is not None:
                            print(f'Przerwano próbę B-Rep: {failure}',file=f)
                except OSError:
                    pass
            if proof_stages_out is not None:
                proof_stages_out.extend(stages)
            trace.mark('native_world','PROOF_STAGES',proof_stages=stages)
        if code != 0 or not reply.exists():
            _invalid_proof(session, root, 'world')
            trace.mark('native_world', 'CRASH', exit_code=code)
            detail = _failure_detail(reply)
            raise NativeGeometryFailure(
                'Niekompletna weryfikacja STEP: '+str(code)+
                (('; '+detail) if detail else ' (native crash without proof)'))
        try:
            data = _read_reply(reply)
            if data.get('ok') is not True or type(data.get('match')) is not bool:
                raise ValueError('Invalid world equality response')
        except (ValueError, OSError, TypeError) as exc:
            _invalid_proof(session, root, 'world')
            raise NativeGeometryFailure(
                'Nieprawidłowy wynik weryfikacji STEP — analiza niekompletna') from exc
        phase=reply.with_suffix('.phase')
        try:last_phase=phase.read_text(encoding='utf-8') if phase.exists() else 'unknown'
        except (OSError,UnicodeError):last_phase='unavailable'
        trace.mark('native_world', 'END', match=data['match'],phase=last_phase,proof_stages=data.get('proof_stages',[]),
                   seconds=round(time.monotonic()-started, 3))
        global _negative_saved
        if not data['match'] and os.getenv('DSCOMPARE_SAVE_FAILED_BREP','0')=='1' and _negative_saved<20:
            _negative_saved+=1
            _preserve_failure(root,f'world_negative_{_negative_saved:02d}')
        if operation=='world_family_reexport' and not data['match'] and data.get('inventory_unresolved') and data.get('different_in_place') is not True:
            failure=NativeGeometryFailure('Nie potwierdzono rodziny po pełnym przeglądzie ścian')
            failure.proof_stages=(*stages,'family_inventory_unresolved')
            raise failure
        return data['match']

def guarded_world_equivalent(a,b,tolerance,**kwargs):
    # Identical algorithm as former in-process equivalent_world, now isolated.
    return guarded_world_reexport(a,b,tolerance,operation='world_equivalent',**kwargs)


def guarded_registered_world(a,b,tolerance,**kwargs):
    # Explicit opt-in for registration/verified-frame solid-set checks.
    return guarded_world_reexport(a,b,tolerance,allow_solid_set_proof=True,**kwargs)

def _worker_metrics(root):
    try:
        entries=[json.loads(line) for line in (Path(root)/'_ETAPY_DIAGNOSTYKA.jsonl').read_text(encoding='utf8').splitlines()]
        return [entry for entry in entries if str(entry.get('stage','')).startswith('occt_') or entry.get('stage')=='brep_repair']
    except (OSError,ValueError):return []
