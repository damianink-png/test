"""Assemble the exact current CAD overlays for portable builds and regressions."""
from pathlib import Path
import shutil
import json
import os
import subprocess
import sys

MODULES = [
    'bernstein_degree.py',
    'bernstein_partition.py',
    'boundary_descriptor.py',
    'boundary_work.py',
    'brep_transport.py',
    'cad_pose_search.py',
    'cad_properties.py',
    'cad_registration.py',
    'candidate_policy.py',
    'cli.py',
    'closed_shell_import.py',
    'common_exclusion.py',
    'common_history.py',
    'compare.py',
    'cylindrical_boundary.py',
    'deferred_alignment.py',
    'export_representation.py',
    'fingerprint_priority.py',
    'fixed_pose_partition.py',
    'geometry_registry.py',
    'import_cache.py',
    'import_validation.py',
    'local_tests.py',
    'mass_batch.py',
    'material_complexity.py',
    'material_guard.py',
    'material_mass_report.py',
    'material_names.py',
    'model_diagnostic.py',
    'name_encoding.py',
    'native_guard.py',
    'nurbs_boundary.py',
    'nurbs_orientation.py',
    'occurrence_identity.py',
    'original_boundary.py',
    'overlap_evidence.py',
    'palette.py',
    'parallel_import.py',
    'parametric_identity.py',
    'preview3d.py',
    'preview_template.html',
    'progress_events.py',
    'registration_gate.py',
    'registration_search.py',
    'repeated_geometry.py',
    'repeated_world_recovery.py',
    'report.py',
    'result_insights.py',
    'revision_overlap.py',
    'revision_rules.py',
    'rigid_registration.py',
    'same_domain.py',
    'shared_cells.py',
    'shared_mesh.py',
    'single_mass.py',
    'standalone_mass_materials.py',
    'step_diagnostics.py',
    'step_io.py',
    'step_reexport_tolerance.py',
    'step_structure.py',
    'surface_registration.py',
    'trace_r22.py',
    'translation_refinement.py',
    'unique_anchors.py',
    'worker_v37.py',
    'world_bounds.py',
]

TESTS = [
    'test_20261104_audit_fixes.py',
    'test_20261109_21of24.py',
    'test_20261109_volume_alignment.py',
    'test_alignment_stage2_guard.py',
    'test_audit_legacy_guards.py',
    'test_audit_pipeline.py',
    'test_bernstein_degree.py',
    'test_bernstein_partition.py',
    'test_boundary_descriptor.py',
    'test_boundary_work.py',
    'test_cad_pose_search.py',
    'test_candidate_policy.py',
    'test_closed_shell_import.py',
    'test_dynamic_rigid_budget.py',
    'test_fingerprint_priority.py',
    'test_frame_with_local_moves.py',
    'test_gui_minimal.py',
    'test_in_memory_pipeline.py',
    'test_incomplete_registration_retry.py',
    'test_large_frame_sampling.py',
    'test_mass_html_materials.py',
    'test_material_timeout_policy.py',
    'test_material_worker_failclosed.py',
    'test_mixed_export_dispatch.py',
    'test_model_diagnostic.py',
    'test_native_completion_read.py',
    'test_no_duplicate_pose_proofs.py',
    'test_nurbs_boundary.py',
    'test_nurbs_orientation.py',
    'test_occurrence_bucket_neighbourhood.py',
    'test_occurrence_identity.py',
    'test_occurrence_placement_zw3d.py',
    'test_operation_reuse.py',
    'test_original_boundary.py',
    'test_overlap_evidence.py',
    'test_partial_material_continue.py',
    'test_population_preparation.py',
    'test_progress_durable_phases.py',
    'test_r14_sparse_shift.py',
    'test_registered_solid_sets.py',
    'test_registration_continuation.py',
    'test_registration_placement.py',
    'test_repeated_material_exception.py',
    'test_repeated_revision_policy.py',
    'test_repeated_world_recovery.py',
    'test_revision_overlap_policy.py',
    'test_rigid_registration.py',
    'test_rigid_timeout_partial.py',
    'test_same_domain.py',
    'test_semantic_palette_export.py',
    'test_shift_proof_candidates.py',
    'test_spatial_index_2500.py',
    'test_spatial_index_dense.py',
    'test_spatial_index_oracle.py',
    'test_stale_failed_pair_guard.py',
    'test_streamed_preview.py',
    'test_surface_registration.py',
    'test_translated_proof_index.py',
    'test_translation_refinement.py',
    'test_unique_anchors.py',
    'test_world_stage_379.py',
    'test_zw3d_ap203_shift_efficiency.py',
]

