"""Offline mass HTML and reversible Polish STEP naming regressions."""
import re
import shutil
import pytest
import subprocess

from dsac29.name_encoding import repair_polish_name
from dsac29.standalone_mass_materials import enhance_mass_html


HTML = """<!doctype html><html lang="pl"><head><title>Raport masy</title></head><body>
<h1>Model: B134201032_Złożeni.STEP</h1>
<p>Liczba brył: 149, Pozycji BOM: 87</p>
<p>Masa całkowita: 2532,134 kg, Gęstość: 8000 kg/m³</p>
<table><thead><tr><th>Nazwa części</th><th>Ilość</th>
<th>Objętość jednej sztuki [mm³]</th><th>Masa jednej sztuki [kg]</th>
<th>Masa łączna [kg]</th></tr></thead>
<tbody><tr><td>B154001037_P³yta dolna wspornika</td><td>2</td>
<td>1017682,5000</td><td>8,1415</td><td>16,2829</td></tr>
<tr><td>B154001038_ko³a linowego</td><td>1</td>
<td>5816.1166</td><td>0,0465</td><td>0,0465</td></tr></tbody></table>
</body></html>"""


def test_step_name_mojibake_repair_is_conservative():
    assert repair_polish_name("B154001037_P³yta dolna") == "B154001037_Płyta dolna"
    assert repair_polish_name("Uchwyt ko³a") == "Uchwyt koła"
    assert repair_polish_name("PÅ‚yta") == "Płyta"
    assert repair_polish_name("SworzeÅ\x84") == "Sworzeń"
    assert repair_polish_name("PÅ\x82yta 30 mm³") == "Płyta 30 mm³"
    assert repair_polish_name("Aluminium 300 mm³") == "Aluminium 300 mm³"
    assert repair_polish_name("Płyta nośna") == "Płyta nośna"
    assert repair_polish_name("P�yta") == "P�yta"  # irrecoverable data is not guessed


def test_enhanced_mass_report_is_utf8_interactive_and_idempotent(tmp_path):
    report=tmp_path/"RAPORT_MASY.html"
    report.write_text(HTML,encoding="utf-8")
    assert enhance_mass_html(tmp_path,8000)
    generated=report.read_text(encoding="utf-8")
    assert '<meta charset="utf-8">' in generated
    assert "B154001037_Płyta dolna wspornika" in generated
    assert "B154001038_koła linowego" in generated
    assert "mm³" in generated
    assert 'id="ds-material-enhancement"' in generated
    assert "Gęstość [kg/m³]" in generated
    assert "Materiał dla wszystkich" in generated
    assert "Zapisz przypisania JSON" in generated
    assert "Eksportuj CSV" in generated
    assert "Masa całkowita po wyborze materiałów" in generated
    assert "baseMaterial=Object.keys(library).find(k=>library[k]===baseDensity)" in generated
    assert "8000.0" in generated
    assert enhance_mass_html(tmp_path,8000)
    assert report.read_text(encoding="utf-8")==generated
    if shutil.which("node"):
        scripts=re.findall(r'<script[^>]*>(.*?)</script>',generated,flags=re.I|re.S)
        assert scripts
        for js in scripts:
            checked=subprocess.run(["node","--check"],input=js,text=True,encoding="utf-8",capture_output=True)
            assert checked.returncode==0,checked.stderr


def test_missing_report_is_not_falsely_claimed_as_enhanced(tmp_path):
    assert enhance_mass_html(tmp_path,7850) is False


def test_missing_bom_table_raises_an_explicit_error(tmp_path):
    import pytest
    (tmp_path/"RAPORT_MASY.html").write_text("<html><body><h1>Masa</h1></body></html>",encoding="utf-8")
    with pytest.raises(ValueError,match="tabeli BOM"):
        enhance_mass_html(tmp_path,7850)


