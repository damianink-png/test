"""Revision comparison does not infer individual identities of repeated parts.

Keep world-position B-Rep matching first. Exclude repeated candidates only
from rigid-motion search; preserve all failed world proofs as unknown.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'dsac29/compare.py'
s=p.read_text()
anchor="    trace.mark('rigid_candidates','BEGIN',remaining_a=len(free_a),remaining_b=len(free_b))"
assert s.count(anchor)==1
s=s.replace(anchor,'''    from .repeated_geometry import motion_candidates
    motion_old=motion_candidates(a,group_a,free_a,tolerance) if revision_only else sorted(free_a)
    motion_new=motion_candidates(b,group_b,free_b,tolerance) if revision_only else sorted(free_b)
    trace.mark('repeated_motion_policy','EXCLUDED',
        old_occurrences=len(free_a)-len(motion_old),
        new_occurrences=len(free_b)-len(motion_new))
'''+anchor)
anchor='    volume_index = _VolumeIndex(b, free_b)'
assert s.count(anchor)==1
s=s.replace(anchor,'    volume_index = _VolumeIndex(b, motion_new)')
anchor='''        for idx,i in enumerate(sorted(free_a)):
            if i not in free_a:continue'''
assert s.count(anchor)==1
s=s.replace(anchor,'''        for idx,i in enumerate(motion_old):''')
anchor='lookup=(sorted(free_b) if use_native_guard else'
assert s.count(anchor)==1
s=s.replace(anchor,'lookup=(motion_new if use_native_guard else')
compile(s,str(p),'exec');p.write_text(s)
print('REPEATED_REVISION_MOTION_POLICY_PASS')
