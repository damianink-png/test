from __future__ import annotations
import argparse,sys,traceback
from time import perf_counter
from math import ceil, isfinite
from pathlib import Path
from .import_cache import load_step_persistent as load_step
from .compare import compare, ShiftDetected
from .report import produce
from . import trace_r22 as trace


def confirm_original_after_failed_search(alignment_approval,reason,progress=None,search_diagnostics=None):
    """Never silently undo a suspected shift after an explicit failed search.

    The caller may continue in original coordinates ONLY on a new, explicit
    'original' decision. 'search' is not offered again for the same failure.
    """
    reason=str(reason or 'Brak dowodow B-Rep dla przesuniecia.')
    if progress:
        progress('UWAGA: nie potwierdzono przesuniecia. Nie uruchamiam automatycznie porownania bez wyrownania.')
    if alignment_approval is None:
        raise InterruptedError('Nie potwierdzono przesuniecia: '+reason)
    question={'status':'unresolved','search_failed':True,'reason':reason}
    if search_diagnostics is not None:question['search_diagnostics']=search_diagnostics
    decision=alignment_approval(question)
    if decision!='original':
        raise InterruptedError('Przerwano: przesuniecie niepotwierdzone, nie wybrano oryginalnego polozenia.')
    if progress:progress('Uzytkownik swiadomie wybral porownanie w oryginalnym polozeniu.')
    return 'original'


def _continue_strong_incomplete_frame(a,b,tolerance,state,proposal,progress=None,cancelled=None):
    """Run one extended search automatically before asking about the frame.

    Search is automatic regardless of assembly size or initial proof count.
    Applying an uncertain frame still requires the existing approval policy.
    """
    if proposal is None or proposal.get('status')!='unresolved':
        return proposal
    if state.expanded:
        return {**proposal,'search_failed':True}
    if progress:
        progress('Wyrównanie: automatycznie uruchamiam dokładniejsze wyszukiwanie. '
                 'Zachowuję ukończone wyniki i sprawdzam dodatkowe hipotezy.')
    from .registration_search import continue_registration
    result=continue_registration(a,b,tolerance,state,progress,cancelled)
    if result.get('status')=='unresolved':
        # Expanded once; do not show a "search harder" button that can no
        # longer run, or imply that returning the same vector is new proof.
        result['search_failed']=True
        result['reason']=(str(result.get('reason','Nie potwierdzono wyrównania.'))+
                          ' Rozszerzone wyszukiwanie zostało już wykonane.')
    return result


def _use_confirmed_frame(parts,proposal,relocate):
    """Only an actually changed world frame requires a B-Rep relocation."""
    if proposal.get('status')=='already_aligned':
        return parts
    import numpy as np
    rotation=np.asarray(proposal.get('rotation_B_to_A',np.eye(3)),dtype=float)
    translation=np.asarray(proposal.get('translation_B_to_A_mm',[0,0,0]),dtype=float)
    from .cad_registration import _preserve_native_definition_evidence
    return [_preserve_native_definition_evidence(part,relocate(part,rotation,translation))
            for part in parts]


def _reused_world_pairs(existing,stage1_records,proposal):
    """Carry only already-proven SAME stage-1 pairs into original-frame pass.

    Never use face-only votes and NEVER carry these pairs to a shifted pose.
    """
    saved=list(existing)
    if proposal.get('status')=='already_aligned':
        saved.extend((r.a_index,r.b_index) for r in stage1_records
                     if r.status in ('SAME','RENAMED')
                     and r.a_index is not None and r.b_index is not None)
    return sorted(set(map(tuple,saved)))