def test_legacy_mass_html_without_tbody_and_declared_windows_charset(tmp_path):
    # Some previous reports omitted TBODY and declared a legacy charset.
    # The generated file is always UTF-8 with no stale Windows meta tag.
    sample=HTML.replace("<head>","<head><meta charset='windows-1250'>")
    sample=sample.replace("<tbody>","").replace("</tbody>","")
    p=tmp_path/"RAPORT_MASY.html"
    p.write_text(sample,encoding="utf-8")
    assert enhance_mass_html(tmp_path,8000)
    fixed=p.read_text(encoding="utf-8")
    assert "Płyta dolna wspornika" in fixed
    assert "koła linowego" in fixed
    assert "<meta charset=\"utf-8\">" in fixed
    assert "windows-1250" not in fixed


CSV_SAMPLE = """Nazwa części;Ilość;Objętość jednej sztuki [mm³];Masa jednej sztuki [kg];Masa łączna [kg];Ścieżka w złożeniu
04244050_G_RELEASED;2;125000,5;0,981254;1,962508;Złożenie/Element
Płyta wspornika;1;100000;0,785;0,785;Złożenie/Podzespół
"""


def test_report_with_legacy_headers_restored_from_computed_csv(tmp_path):
    report = tmp_path / "RAPORT_MASY.html"
    original = ('<!doctype html><html lang="pl"><head><meta charset="utf-8"></head><body>'
                '<h1>Masa części i złożeń</h1><table><thead><tr><th>Element</th><th>Waga</th></tr></thead>'
                '<tbody><tr><td>04244050_G_RELEASED</td><td>2,7475</td></tr></tbody></table></body></html>')
    report.write_text(original, encoding='utf8')
    (tmp_path / 'MASY_CZESCI.csv').write_text(CSV_SAMPLE, encoding='utf-8-sig')
    assert enhance_mass_html(tmp_path, 7850)
    result = report.read_text(encoding='utf8')
    assert 'id="ds-restored-bom"' in result
    assert '04244050_G_RELEASED' in result
    assert 'Płyta wspornika' in result
    assert '125000,5' in result
    assert 'Materiał dla wszystkich' in result
    assert result.count('id="ds-restored-bom"') == 1
    assert enhance_mass_html(tmp_path, 7850)
    assert report.read_text(encoding='utf8') == result


def test_multi_model_summary_restores_all_bom_rows(tmp_path):
    report = tmp_path / 'RAPORT_MASY.html'
    report.write_text('<html><body><table><thead><tr><th>Plik</th><th>Masa [kg]</th></tr></thead>'
                      '<tbody><tr><td>A</td><td>2</td></tr></tbody></table></body></html>', encoding='utf8')
    (tmp_path / 'MASY_CZESCI.csv').write_text(CSV_SAMPLE, encoding='utf8')
    assert enhance_mass_html(tmp_path, 7850)
    html=report.read_text(encoding='utf8')
    assert '<th>Ilość</th>' in html
    assert '<th>Objętość jednej sztuki [mm³]</th>' in html
    assert 'id="ds-materials-script"' in html


def test_missing_csv_does_not_destroy_original_report(tmp_path):
    import pytest
    from dsac29.standalone_mass_materials import MassReportFormatError
    report=tmp_path/'RAPORT_MASY.html'
    original='<html><body><table><tr><td>Waga</td></tr></table></body></html>'
    report.write_text(original,encoding='utf8')
    with pytest.raises(MassReportFormatError,match='brak MASY_CZESCI.csv'):
        enhance_mass_html(tmp_path,7850)
    assert report.read_text(encoding='utf8')==original


def test_malformed_csv_does_not_fabricate_mass_or_modify_html(tmp_path):
    import pytest
    from dsac29.standalone_mass_materials import MassReportFormatError
    original='<html><body><h1>Raport</h1></body></html>'
    report=tmp_path/'RAPORT_MASY.html'
    report.write_text(original,encoding='utf8')
    (tmp_path/'MASY_CZESCI.csv').write_text(CSV_SAMPLE.replace('125000,5','NaN'),encoding='utf8')
    with pytest.raises(MassReportFormatError):
        enhance_mass_html(tmp_path,7850)
    assert report.read_text(encoding='utf8')==original