# Apply dependent patches only to the remaining modules from the RC9 archive.
PATCHES = [
    ('patch_native_completion_read.py', 'dsac29/native_session.py'),
    ('patch_alignment_stage2.py', 'dsac29/alignment.py'),
    ('patch_assignment_uniqueness.py', 'dsac29/assignment.py'),
    ('patch_legacy_audit_tests.py', ''),
    ('patch_gui_minimal.py', ''),
    ('patch_legacy_ui_tests.py', ''),
    ('patch_step_polish_names.py', ''),
    ('patch_adaptive_properties.py', ''),
    ('patch_legacy_dual_failure_tests.py', 'tests'),
    ('patch_portable_contracts.py', ''),
]


def finish_baseline(target):
    """Apply audited edits to the pinned modules that have no full overlay.

    Run after the CAD patches, which replace some consumers of these imports.
    Keep the archived source and its manifest intact for older releases.
    """
    edits = {
        'alignment': [('from collections import Counter,defaultdict', 'from collections import defaultdict')],
        'compare_legacy': [('equivalent_rigid, dist,close', 'equivalent_rigid, dist')],
        'geometry': [('\nimport math\n', '\n')],
        'gui45': [
            ('from .names import display_csv_label\n', ''),
            ('QUrl, QStandardPaths', 'QUrl'),
            ('(QApplication, QMainWindow', '(QMainWindow'),
        ],
        'gui46': [
            # gui46.__all__ is dynamic. These three names are public re-exports.
            ('QGridLayout,QStackedWidget,', 'QGridLayout,QStackedWidget as QStackedWidget,'),
            ('QAbstractItemView,QMenu,', 'QAbstractItemView as QAbstractItemView,QMenu as QMenu,'),
            (";key={'SAME':'green','RENAMED':'green','ADDED':'blue','CHANGED':'blue','REMOVED':'orange','UNCERTAIN':'orange'}.get(status,'purple')", ''),
        ],
        'gui_modern': [
            ('os, sys, math, time', 'os, sys, time'),
            ('QSizePolicy,QTableWidget,QTableWidgetItem', 'QSizePolicy,QTableWidgetItem'),
            ('  from PySide6.QtCore import QSize\n  tile.', '  tile.'),
            ('  from PySide6.QtCore import QSize\n  self.mass_input_list.clear()', '  self.mass_input_list.clear()'),
            ("  stage=Path(self.current_folder)/'_ETAPY.json'\n  data=self._stage_data()", '  data=self._stage_data()'),
        ],
        'gui_qt37': [
            ('from collections import Counter\n', ''),
            ('QUrl,QSettings,QSize', 'QUrl,QSize'),
            ('QDesktopServices,QFont,QPixmap', 'QDesktopServices,QPixmap'),
            ('QMessageBox,QScrollArea,QAbstractItemView', 'QMessageBox,QAbstractItemView'),
            ('QSizePolicy,QButtonGroup)', 'QSizePolicy)'),
            ("except ValueError:raise ValueError(f'{label}: podaj liczbę')",
             "except ValueError as exc:raise ValueError(f'{label}: podaj liczbę') from exc"),
        ],
        'mass_drop': [('from PySide6.QtCore import Qt\n', '')],
        'material_deltas': [
            ('from .palette import MATERIAL_COLORS as COLORS', 'from . import palette\nCOLORS = palette.MATERIAL_COLORS'),
            ('        from OCP.GProp import GProp_GProps\n', ''),
            ('from .brep_safety import validated_copy,is_valid', 'from .brep_safety import validated_copy'),
        ],
        'mesh_v37': [('\nimport json\n', '\n'), ('_label_name, COLORS', '_label_name, COLORS as COLORS')],
        'native_session': [('\nimport os\n', '\n')],
        'robust_translation': [('Hashable, Iterable, Sequence', 'Hashable, Sequence')],
        'safe_boolean_worker': [('\nimport json\n', '\n')],
    }
    for module, changes in edits.items():
        path = target / 'dsac29' / (module + '.py')
        source = path.read_text(encoding='utf-8')
        for old, new in changes:
            if source.count(old) != 1:
                raise ValueError(f'Unexpected source in {module}: {old!r}')
            source = source.replace(old, new)
        path.write_text(source, encoding='utf-8')


