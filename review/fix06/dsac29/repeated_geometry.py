"""Full-revision occurrence populations for the automatic material policy.

Names, positions and descriptor equality do not prove a repeated definition.
Only native identity, exact local B-Rep or a completed rigid proof can group
occurrences. Unknown geometry is never silently declared equal.
"""
from collections import Counter, defaultdict
from itertools import pairwise
from time import perf_counter
from .compare import _VolumeIndex, Cancelled
from .geometry import candidate
from .geometry_registry import GeometryRegistry
from .native_session import world_session
from dataclasses import replace
from OCP.TopLoc import TopLoc_Location


def motion_candidates(parts, definitions, unmatched, tolerance):
    """Keep distinct geometry when the exporter gives many parts the same name.

    Repeated native definitions never enter individual motion search. For
    separate definitions, exclude a shared label only if another occurrence
    is geometrically plausible too. This filter never establishes a match.
    """
    from .material_names import material_name_key
    from .step_reexport_tolerance import world_candidate

    if not unmatched:
        return []
    counts = Counter(definitions)
    remaining = {i for i in unmatched if counts[definitions[i]] == 1}
    if not remaining:
        return []
    # Include stationary occurrences when checking for ambiguous siblings.
    by_name = defaultdict(list)
    for i, part in enumerate(parts):
        key = material_name_key(part.name)
        if key:
            by_name[key].append(i)
    for ids in by_name.values():
        if len(ids) < 2 or remaining.isdisjoint(ids):
            continue
        # world_candidate uses an absolute/relative area window. With positive
        # areas any compatible neighbour must include an adjacent sorted one.
        ids.sort(key=lambda i: parts[i].area)
        for i, j in pairwise(ids):
            if world_candidate(parts[i], parts[j], tolerance):
                remaining.discard(i)
                remaining.discard(j)
    return sorted(remaining)


@world_session()
def geometry_populations(parts, tolerance=.01, geometry_context=None, cancelled=None, *, relevant_ids=None, progress=None):
    context=geometry_context if geometry_context is not None else GeometryRegistry()
    # Native groups need no serialization or Boolean, irrespective of count.
    groups=defaultdict(list)
    for i,p in enumerate(parts):
        if cancelled and cancelled():raise Cancelled('Przerwano analizę')
        key=context.definition(p) if hasattr(context,'definition') else i
        groups[key].append(i)
    representatives=[ids[0] for ids in groups.values()]
    members={ids[0]:ids for ids in groups.values()}
    index=_VolumeIndex(parts,representatives)
    parent={i:i for i in representatives}
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    # Count full-revision populations, but only explore components touching
    # requested Common operands. Unrelated SAME/MOVED families need no tests.
    relevant=None if relevant_ids is None else set(relevant_ids)
    if relevant is not None and not relevant.issubset(range(len(parts))):
        raise ValueError('Nieprawidłowy zakres części do liczenia wystąpień')
    queue=list(representatives) if relevant is None else [i for i in representatives if relevant.intersection(members[i])]
    scheduled=set(queue);processed=set();native_checks=0;started=perf_counter();last=started
    if progress:progress(f'Zmiany materiału: liczby wystąpień — {len(queue)} rodzin wymagających kontroli w modelu z {len(parts)} częściami.')
    local_results={}
    for i in queue:
        for j in index.query(parts[i].volume,tolerance):
            if j in processed or find(i)==find(j):continue
            if cancelled and cancelled():raise Cancelled('Przerwano analizę')
            left,right=parts[i],parts[j]
            known=(context.rigid_result(left,right,tolerance) if hasattr(context,'rigid_result') else None)
            if known is False:continue
            proven=known is True or context.has_rigid_proof(left,right,tolerance)
            if not proven and not candidate(left,right,tolerance):continue
            if not proven:proven=context.same_definition(left,right)
            if not proven and isinstance(context,GeometryRegistry):
                from .native_guard import guarded_rigid,NativeGeometryFailure
                left_digest=context.exact_digest(left)
                right_digest=context.exact_digest(right)
                key=(left_digest,right_digest) if left_digest is not None and right_digest is not None else None
                if key is not None and key in local_results:
                    proven=local_results[key]
                    context.stats['population_local_proof_hits']+=1
                else:
                    native_checks+=1
                    if progress and (native_checks==1 or perf_counter()-last>=.75):
                        progress(f'Zmiany materiału: liczby wystąpień — test B-Rep {native_checks}, definicje {i}/{j}; {perf_counter()-started:.1f} s.')
                        last=perf_counter()
                    # The hashed definition and worker input share the same
                    # representative, even for baked STEP occurrences.
                    if key is not None:
                        left_definition=context.definition_part(left)
                        right_definition=context.definition_part(right)
                        local_left=replace(left_definition,shape=left_definition.shape.Located(TopLoc_Location()))
                        local_right=replace(right_definition,shape=right_definition.shape.Located(TopLoc_Location()))
                    else:
                        local_left,local_right=left,right
                    try:proven=bool(guarded_rigid(local_left,local_right,tolerance)[0])
                    except NativeGeometryFailure:continue
                    if key is not None:
                        local_results[key]=proven
                context.remember_equivalence(left,right,tolerance,proven)
            if proven:
                parent[find(j)]=find(i)
                if j not in scheduled:queue.append(j);scheduled.add(j)
        processed.add(i)
        if progress and perf_counter()-last>=.75:
            progress(f'Zmiany materiału: liczby wystąpień — sprawdzono {len(processed)}/{len(queue)} definicji; testy B-Rep {native_checks}.')
            last=perf_counter()
    if progress:progress(f'Zmiany materiału: liczby wystąpień — ukończono w {perf_counter()-started:.2f} s; testy B-Rep {native_checks}.')
    populations=defaultdict(list)
    for i,ids in members.items():populations[find(i)].extend(ids)
    return [tuple(sorted(ids)) for ids in populations.values() if relevant is None or relevant.intersection(ids)]