def test_mass_worker_preserves_calculated_summary_when_optional_html_fails(tmp_path,monkeypatch):
    import json
    import pytest
    # The standalone HTML workflow intentionally ships no OCCT/worker engine.
    # Run this integration test in the full portable/Windows CAD suite only.
    pytest.importorskip('dsac29.process_lifetime')
    pytest.importorskip('OCP')
    from dsac29 import worker_v37,process_lifetime,single_mass,standalone_mass_materials
    monkeypatch.setattr(process_lifetime,'contain_children',lambda:None)
    folder=tmp_path/'out';folder.mkdir()
    def analyze(*args,**kwargs):
        (folder/'MASY_CZESCI.csv').write_text('valid mass data',encoding='utf8')
        (folder/'PODSUMOWANIE_MASY.json').write_text('{"masa_calosci_kg":12.3}',encoding='utf8')
        (folder/'RAPORT_MASY.html').write_text('<html>incompatible</html>',encoding='utf8')
        return folder,{'masa_calosci_kg':12.3}
    monkeypatch.setattr(single_mass,'analyze_single',analyze)
    def fail(*args,**kwargs):
        raise standalone_mass_materials.MassReportFormatError('Legacy columns')
    monkeypatch.setattr(standalone_mass_materials,'enhance_mass_html',fail)
    code=worker_v37.main(['--worker','mass','--input',str(tmp_path/'dummy.stp'),'--output',str(folder)])
    assert code==0
    result=json.loads((folder/'_WYNIK_V37.json').read_text(encoding='utf8'))
    assert result['ok'] is True and result['podsumowanie']['masa_calosci_kg']==12.3
    assert result['materials_editable'] is False
    assert (folder/'MASY_CZESCI.csv').exists()
    assert (folder/'UWAGI_RAPORT_MASY.txt').exists()


def test_mass_report_continues_after_one_unmeasurable_solid(tmp_path,monkeypatch):
    from pathlib import Path
    import json
    import pytest
    pytest.importorskip('OCP')
    pytest.importorskip('dsac29.process_lifetime')
    from dsac29.geometry import DescriptionCache
    from dsac29.import_validation import InvalidStepSolid, NonPositiveVolume
    from dsac29.mass_batch import analyze_many
    from dsac29.step_io import load_step

    sample=Path(__file__).resolve().parents[1]/'samples'/'MODEL_A.step'
    original=DescriptionCache.describe
    first_name=load_step(str(sample))[0].name
    def describe(self,shape,name,path,source):
        if name==first_name:
            raise NonPositiveVolume(path, 0.)
        return original(self,shape,name,path,source)

    def zero_volume(shape,path,volume):
        raise InvalidStepSolid(f'{path}\nBryła ma zerową objętość (0 mm³). Napraw tę część.')

    monkeypatch.setattr(DescriptionCache,'describe',describe)
    monkeypatch.setattr('dsac29.import_validation.orient_positive_solid',zero_volume)
    with pytest.raises(InvalidStepSolid):
        load_step(str(sample))
    folder,summary=analyze_many([str(sample)],tmp_path)
    assert summary['analysis_complete'] is False
    assert summary['invalid_mass_solid_count']==1
    assert summary['liczba_bryl']==3 and summary['masa_calosci_kg']>0
    detail=next(folder.glob('MODELE/*/POMINIETE_BRYLY_MASY.json'))
    excluded,=json.loads(detail.read_text(encoding='utf-8'))
    assert first_name in excluded['sciezka']
    assert '0 mm³' in excluded['powod']
    assert enhance_mass_html(folder,7850)
    assert 'Wynik częściowy' in (folder/'RAPORT_MASY.html').read_text(encoding='utf-8')
    assert 'Wynik częściowy' in (detail.parent/'RAPORT_MASY.html').read_text(encoding='utf-8')


