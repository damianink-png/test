"""Wire strict normalized STEP families into the already-shipped geometry engine.

Run only after earlier source overlays, not as an optional feature. Equality
requires complete exact local B-Rep serialization (SHA-256) or a native proof.
An XCAF key is trusted only within the SAME source file + shape label + solid.
"""
from pathlib import Path
import sys

root=Path(sys.argv[1])
registry=root/'dsac29/geometry_registry.py'

def once(text,old,new,caption):
    if text.count(old)!=1:
        raise RuntimeError(f'STEP occurrence source drift: {caption}; matches={text.count(old)}')
    return text.replace(old,new)

s=registry.read_text(encoding='utf-8')
s=once(s,'        self._part_ids = {}',
"""        self._part_ids = {}
        self._trusted_occurrence_definitions = {}
""",'identity index')
s=once(s,
"""        cached=self._part_ids.get(identifier)
        if cached is not None and cached[1] is part:
            return cached[0]
        handle = part.shape.TShape()""",
"""        cached=self._part_ids.get(identifier)
        if cached is not None and cached[1] is part:
            return cached[0]
        # A complete translation-normalized B-Rep has exactly the same
        # surfaces, edges and trims. Its full digest is a STRICT proof,
        # unlike a rounded surface/volume/mesh signature.
        digest=getattr(part,'_dscompare_normalized_digest',None)
        xcaf=getattr(part,'step_definition_key',None)
        proof_key=(('brep',digest) if digest is not None else
                   ('xcaf',tuple(xcaf)) if xcaf is not None else None)
        if proof_key is not None:
            proven=self._trusted_occurrence_definitions.get(proof_key)
            if proven is not None:
                self._part_ids[identifier]=(proven,part)
                self.stats['trusted_occurrence_hits']+=1
                return proven
        handle = part.shape.TShape()""",'trusted repeated definitions')
s=once(s,
"""        self._part_ids[identifier] = (index, part)
        return index""",
"""        self._part_ids[identifier] = (index, part)
        if proof_key is not None:
            self._trusted_occurrence_definitions.setdefault(proof_key,index)
        return index""",'new registered definition')
compile(s,str(registry),'exec')
registry.write_text(s,encoding='utf-8')

print('OCCURRENCE_REGISTRY_PATCH_PASS',root,flush=True)