def write_engine_version(target, version):
    """Keep the Windows resource and Python package on the same release as Tauri."""
    numbers = tuple(map(int, version.split('.')))
    if (len(numbers) != 3 or any(not 0 <= n <= 65535 for n in numbers)
            or version != '.'.join(map(str, numbers))):
        raise ValueError('Invalid Windows file version')
    numeric = (*numbers, 0)
    label = f'DS Compare Portable {version}'
    (target / 'VERSION.txt').write_text(label + '\n', encoding='utf8')
    (target / 'dsac29/__init__.py').write_text(
        f'"""DS Compare Portable CAD engine."""\n__version__ = {version!r}\n', encoding='utf8')
    # PyInstaller accepts a VSVersionInfo expression with a four-part fixed
    # version and separate text fields displayed by Windows Explorer.
    (target / 'engine_version.txt').write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={numeric}, prodvers={numeric}),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'DS Compare CAD engine'),
            StringStruct('OriginalFilename', 'DSCompare.exe'),
            StringStruct('ProductName', 'DS Compare Portable'),
            StringStruct('FileVersion', '{version}'),
            StringStruct('ProductVersion', '{version}')
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)
""", encoding='utf8')
    return label


def assemble(target):
    repo=Path(__file__).resolve().parent.parent
    version=(repo/'portable/VERSION').read_text(encoding='utf8').strip()
    overlays=repo/'review/fix06'
    workflow=Path('.github/workflows/desktop-portable.yml')
    (target/workflow).parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(repo/workflow,target/workflow)
    (target/'hooks').mkdir(exist_ok=True)
    shutil.copyfile(repo/'portable/hooks/hook-OCP.py',target/'hooks/hook-OCP.py')
    builder=target/'BUDUJ_WINDOWS.ps1'
    script=builder.read_text(encoding='utf-8')
    if script.count('--collect-all OCP')!=1:
        raise ValueError('Unexpected OCP packaging command in the source snapshot')
    builder.write_text(script.replace('--collect-all OCP',
        '--additional-hooks-dir hooks --version-file engine_version.txt'), encoding='utf-8')
    for directory,names in [('dsac29',MODULES),('tests',TESTS)]:
        for name in names:
            shutil.copyfile(overlays/directory/name,target/directory/name)
    for name,relative in PATCHES:
        subprocess.run([sys.executable,str(overlays/'ci'/name),str(target/relative)],check=True)
    finish_baseline(target)
    label = write_engine_version(target, version)
    # The runnable CAD engine must receive the same AP203/AP214/AP242
    # diagnostic implementation as the unit-tested review sources. A
    # baseline copy lacks schema_header and caused 31 false-negative CI
    # failures via import error. Verify the actual shipped bytecode API.
    import ast
    step_diag=target/'dsac29/step_diagnostics.py'
    tree=ast.parse(step_diag.read_text(encoding='utf-8'))
    exported={node.name for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
    if not {'schema_header','_schema_from_bytes'}.issubset(exported):
        raise RuntimeError('Portable CAD engine missing current STEP schema diagnostics')
    import compileall
    if not compileall.compile_dir(str(target/'dsac29'),quiet=1):
        raise RuntimeError('CAD source syntax failed')
    info_path=target/'build_info.json'
    info=json.loads(info_path.read_text(encoding='utf-8-sig'))
    info.update(version=version, build_label=label,
                revision=f'Portable {version} — porównanie wystąpień, analiza masy i podgląd 3D',
                ui_revision=f'Svelte 5 / Tauri 2 Desktop {version}',
                base_validation_status=info.get('validation_status'),
                validation_status='See desktop-portable.yml for the build and test results of source_commit.',
                portable_version=version,
                source_commit=os.environ.get('GITHUB_SHA','local_uncommitted'),
                source_assembly='portable/prepare_source.py + portable/assemble_engine.py')
    info_path.write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding='utf-8')
    print('CURRENT_PORTABLE_ENGINE_ASSEMBLED',flush=True)


if __name__=='__main__':
    assemble(Path(sys.argv[1]).resolve())