@pytest.mark.parametrize("parallel", ["off", "on"])
def test_unmeasurable_occurrence_is_visible_in_comparison_and_partial_mass(tmp_path, monkeypatch, parallel):
    from pathlib import Path
    import csv
    import json
    from dsac29 import cli
    source = Path(__file__).resolve().parents[1] / 'samples' / 'MODEL_A.step'
    new = tmp_path / 'new.step'
    # Keep one part's outer shell and add the same shell as a reversed void.
    # OCCT can integrate the cancelling shells as 0 or a tiny signed residual.
    data = source.read_bytes()
    marker = b"#15 = MANIFOLD_SOLID_BREP('',#16);"
    assert data.count(marker) == 1
    new.write_bytes(data.replace(marker, b"#15 = BREP_WITH_VOIDS('',#16,(#20000));\n"
                                         b"#20000 = ORIENTED_CLOSED_SHELL('',*,#16,.F.);"))
    monkeypatch.setenv('DSCOMPARE_IMPORT_CACHE', 'on')
    monkeypatch.setenv('DSCOMPARE_CACHE_DIR', str(tmp_path / 'cache'))
    monkeypatch.setenv('DSCOMPARE_PARALLEL_IMPORT', parallel)
    folder, _, error = cli.process(str(source), str(new), str(tmp_path / 'out'),
                                    step=True, diff_step=False, progress=None)
    summary = json.loads((folder / 'PODSUMOWANIE.json').read_text('utf8'))
    assert error is None and summary['main_step_ready']
    assert summary['statuses'] == {'SAME': 3, 'UNCERTAIN': 2}
    assert summary['solids_A'] == summary['solids_B'] == 4
    failed, = [r for r in summary['records'] if r.get('import_side') == 'B']
    name = failed['name_b']
    assert name and failed['verification'] == 'unverified'
    assert summary['mass_B_kg'] is None and summary['mass_A_kg'] > summary['verified_mass_B_kg'] > 0
    assert not summary['analysis_complete'] and not summary['bom_grouping_complete']
    assert 'Masy, BOM' in (folder / 'MASA_MATERIALY.html').read_text('utf8')
    with (folder / 'ZMIANY.csv').open(encoding='utf-8-sig') as file:
        rows = list(csv.DictReader(file, delimiter=';'))
    assert any(r['Nazwa B'] == name and 'objętoś' in r['Uwagi'] for r in rows)
    timing = json.loads((folder / 'CZASY_ANALIZY.json').read_text('utf8'))
    assert timing['import_mode'] == ('rownolegly_dwa_procesy' if parallel == 'on' else 'sekwencyjny')
    from dsac29.import_cache import load_step_persistent
    from dsac29.import_validation import InvalidStepSolid
    with pytest.raises(InvalidStepSolid):
        load_step_persistent(str(new))


def test_closed_solid_zero_integral_recovers_volume_center_and_inertia(monkeypatch):
    import numpy as np
    import pytest
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from dsac29 import cad_properties, geometry

    shape = BRepPrimAPI_MakeBox(10, 20, 30).Shape()
    expected = geometry.describe(shape, 'box', 'box')

    class Integrator:
        VolumeProperties_s = staticmethod(lambda *args: 0.)
        VolumePropertiesGK_s = staticmethod(cad_properties.BRepGProp.VolumePropertiesGK_s)
        SurfaceProperties_s = staticmethod(cad_properties.BRepGProp.SurfaceProperties_s)

    monkeypatch.setattr(cad_properties, 'BRepGProp', Integrator)
    recovered = geometry.describe(shape, 'box', 'box')
    assert recovered.volume == pytest.approx(expected.volume)
    np.testing.assert_allclose(recovered.center, expected.center)
    np.testing.assert_allclose(recovered.inertia, expected.inertia, atol=1e-7)