def repeated_ids(parts, tolerance=.01, geometry_context=None, cancelled=None):
    return {i for ids in geometry_populations(parts,tolerance,geometry_context,cancelled)
            if len(ids)>1 for i in ids}


class RepeatedMaterialPolicy:
    """Whole-revision quantities and separated revision names gate Common.

Every admitted pair still requires the unchanged spatial and native Common/
Cut checks. Equal names or quantities never prove that geometry is unchanged.
"""
    # Share a lazy child across both sides. Each geometry_populations call
    # still owns its grouping, local results and per-pair B-Rep checks.
    @world_session()
    def __init__(self,a,b,tolerance=.01,geometry_context=None,cancelled=None,*,old_ids=None,new_ids=None,progress=None,survivor_old_ids=(),proven_name_pairs=()):
        from .material_names import material_name_keys
        self.keys_a,self.keys_b=material_name_keys(a,b,proven_name_pairs)
        totals_a=Counter(self.keys_a)
        totals_b=Counter(self.keys_b)
        self.scope_a=set(range(len(a))) if old_ids is None else set(old_ids)
        self.scope_b=set(range(len(b))) if new_ids is None else set(new_ids)
        self.sizes_a=[1]*len(a)
        self.sizes_b=[1]*len(b)
        # Confirm a repeat's continuity ONLY through a native-verified SAME
        # occurrence of the same old definition. This allows a changed copy
        # to be considered without accepting unrelated ADD/REMOVE families.
        confirmed_old_survivors=set(survivor_old_ids)
        self._surviving_repeated_old=set()
        for parts,sizes,scope,old_side in (
            (a,self.sizes_a,self.scope_a,True),
            (b,self.sizes_b,self.scope_b,False),
        ):
            for group in geometry_populations(parts,tolerance,geometry_context,cancelled,relevant_ids=scope,progress=progress):
                for i in group:sizes[i]=len(group)
                if old_side and len(group)>1 and confirmed_old_survivors.intersection(group):
                    self._surviving_repeated_old.update(group)
        self.repeated_a={i for i,n in enumerate(self.sizes_a) if n>1}
        self.repeated_b={j for j,n in enumerate(self.sizes_b) if n>1}
        # Quantities use the entire model, including SAME/MOVED occurrences.
        # Both the geometric family and named family must keep their counts.
        self._parts_a=a
        self._parts_b=b
        self.tokens_a=[(n,k,totals_a[k]) if n>1 and k else None
                       for n,k in zip(self.sizes_a,self.keys_a)]
        self.tokens_b=[(n,k,totals_b[k]) if n>1 and k else None
                       for n,k in zip(self.sizes_b,self.keys_b)]
        # Unequal whole-family quantities may still leave ONE old and ONE new
        # candidate after all verified stationary occurrences are consumed.
        # Admit only that unambiguous residual name family to a real native
        # Common/Cut comparison; a name alone never certifies CHANGED.
        self._residual_singletons=set()
        self._unnamed_survivor_pairs_admitted=0
        self._unnamed_survivor_candidates_scanned=0
        # eligible() is called twice during Common preparation, often with
        # overlapping operand sets. Topological bounds are immutable within
        # one comparison, so compute them at most once per occurrence.
        from .world_bounds import WorldBoundsCache
        self.world_bounds=WorldBoundsCache.shared(geometry_context)
        self._bbox_cache_a={}
        self._bbox_cache_b={}
        self._broad_cache_a={}
        self._broad_cache_b={}

    def allows(self,i,j):
        if i not in self.scope_a or j not in self.scope_b:return False
        if i not in self.repeated_a and j not in self.repeated_b:return True
        return ((self.tokens_a[i] is not None and self.tokens_a[i]==self.tokens_b[j])
                or (i,j) in self._residual_singletons)

    def eligible(self,old_ids,new_ids):
        if not set(old_ids).issubset(self.scope_a) or not set(new_ids).issubset(self.scope_b):
            raise ValueError('Nieprzeliczona rodzina geometrii poza zakresem Common')
        tokens_a={self.tokens_a[i] for i in old_ids if self.tokens_a[i] is not None}
        tokens_b={self.tokens_b[j] for j in new_ids if self.tokens_b[j] is not None}
        unique_a=bool(old_ids-self.repeated_a)
        unique_b=bool(new_ids-self.repeated_b)
        aa={i for i in old_ids if
            (i not in self.repeated_a and unique_b) or
            (self.tokens_a[i] is not None and self.tokens_a[i] in tokens_b)}
        bb={j for j in new_ids if
            (j not in self.repeated_b and unique_a) or
            (self.tokens_b[j] is not None and self.tokens_b[j] in tokens_a)}
        # A mixed revision can contain e.g. 10 old and 8 new copies:
        # after the stationary pairs are consumed, some residual copies
        # still have a UNIQUE physical position and a genuine material change.
        # Only admit a mutually UNIQUE overlap in the SAME engineering-name
        # family, before the actual native Common/Cut proof. Never infer
        # CHANGED from this bbox/name hint alone.
        by_old=defaultdict(list);by_new=defaultdict(list)
        for i in sorted(old_ids):
            if self.keys_a[i]:by_old[self.keys_a[i]].append(i)
        for j in sorted(new_ids):
            if self.keys_b[j]:by_new[self.keys_b[j]].append(j)
        self._residual_spatial_checks=0
        self._residual_spatial_ambiguous=0
        import numpy as np
        bbox_a,bbox_b=self._bbox_cache_a,self._bbox_cache_b
        def world_bbox(part,index,cache):
            if index not in cache:
                box=self.world_bounds.bounds(part)
                cache[index]=box if box.shape==(6,) and np.isfinite(box).all() else None
            return cache[index]
        def broad_bbox(part,index,cache):
            if index not in cache:
                cache[index]=self.world_bounds.broad_bounds(part)
            return cache[index]
        def disjoint(i,j):
            x=broad_bbox(self._parts_a[i],i,self._broad_cache_a)
            y=broad_bbox(self._parts_b[j],j,self._broad_cache_b)
            return bool(np.any(x[3:] < y[:3]) or np.any(y[3:] < x[:3]))
        for name,ids in by_old.items():
            others=by_new.get(name,())
            if not others or not (any(i in self.repeated_a for i in ids)
                                  or any(j in self.repeated_b for j in others)):
                continue
            # Every pair in this family is already admitted by the full
            # population token. Residual bbox work cannot add eligibility.
            tokens={self.tokens_a[i] for i in ids}|{self.tokens_b[j] for j in others}
            if len(tokens)==1 and None not in tokens:
                continue
            # 30k nearby-name candidates is already far too ambiguous to
            # justify a new Cartesian Boolean search.
            if len(ids)*len(others)>30000:
                self._residual_spatial_ambiguous+=len(ids)+len(others)
                continue
            deg_a=defaultdict(list);deg_b=defaultdict(list)
            broad_new=np.stack([broad_bbox(self._parts_b[j],j,self._broad_cache_b) for j in others])
            for i in ids:
                broad_old=broad_bbox(self._parts_a[i],i,self._broad_cache_a)
                overlaps=np.flatnonzero(np.all(broad_new[:,:3]<=broad_old[3:],axis=1)
                                        & np.all(broad_new[:,3:]>=broad_old[:3],axis=1))
                if not overlaps.size:continue
                x=world_bbox(self._parts_a[i],i,bbox_a)
                if x is None:continue
                vol_x=float(np.prod(np.maximum(0.,x[3:]-x[:3])))
                if vol_x<=0:continue
                for index in overlaps:
                    j=others[index]
                    y=world_bbox(self._parts_b[j],j,bbox_b)
                    if y is None:continue
                    vol_y=float(np.prod(np.maximum(0.,y[3:]-y[:3])))
                    if vol_y<=0:continue
                    common=float(np.prod(np.maximum(
                        0.,np.minimum(x[3:],y[3:])-np.maximum(x[:3],y[:3]))))
                    self._residual_spatial_checks+=1
                    if common<.25*min(vol_x,vol_y):continue
                    deg_a[i].append(j);deg_b[j].append(i)
            for i,js in deg_a.items():
                if len(js)!=1:continue
                j=js[0]
                if len(deg_b[j])!=1:continue
                self._residual_singletons.add((i,j))
                aa.add(i);bb.add(j)
            self._residual_spatial_ambiguous+=sum(
                len(js)>1 for js in deg_a.values())

        # Additional conservative path for separately exported STEP solids
        # whose names were generated rather than supplied by the engineer.
        # A modified occurrence of a repeated definition may be the ONLY
        # unmatched B shape while all its siblings were verified SAME.
        # Different autogenerated "Element_00xx" names MUST NOT censor
        # that real one-to-one revision before Common even starts.
        # Safety conditions:
        #   * old repeat belongs to a family with an independently verified
        #     stationary SAME/RENAMED/MOVED survivor;
        #   * both names are non-authoritative generated/importer names;
        #   * the remaining world-space positions match uniquely, with
        #     plausible bbox AND material-volume overlap;
        #   * this admits a native Boolean candidate, NEVER proves CHANGED.
        def is_generated(part,key):
            return (not key or getattr(part,'name_origin','explicit')=='generated')
        pending_old=[i for i in sorted(old_ids)
                     if i in self._surviving_repeated_old
                     and is_generated(self._parts_a[i],self.keys_a[i])]
        pending_new=[j for j in sorted(new_ids)
                     if is_generated(self._parts_b[j],self.keys_b[j])]
        if pending_old and pending_new:
            if len(pending_old)*len(pending_new)>30000:
                self._residual_spatial_ambiguous+=len(pending_old)+len(pending_new)
            else:
                deg_a=defaultdict(list);deg_b=defaultdict(list)
                for i in pending_old:
                    left=self._parts_a[i]
                    for j in pending_new:
                        right=self._parts_b[j]
                        self._unnamed_survivor_candidates_scanned+=1
                        # A substantially different volume is not an
                        # implicit small revision just because bboxes overlap.
                        if (min(left.volume,right.volume)/
                            max(left.volume,right.volume))<.72:
                            continue
                        if disjoint(i,j):continue
                        x=world_bbox(left,i,bbox_a)
                        if x is None:continue
                        xv=float(np.prod(np.maximum(0.,x[3:]-x[:3])))
                        if xv<=0:continue
                        xc=(x[:3]+x[3:])*.5
                        xd=float(np.linalg.norm(x[3:]-x[:3]))
                        y=world_bbox(right,j,bbox_b)
                        if y is None:continue
                        yv=float(np.prod(np.maximum(0.,y[3:]-y[:3])))
                        if yv<=0:continue
                        yc=(y[:3]+y[3:])*.5
                        yd=float(np.linalg.norm(y[3:]-y[:3]))
                        if np.linalg.norm(xc-yc)>.05*max(1.,min(xd,yd))+.01:
                            continue
                        common=float(np.prod(np.maximum(
                            0.,np.minimum(x[3:],y[3:])-np.maximum(x[:3],y[:3]))))
                        if common<.60*min(xv,yv):continue
                        if common<.72*max(left.volume,right.volume):continue
                        deg_a[i].append(j);deg_b[j].append(i)
                for i,js in deg_a.items():
                    if len(js)!=1:continue
                    j=js[0]
                    if len(deg_b[j])!=1:continue
                    if (i,j) not in self._residual_singletons:
                        self._unnamed_survivor_pairs_admitted+=1
                    self._residual_singletons.add((i,j))
                    aa.add(i);bb.add(j)
                self._residual_spatial_ambiguous+=sum(
                    len(js)>1 for js in deg_a.values())
        return aa,bb