def process(a_path,b_path,output,tolerance=0.01,density=7850.,step=True,progress=print,cancelled=None,colors=None,diff_step=True,preview3d=False,align=False,direct_scene=False,manual_review=None,revision_style=False,old_alpha=0.4,thumbnails=False,max_solids=20000,full_bom=True,bom_fast=False,bom_csv=True,auto_align=False,alignment_approval=None,force_unrelated=False,material_approval=None,automatic_alignment=False):
    # Both the desktop UI and CLI use this entrypoint. Reject NaN/Inf and
    # impossible settings before importing any CAD or touching output files.
    if not isfinite(float(tolerance)) or float(tolerance)<=0:
        raise ValueError('Tolerancja STEP musi być dodatnia i skończona')
    if not isfinite(float(density)) or not 0<float(density)<=25000:
        raise ValueError('Gęstość musi mieścić się w zakresie (0, 25000] kg/m³')
    if not isfinite(float(old_alpha)) or not 0<=float(old_alpha)<=1:
        raise ValueError('Przezroczystość musi mieścić się w zakresie 0–1')
    if not isinstance(max_solids,int) or isinstance(max_solids,bool) or not 1<=max_solids<=50000:
        raise ValueError('Limit brył musi wynosić od 1 do 50000')
    from .palette import semantic_overrides
    colors=semantic_overrides(colors)
    ts=perf_counter()
    trace.mark('fingerprints','BEGIN')
    from .manual_pairs import fingerprint
    # One validated full-file digest per distinct STEP input. Share with the
    # serial import cache; never trust merely path/size/mtime as identity.
    source_stats={};fingerprints={};memo={}
    for role,raw in (('A',a_path),('B',b_path)):
        src=Path(raw);before=src.stat()
        stat_key=(str(src.resolve()),before.st_size,before.st_mtime_ns)
        digest=memo.get(stat_key)
        if digest is None:
            digest=fingerprint(src)
        after=src.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            raise RuntimeError('Plik STEP został zmieniony w trakcie obliczania SHA-256: '+src.name)
        source_stats[role]=(after.st_size,after.st_mtime_ns)
        fingerprints[role]=digest
        memo[stat_key]=digest
    trace.mark('fingerprints','END',same_sha256=fingerprints['A']==fingerprints['B'])
    trace.mark('import','BEGIN')
    if manual_review and manual_review['fingerprints']!=fingerprints:raise ValueError('Pliki źródłowe zmieniły się od analizy; pary ręczne nie zostały zastosowane')
    import_stats={"A":{},"B":{}}
    identical_sources=(fingerprints['A']==fingerprints['B'] and not manual_review)
    import_mode='sekwencyjny'
    import_parallel_wall_s=None
    import_parallel_worker_s=None
    ta=perf_counter()
    a=b=None
    if not identical_sources:
        from .parallel_import import should_parallel, load_pair
        # Parallel import for moderate files, sequential for large models.
        combined_size=Path(a_path).stat().st_size+Path(b_path).stat().st_size
        parallel,reason=should_parallel(a_path,b_path)
        if combined_size>75_000_000:
            parallel,reason=False,'duże STEP: import sekwencyjny chroni pamięć'
        if parallel:
            try:
                a,b,import_stats,import_parallel_worker_s,import_parallel_wall_s=load_pair(
                    a_path,b_path,output,max_solids=max_solids,progress=progress,cancelled=cancelled,
                    source_proofs={role:{"sha256":fingerprints[role],"stat":source_stats[role]} for role in ("A","B")})
                import_mode='rownolegly_dwa_procesy'
                import_a_s=import_parallel_worker_s['A']
                import_b_s=import_parallel_worker_s['B']
            except (InterruptedError,TimeoutError):
                raise
            except Exception as exc:
                if progress:progress('Import równoległy niedostępny ('+str(exc)[:250]+'). Ponawiam bezpiecznie sekwencyjnie.')
                import_stats={"A":{},"B":{}}
                a=b=None
                import_mode='sekwencyjny_fallback'
        elif progress:
            progress('Import standardowy: '+reason)
    if a is None:
        if progress:progress('Wczytywanie starszej wersji modelu…')
        a=load_step(a_path,progress=progress,diagnostics=import_stats["A"],max_solids=max_solids,
                    precomputed_sha256=fingerprints['A'],source_stat=source_stats['A'],partial_mass=True)
        import_a_s=perf_counter()-ta
        if progress:progress(f'Wczytywanie A: {import_a_s:.1f} s; brył: {len(a)}')
        tb=perf_counter()
        if identical_sources:
            b=a
            import_stats['B']=dict(import_stats['A'])
            if progress:progress('R11: identyczna zawartość STEP (SHA-256). Import B i B-Rep pominięte bez utraty pewności.')
        else:
            if progress:progress('Wczytywanie nowszej wersji modelu…')
            b=load_step(b_path,progress=progress,diagnostics=import_stats["B"],max_solids=max_solids,
                        precomputed_sha256=fingerprints['B'],source_stat=source_stats['B'],partial_mass=True)
        import_b_s=perf_counter()-tb
        if progress:progress(f'Wczytywanie B: {import_b_s:.1f} s; brył: {len(b)}')
    # Read at most 128 KiB of FILE_SCHEMA header: AP203, AP214 and AP242
    # metadata helps diagnose ZW3D re-exports without re-importing STEP.
    from .step_diagnostics import schema_header
    for role,source in (('A',a_path),('B',b_path)):
        import_stats[role].update(schema_header(source))
    schema_a=import_stats['A'].get('application_protocol','unknown')
    schema_b=import_stats['B'].get('application_protocol','unknown')
    if progress:
        progress(f'Format STEP: A={schema_a}, B={schema_b}; bryły A={len(a)}, B={len(b)}.')
        if schema_a!=schema_b and 'unknown' not in (schema_a,schema_b):
            progress('Uwaga: porównywane pliki mają różne schematy STEP; '
                     'porównuję geometrię, a nie nazwy lub sam format.')
        if len(a)!=len(b):
            progress('Uwaga: zaimportowano różną liczbę brył SOLID; '
                     'sprawdzam, czy eksporter podzielił część na dodatkowe bryły.')
    trace.mark('import','END',solids_a=len(a),solids_b=len(b),
               step_ap_a=schema_a,step_ap_b=schema_b)
    alignment={'requested':bool(align or auto_align),'enabled':False}
    alignment_started=perf_counter()
    (Path(output)/'OSTRZEZENIA.txt').unlink(missing_ok=True)
    # R14: Never register the whole assembly before examining stage-1 matches.
    # Treat legacy --align and GUI auto-align as the same deferred workflow.
    should_align=bool(align or auto_align) and not identical_sources and not manual_review
    alignment_s=perf_counter()-alignment_started
    from .geometry_registry import GeometryRegistry
    geometry_context=GeometryRegistry()
    tc=perf_counter()
    deferred_s=0.0
    final_comparison_s=0.0
    trace.mark('signatures','BEGIN',solids_a=len(a),solids_b=len(b))
    related_warning=None
    if not identical_sources and not manual_review:
        from .similarity_gate import check_related,ModelsUnrelated
        try:
            check_related(a,b)
        except ModelsUnrelated as exc:
            if force_unrelated:
                if progress:progress('UWAGA: '+str(exc)+' Kontynuuję na życzenie użytkownika.')
            elif should_align:
                # Strict integrated signatures are only a heuristic. Let the
                # bounded CAD registration seek native evidence before asking
                # whether a heavily revised pair is unrelated.
                related_warning=str(exc)
                if progress:progress('Wstępne sygnatury różnią się; sprawdzam wspólny układ CAD przed oceną zgodności modeli.')
            elif alignment_approval is not None:
                choice=alignment_approval({'status':'unrelated','unrelated':True,'reason':str(exc)})
                if choice!='original':
                    raise InterruptedError('Anulowano porównanie prawdopodobnie niezwiązanych modeli.')
                if progress:progress('Kontynuuję porównanie mimo ostrzeżenia o różnej geometrii.')
            else:
                raise

    trace.mark('signatures','END')
    from .registration_search import RegistrationSearch
    registration_search=RegistrationSearch()
    from .fingerprint_priority import FingerprintPriority
    # A single comparison-local cache feeds native world pairing, unique
    # alignment witnesses and bent-material Common candidate ordering.
    registration_search._dscompare_fingerprint_priority=FingerprintPriority.shared(geometry_context)
    registration_search.diagnostic_path=Path(output)/'WYROWNANIE_DIAGNOSTYKA.json'
    def inspect_stage1(matched,free_a,free_b):
        if not should_align:return None
        from .deferred_alignment import propose_from_stage1
        with trace.phase('translation_candidates',matched=len(matched),remaining_a=len(free_a),remaining_b=len(free_b)):
            from .native_guard import NativeGeometryFailure
            try:
                proposal=propose_from_stage1(a,b,matched,free_a,free_b,tolerance,progress,cancelled,search_state=registration_search)
                registration_search.checkpoint(proposal)
                if proposal is None and getattr(registration_search,'surface_diagnostics',{}).get('status')=='already_aligned':
                    # The GUI can finish its comparison in a verified frame,
                    # including independent native checks of unproven bodies.
                    # Standalone stage-1 hooks still decline identity moves.
                    return dict(registration_search.surface_diagnostics)
                if related_warning and proposal is None and not matched:
                    return {'status':'unrelated','unrelated':True,'reason':related_warning+' Nie znaleziono również potwierdzonego wspólnego układu CAD.'}
                return proposal
            except NativeGeometryFailure as exc:
                return {'status':'unresolved','reason':'Automatyczne wyszukiwanie: '+str(exc),
                        'search_diagnostics':registration_search.summary()}

    step_reexport_tol=False
    certified_pairs=[]
    def do_compare(stage_hook=None):
        # A large translated STEP frame can require thousands of independent
        # B-Rep checks after sampled alignment. Recycle the crash-contained
        # OCCT process, NOT its verdicts, across those checks. Each request
        # retains its own input B-Rep and 90s bounded deadline.
        from .native_session import world_session
        registered_frame=bool(alignment.get('applied') or (alignment.get('status')=='already_aligned' and alignment.get('verification_scope')=='surface_anchors_then_full_revision'))
        with world_session(registered_frame or (max(len(a),len(b))>=80 and bool(certified_pairs))):
            return compare(a,b,tolerance,progress=progress,cancelled=cancelled,
                           revision_only=revision_style and not manual_review,
                           exact_serialization=True,geometry_context=geometry_context,
                           stage1_check=stage_hook,step_reexport_tolerance=step_reexport_tol,certified_pairs=certified_pairs,registered_frame=registered_frame)

    proposal=None
    with trace.phase('initial_comparison'):
        try:
            rec=do_compare(inspect_stage1 if should_align else None)
        except ShiftDetected as caught:
            proposal=caught.proposal
            trace.mark('alignment_proposal','FOUND',votes=proposal.get('votes'),translation=proposal.get('translation_B_to_A_mm'))
    if should_align:
        trace.mark('alignment','BEGIN',proposal=bool(proposal))
        if proposal is not None:proposal.setdefault('search_diagnostics',registration_search.summary())
        from .alignment import AlignmentUnavailable,_relocate
        import numpy as np
        shift_start=perf_counter()
        alignment.update(status='original_coordinates',method='stage1_first',
                         reason='Wstępna analiza nie potwierdziła lepszego globalnego przesunięcia.')
        if proposal is None:
            # Stage 1 ruled out expensive registration, not all possible
            # geometric differences; continue the ordinary compare unchanged.
            if registration_search.summary().get('surface_evidence',{}).get('status')=='already_aligned':
                alignment.update(status='already_aligned',applied=False,frame_verified=True,
                                 reason='Zachowane powierzchnie potwierdziły oryginalny układ CAD.')
            elif rec:
                baseline=sum(r.status in ('SAME','RENAMED') for r in rec)
                population=min(len(a),len(b))
                if baseline<max(2,ceil(.20*population)):
                    alignment.update(status='unresolved_no_hypothesis',
                        reason='Nie potwierdzono globalnego przesunięcia; oryginalne współrzędne zachowane. '
                               'Przy mocno zmienionych rewizjach istnieje możliwość niewykrytego przesunięcia.')
                    if progress:progress('UWAGA: '+alignment['reason'])
        else:
            # A partially confirmed native frame should finish ONE extended
            # verification automatically, not demand a redundant "Szukaj
            # dokładniej" click followed by the very same vector.
            proposal=_continue_strong_incomplete_frame(
                a,b,tolerance,registration_search,proposal,progress,cancelled)
            if proposal is not None:
                proposal.setdefault('search_diagnostics',registration_search.summary())
            decision=None
            automatic=False
            if proposal.get('status')=='already_aligned':
                decision='align';automatic=True
                if progress:progress('Zachowane powierzchnie potwierdziły oryginalny układ CAD. Porównuję zmiany detali bez przesuwania modeli.')
            # Automatic relocation is reserved for a LARGE, fully B-Rep
            # confirmed and unambiguous gain over the original CAD frame.
            if proposal.get('status')=='registered':
                votes=int(proposal.get('votes',0))
                original=int(proposal.get('previous_world_matches',0))
                pop=min(len(a),len(b))
                # A small assembly can have only 2 parts. Requiring 8
                # proofs even for 2/2 fully validated matches forced a
                # redundant confirmation prompt despite a unique shift.
                fully_verified_small=(2<=pop<8 and votes==pop and original==0)
                # An explicit approval callback is authoritative for
                # small assemblies, even when every sample matches. Users
                # must still be able to cancel a proposed shift (and avoid
                # publishing comparison results in a refused frame).
                sample_only=proposal.get('verification_scope')=='sample_then_final_compare'
                sample_checked=int(proposal.get('checked_sample_count',0))
                sample_proven=int(proposal.get('verified_sample_count',0))
                sample_safe=(not sample_only or
                    (pop>=80 and sample_checked>=40 and
                     sample_proven>=ceil(.90*sample_checked) and
                     votes>=ceil(.70*pop) and original<=ceil(.15*pop)))
                if (not proposal.get('requires_confirmation',False) and sample_safe
                    and ((fully_verified_small and alignment_approval is None) or
                    (pop>=8 and votes>=max(2*original,original+ceil(.30*pop))
                     and votes>=max(8,ceil(.50*pop))))):
                    decision='align'
                    automatic=True
                    if progress:progress('Jednoznaczne przesunięcie B→A: '+
                        str(proposal.get('translation_B_to_A_mm'))+' mm; '+
                        (f'{votes} dopasowań pozycji, {sample_proven}/{sample_checked} prób B-Rep'
                         if sample_only else f'{votes} potwierdzeń B-Rep')+
                        f' vs {original} bez przesunięcia. Wyrównuję automatycznie. '+
                        ('Końcowe porównanie zweryfikuje resztę.' if sample_only else ''))
            if automatic_alignment and proposal.get('status')=='registered':
                decision='align';automatic=True
                if progress:progress('Potwierdzone przesunięcie: stosuję automatycznie i sprawdzam wynik w końcowym porównaniu.')
            if automatic_alignment and decision is None and proposal.get('status')=='unresolved':
                decision='original'
                automatic=True
                if progress:progress('Nie potwierdzono przesunięcia. Porównuję w oryginalnych współrzędnych.')
            if decision is None:
                if alignment_approval is None:
                    raise RuntimeError('Niepewne przesunięcie wymaga decyzji użytkownika.')
                decision=alignment_approval(proposal)
            if decision=='search' and proposal.get('search_failed'):
                raise InterruptedError('Dokładniejsze wyszukiwanie zakończone; nie zatwierdzono położenia.')
            if decision=='search':
                try:
                    from .registration_search import continue_registration
                    proposal=continue_registration(a,b,tolerance,registration_search,
                                                   progress,cancelled)
                    # The user has already explicitly requested a search.
                    # Strong whole-body evidence can apply directly.
                    # Surface-only evidence still needs concrete approval.
                    if proposal.get('status') in ('registered','already_aligned'):
                        decision=(alignment_approval(proposal) if proposal.get('requires_confirmation') else 'align')
                        if progress and decision=='align':
                            progress('Potwierdzono oryginalny układ CAD; kontynuuję bez przesuwania modeli.' if proposal.get('status')=='already_aligned' else
                                     'Znaleziono potwierdzone wyrównanie B do A; stosuję przesunięcie i kontynuuję analizę.')
                    else:
                        alignment.update(status='search_unresolved_original',applied=False,
                                         reason=str(proposal.get('reason','Nie potwierdzono przesunięcia.')))
                        decision=confirm_original_after_failed_search(
                            alignment_approval,alignment['reason'],progress,search_diagnostics=registration_search.summary())
                except AlignmentUnavailable as exc:
                    # An unsuccessful explicit search must not reopen the
                    # same "search for shift" dialog indefinitely.
                    alignment.update(status='search_failed_original',applied=False,
                                     reason='Nie znaleziono potwierdzonego przesunięcia: '+str(exc))
                    decision=confirm_original_after_failed_search(
                        alignment_approval,alignment['reason'],progress,search_diagnostics=registration_search.summary())
            if decision=='original':
                if automatic:
                    reason=str(proposal.get('reason') or 'Nie potwierdzono przesunięcia.')
                    alignment.update(**{**proposal,'status':'search_unresolved_original','applied':False,
                                        'warning':reason+' Porównano modele w oryginalnych współrzędnych.'})
                elif alignment.get('status') in ('search_failed_original','search_unresolved_original'):
                    alignment.update(applied=False)
                else:
                    alignment.update(**{**proposal,'status':'original_by_user','applied':False,
                                        'reason':'Użytkownik wybrał oryginalne położenie.'})
            elif decision=='align' and proposal.get('status') in ('registered','already_aligned'):
                # Identity frame is not a relocation. Preserve imported
                # TopoDS shapes and the already-completed world B-Rep proofs.
                b=_use_confirmed_frame(b,proposal,_relocate)
                alignment={**proposal,'approved_by_user':not automatic,'applied':proposal.get('status')!='already_aligned'}
                step_reexport_tol=bool(proposal.get('step_reexport_tolerance'))
                certified_pairs=_reused_world_pairs(
                    proposal.get('certified_pairs',[]),
                    registration_search.stage1_records,proposal)
                if proposal.get('status')=='already_aligned' and progress:
                    progress('Wyrównanie: oryginalny układ już potwierdzony; '
                             f'pomijam transformację {len(b)} brył i ponowną weryfikację '
                             f'{len(certified_pairs)} dowodów B-Rep z etapu 1.')
            else:
                raise InterruptedError('Anulowano analizę — modele pozostały niezmienione.')
            # The re-export rescue already proved EVERY CAD face of EVERY
            # occurrence. Avoid a redundant third native B-Rep pass, which can
            # hang on complex copied STEP edges with near-coincident trims.
            proven=proposal.get('full_pair_map') or []
            if alignment.get('applied') and len(proven)==len(a)==len(b):
                from .names import genuine_rename
                from .compare import Record
                rec=[]
                for i,j in proven:
                    name_changed=genuine_rename(a[i],b[j])
                    rec.append(Record(i,j,'SAME',
                        'Potwierdzona zgodność powierzchni CAD po przesunięciu B→A',
                        name_changed=name_changed))
                if progress:progress(f'B-Rep STEP: {len(rec)} brył zgodnych. Wykorzystano zapisane dowody geometryczne bez powtarzania porównania.')
            else:
                # Only one FULL comparison runs. The first pass stopped at stage 1.
                final_started=perf_counter()
                with trace.phase('final_comparison_after_alignment',certified_pairs=len(certified_pairs)):
                    rec=do_compare()
                final_comparison_s+=perf_counter()-final_started
        if alignment.get('applied') and alignment.get('verification_scope')=='sample_then_final_compare':
            # Sampled candidates are never permission to publish unproven
            # changes. Verify a strong majority of the proposed frame in
            # the final, independent CAD comparison before writing STEP.
            final_same=sum(r.status in ('SAME','RENAMED') for r in rec)
            required_final=max(int(alignment.get('verified_sample_count',0)),
                               ceil(.60*float(alignment.get('votes',0))))
            if final_same<required_final:
                raise RuntimeError(f'Przesunięcie niepotwierdzone końcowym B-Rep: '
                                   f'{final_same}/{int(alignment.get("votes",0))} '
                                   f'zgodnych brył; wymagane {required_final}. '
                                   'Nie zapisano STEP.')
            alignment['verification_status']='confirmed_by_final_comparison'
            alignment['final_verified_same']=final_same
            if progress:progress(f'Końcowa kontrola przesunięcia: {final_same} zgodnych brył.')
        trace.mark('alignment','END',applied=bool(alignment.get('applied')),certified_pairs=len(certified_pairs))
        deferred_s=perf_counter()-shift_start
        alignment_s+=max(0.0,deferred_s-final_comparison_s)
    if manual_review:
        from .manual_pairs import apply_pairs
        rec=apply_pairs(a,b,rec,manual_review['pairs'],tolerance)
    if should_align and progress:
        progress('Układ porównania: zastosowano zatwierdzone wyrównanie B → A.' if alignment.get('applied') else
                 'Układ porównania: oryginalne współrzędne; nie zastosowano przesunięcia modeli.')
    precomputed_regions={}
    overlap_diagnostics=None
    revision_classification_s=material_revision_matching_s=0.
    if revision_style:
        trace.mark('revision_classification','BEGIN',pairs=len(rec))
        from .revision_rules import classify_revisions
        revision_started=perf_counter()
        rec=classify_revisions(a,b,rec,tolerance,progress=progress,geometry_context=geometry_context,geometry_first=True)
        revision_classification_s=perf_counter()-revision_started
        material_started=perf_counter()
        from .revision_overlap import merge_material_revisions
        from .common_history import CommonHistory
        with CommonHistory() as common_history:
            rec,precomputed_regions,overlap_diagnostics=merge_material_revisions(a,b,rec,tolerance,progress,cancelled,review_approval=material_approval,geometry_context=geometry_context,common_history=common_history)
        material_revision_matching_s=perf_counter()-material_started
        trace.mark('revision_classification','END',pairs=len(rec),boolean_checks=(overlap_diagnostics or {}).get('boolean_checks'))
        if alignment.get('applied'):
            alignment['final_same_count']=sum(r.status in ('SAME','RENAMED') for r in rec)
            alignment['final_moved_count']=sum(r.status=='MOVED' for r in rec)
        if progress:
            if alignment.get('applied') and alignment.get('final_moved_count'):
                progress(f'Ruch detali po wyrównaniu: {alignment["final_moved_count"]} części zachowało geometrię i przemieściło się lokalnie względem złożenia.')
            same=sum(r.status in ("SAME","RENAMED") for r in rec)
            renamed=sum(r.name_changed for r in rec if r.status in ("SAME","RENAMED"))
            progress(f"Po wyrównaniu: {same} brył BEZ ZMIAN geometrycznych (różnice zapisu nazw: {renamed}).")
    # A missing opposite operand could account for any unmatched occurrence
    # (including a renamed or moved one). Keep confirmed pairs and their indices.
    missing_a = import_stats['A'].get('invalid_mass_solids')
    missing_b = import_stats['B'].get('invalid_mass_solids')
    if missing_a or missing_b:
        from dataclasses import replace
        rec = [replace(r, status='UNCERTAIN', confidence='Niepełny import',
                       note='Brak potwierdzonego odpowiednika. Przeciwna rewizja zawiera bryłę bez wyznaczonej objętości.')
               if ((missing_a and r.status == 'ADDED') or (missing_b and r.status == 'REMOVED'))
               else r for r in rec]
    matching_s=max(0.0,perf_counter()-tc-deferred_s+final_comparison_s-revision_classification_s-material_revision_matching_s)
    if progress:progress(f'Dopasowanie geometrii: {matching_s:.1f} s')
    if progress:progress('Zapis modelu STEP, raportu i BOM...')
    t_output=perf_counter()
    trace.mark('export_step_html_bom','BEGIN',records=len(rec),step=bool(step),preview=bool(preview3d),bom=bool(full_bom))
    folder,err=produce(output,a,b,rec,density,generate_step=step,colors=colors,
                       diff_step=diff_step,tolerance=tolerance,progress=progress,preview3d=preview3d,revision_style=revision_style,old_alpha=old_alpha,geometry_context=geometry_context,full_bom=full_bom,bom_fast=bom_fast,bom_csv=bom_csv,report_context={
                        "A":Path(a_path).name,"B":Path(b_path).name,
                        "source_A":str(Path(a_path).resolve()),
                        "source_B":str(Path(b_path).resolve()),
                        "import":import_stats,"alignment":alignment,"tolerance_mm":tolerance,
                        "fingerprints":fingerprints,
                        "manual_pairs":manual_review['pairs'] if manual_review else [],
                        "revision_overlap":overlap_diagnostics},
                       precomputed_material_regions=precomputed_regions)
    output_stage_s=perf_counter()-t_output
    trace.mark('export_step_html_bom','END',duration_s=round(output_stage_s,3),step_error=err)
    if progress:progress(f'Zapis wyników (STEP + raport + BOM): {output_stage_s:.1f} s')
    import json
    # report.produce already wrote HTML and summary once using report_context.
    # Do not read/write multi-MB HTML again just to prepend the provenance.
    summary=json.loads((folder/'PODSUMOWANIE.json').read_text(encoding='utf8'))
    if thumbnails:
        from .thumbnails46 import make_thumbnail
        for role,parts in [('A',a),('B',b)]:
            try:make_thumbnail(parts,folder/f'MINIATURA_{role}.json')
            except Exception as exc:
                if progress:progress('Miniatura niedostępna: '+str(exc))
    if direct_scene:
        from .scene42 import make_result_scene
        try:
            info=make_result_scene(a,b,rec,folder,colors,progress)
            if not info['complete']:
                warning=f"Niepełny podgląd: {info['rendered_records']}/{info['expected_records']} pozycji. Zobacz SCENA_DIAGNOSTYKA.json."
                (folder/'UWAGI_SCENA.txt').write_text(warning,encoding='utf-8')
                if progress:progress(warning)
        except Exception as exc:
            (folder/'UWAGI_SCENA.txt').write_text(str(exc),encoding='utf-8')
            if progress:progress('Podgląd niedostępny: '+str(exc))
    timing={'import_A_including_fingerprint_s':import_a_s,'import_B_s':import_b_s,'import_mode':import_mode,'parallel_import_wall_s':import_parallel_wall_s,'parallel_worker_import_s':import_parallel_worker_s,'alignment_preflight_and_optional_registration_s':alignment_s,'alignment_status':alignment.get('status','not_requested'),'matching_and_classification_s':matching_s,'revision_occurrence_classification_s':revision_classification_s,'material_revision_matching_s':material_revision_matching_s,'bom_grouping_s':summary.get('bom_seconds',0),
         'slowest_common_pairs':(overlap_diagnostics or {}).get('slowest_common_pairs',[]),
         'persistent_common_hits':(overlap_diagnostics or {}).get('persistent_common_hits',0),
         'step_and_reports_stage_s':output_stage_s,
         'final_comparison_after_alignment_s':final_comparison_s,
         'comparison_pipeline':'single_import_in_memory',
         'total_s':perf_counter()-ts,'registry':dict(geometry_context.stats),'slowest_bom_or_population_checks':geometry_context.slow_checks}
    (folder/'CZASY_ANALIZY.json').write_text(json.dumps(timing,ensure_ascii=False,indent=2),encoding='utf-8')
    if progress:progress(f'Łączny czas przetwarzania: {perf_counter()-ts:.1f} s')
    if progress:progress('Gotowe: '+str(folder)+((' (UWAGA eksport STEP: '+err+')') if err else ''))
    return folder,rec,err


def main(argv=None):
    p=argparse.ArgumentParser(description='DS Assembly Compare V2.9 B-Rep STEP prototype')
    p.add_argument('a',help='Model A, STEP/STP')
    p.add_argument('b',help='Model B, STEP/STP')
    p.add_argument('-o','--output',default='DSAC_V29_WYNIKI')
    p.add_argument('--tolerance',type=float,default=0.01,help='mm, default 0.01')
    p.add_argument('--density',type=float,default=7850.,help='kg/m³; default steel 7850')
    p.add_argument('--no-step',action='store_true',help='Do not create colored STEP')
    ns=p.parse_args(argv)
    try:
        if ns.density<=0 or ns.density>25000:raise ValueError('Nieprawidlowa gestosc')
        folder,recs,err=process(ns.a,ns.b,ns.output,ns.tolerance,ns.density,not ns.no_step)
        print('\nRAPORT:',folder/'RAPORT.html')
        return 0 if err is None else 2
    except Exception:
        traceback.print_exc()
        return 1
if __name__=='__main__':sys.exit(main())