def test_mass_selection_uses_component_identity_and_individual_volumes():
    from types import SimpleNamespace
    from dsac29.single_mass import mass_tree
    branches = [('ref1', 'Uchwyt'), ('ref2', 'Uchwyt'), ('ref1', 'Uchwyt')]
    parts = [SimpleNamespace(name='Sworzeń', mass_ancestry=[b], volume=v)
             for b, v in zip(branches, [100., 200., 300.])]
    roots = mass_tree(parts, 1000)
    assert [r['name'] for r in roots] == ['Uchwyt', 'Uchwyt']
    assert [[v['part'] for v in r['children']] for r in roots] == [[0, 2], [1]]
    assert sum(v['kg'] for r in roots for v in r['children']) == pytest.approx(0.0006)


def test_mass_tree_survives_cached_import_without_building_a_preview(tmp_path, monkeypatch):
    from pathlib import Path
    from dsac29.mass_batch import analyze_many
    model = Path(__file__).resolve().parents[1] / 'samples' / 'RAMA_REV_03.step'
    monkeypatch.setenv('DSCOMPARE_CACHE_DIR', str(tmp_path / 'cache'))
    monkeypatch.setenv('DSCOMPARE_IMPORT_CACHE', 'on')
    _, cold = analyze_many([str(model)], tmp_path / 'cold', interactive=True)
    folder, warm = analyze_many([str(model)], tmp_path / 'warm', interactive=True)
    item, = warm['selection_models']
    assert item['nodes'][0]['children']
    assert cold['selection_models'] == warm['selection_models']
    assert 'preview' not in item and not list(folder.glob('MASA_3D*.html'))


def test_mass_map_keeps_stable_group_order_and_occurrence_volumes(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from dsac29 import single_mass

    parts = [SimpleNamespace(name=name, volume=vol, path='Z/' + name)
             for name, vol in [('Zaczep', 80), ('Blacha', 20), ('Blacha', 20), ('Zaczep', 81)]]
    monkeypatch.setattr(single_mass, 'load_step', lambda *args, **kwargs: parts)
    monkeypatch.setattr(single_mass, 'geometry_groups', lambda *args: [[0, 3], [2], [1]])
    rows = []
    selection = {}
    _, summary = single_mass.analyze_single('A.step', tmp_path, 1000, preview=False,
                                             rows_out=rows, selection=selection)
    assert [node['group'] for node in selection['nodes']] == [2, 1, 0, 2]
    assert [row[0] for row in rows] == ['Blacha', 'Blacha', 'Zaczep']
    assert json.loads((tmp_path / 'MASA_MAPA.json').read_text()) == [[2], [1], [0, 3]]
    assert rows[-1][1] == 2 and rows[-1][4] == round(161 * 1e-6, 5)
    assert summary['masa_calosci_kg'] == pytest.approx(201 * 1e-6)


def test_batch_escapes_supplier_filenames_in_both_csv_reports(tmp_path, monkeypatch):
    import csv
    from dsac29 import mass_batch, single_mass

    model = tmp_path / '=item.step'
    model.write_bytes(b'placeholder')

    def fake(path, folder, *args, rows_out, **kwargs):
        rows_out.append(['01234', 1, 10., 1., 1., 'x'])
        return folder, dict(liczba_bryl=1, liczba_pozycji=1, masa_calosci_kg=1.,
                            analysis_complete=True, invalid_mass_solid_count=0)

    monkeypatch.setattr(single_mass, 'analyze_single', fake)
    out, _ = mass_batch.analyze_many([str(model)], tmp_path / 'out')
    for filename in ('MASY_CZESCI.csv', 'MASY_PLIKI.csv'):
        with (out / filename).open(encoding='utf-8-sig', newline='') as stream:
            _, row = csv.reader(stream, delimiter=';')
        assert row[0].startswith("'=item.step")
