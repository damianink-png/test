"""Analiza jednego modelu STEP: liczba brył, ilości części i masy z zadanej gęstości."""
from __future__ import annotations
import html
import json
from pathlib import Path
from .import_cache import load_step_persistent as load_step
from .name_encoding import repair_polish_name
from .report import _bill_row, write_csv, geometry_groups

CSV_HEADERS = ['Nazwa części', 'Ilość', 'Objętość jednej sztuki [mm³]',
               'Masa jednej sztuki [kg]', 'Masa łączna [kg]', 'Ścieżka w złożeniu']

def mass_tree(solids, density, groups=()):
    """Emit branches in STEP order, preserving distinct occurrence labels."""
    roots = []
    branches = {}
    group_by_part = {part: group for group, parts in enumerate(groups) for part in parts}
    for index, solid in enumerate(solids):
        children = roots
        path = ()
        for entry, name in getattr(solid, 'mass_ancestry', ()):
            path += (entry,)
            if path not in branches:
                branch = {'name': repair_polish_name(name), 'children': []}
                children.append(branch)
                branches[path] = branch['children']
            children = branches[path]
        leaf = {'name': repair_polish_name(solid.name), 'part': index, 'kg': solid.volume * density * 1e-9}
        if index in group_by_part:
            leaf['group'] = group_by_part[index]
        children.append(leaf)
    return roots


def analyze_single(path, folder, density=7850.0, progress=None, preview=True,max_solids=20000,rows_out=None, selection=None, preview_path=None):
    if not (0 < float(density) <= 25000):
        raise ValueError('Gęstość musi być dodatnia i nie przekraczać 25 000 kg/m³')
    path = Path(path)
    if progress: progress('Odczytywanie geometrii STEP...')
    import_stats={}
    solids = load_step(str(path), progress=progress,diagnostics=import_stats,max_solids=max_solids,partial_mass=True)
    if progress: progress('Obliczanie mas i przygotowywanie zestawienia...')
    groups=geometry_groups(solids,progress)
    pairs=[(_bill_row(solids,density,ids),ids) for ids in groups]
    pairs.sort(key=lambda pair:(pair[0][0],pair[0][2]))
    rows=[row for row,_ in pairs]
    ordered_groups=[ids for _,ids in pairs]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for old_name in ('ZAKRES_IMPORTU.txt','UWAGI_SCENA.txt'):
        (folder/old_name).unlink(missing_ok=True)
    (folder/'MASA_MAPA.json').write_text(json.dumps(ordered_groups),encoding='utf-8')
    write_csv(folder/'MASY_CZESCI.csv', CSV_HEADERS, rows)
    total = sum(x.volume*density*1e-9 for x in solids)
    omitted_solids=import_stats.get('invalid_mass_solids',[])
    complete=not omitted_solids and not import_stats.get('faces_outside_solids')
    summary = {'analysis_complete':complete,'invalid_mass_solid_count':len(omitted_solids),'import_diagnostics':import_stats,'plik': str(path), 'gestosc_kg_m3': density,
               'liczba_bryl': len(solids), 'liczba_pozycji': len(rows),
               'masa_calosci_kg': round(total, 6)}
    (folder/'PODSUMOWANIE_MASY.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    def number(x, digits=4): return f'{x:.{digits}f}'.replace('.', ',')
    body=''.join('<tr>' + ''.join('<td>'+html.escape(number(v) if isinstance(v,float) else str(v))+'</td>' for v in row[:5])+'</tr>' for row in rows)
    page=f'''<!doctype html><html lang="pl"><head><meta charset="utf-8"><title>DS Compare — analiza masy</title>
<style>body{{background:#10141b;color:#f0f3f7;font:14px Segoe UI,Arial,sans-serif;max-width:1300px;margin:36px auto;padding:0 22px}}
table{{width:100%;border-collapse:collapse}}th,td{{border-bottom:1px solid #344254;padding:11px;text-align:left}}th{{background:#243040}}
.card{{background:#1b2430;padding:22px;border-radius:12px;margin:24px 0}}</style></head><body>
<h1>DS Compare — analiza masy jednego modelu</h1><div class="card"><p><b>Model:</b> {html.escape(path.name)}</p>
<p><b>Liczba brył:</b> {len(solids)} &nbsp; <b>Pozycji BOM:</b> {len(rows)}</p>
<p><b>Masa całkowita:</b> {number(total,3)} kg &nbsp; <b>Gęstość:</b> {number(density,1)} kg/m³</p>
<small>Masy wyliczono z objętości brył i jednej zadanej gęstości. Nie odczytano materiałów z ZW3D.</small></div>
<table><thead><tr>{''.join('<th>'+html.escape(h)+'</th>' for h in CSV_HEADERS[:5])}</tr></thead><tbody>{body}</tbody></table></body></html>'''
    if import_stats.get('faces_outside_solids'):
        warning=f"Pominięto {import_stats['faces_outside_solids']} powierzchni poza bryłami SOLID. Masa dotyczy wyłącznie wczytanych brył."
        page=page.replace('<body>','<body><p role="alert">'+html.escape(warning)+'</p>',1)
        (folder/'ZAKRES_IMPORTU.txt').write_text(warning,encoding='utf-8')
    details_path=folder/'POMINIETE_BRYLY_MASY.json'
    if omitted_solids:
        warning=f"Wynik częściowy. Obliczono masę wczytanych brył. Pominięte bryły: {len(omitted_solids)}."
        details_path.write_text(json.dumps(omitted_solids, ensure_ascii=False, indent=2), encoding='utf-8')
        page=page.replace('<body>','<body><p role="alert">'+html.escape(warning)
                          +' <a href="POMINIETE_BRYLY_MASY.json">Lista brył i przyczyny</a></p>',1)
        if progress:progress(warning)
    else:
        details_path.unlink(missing_ok=True)
    from .report_view import enhance_mass_report
    page=enhance_mass_report(page)
    (folder/'RAPORT_MASY.html').write_text(page, encoding='utf-8')
    if progress: progress(f'Gotowe: {len(solids)} brył, {len(rows)} pozycji, {total:.3f} kg')
    if selection is not None:
        selection['nodes'] = mass_tree(solids, density, ordered_groups)
        if preview_path is not None:
            from .preview3d import create_preview
            from .compare import Record
            try:
                if progress: progress('Tworzenie podglądu 3D modelu '+path.name)
                records = [Record(None, i, 'SAME', 'Masa') for i in range(len(solids))]
                create_preview(preview_path, records, [], solids, progress=progress, mass_view=True)
                selection['preview'] = preview_path.name
            except Exception as exc:
                selection['preview_error'] = str(exc)
                if progress: progress('Masa została obliczona. Podgląd 3D niedostępny: '+str(exc))
    if preview:
        from .scene42 import make_result_scene
        from .compare import Record
        try:make_result_scene([],solids,[Record(None,i,'SAME','Masa') for i in range(len(solids))],folder,progress=progress)
        except Exception as exc:
            (folder/'UWAGI_SCENA.txt').write_text(str(exc),encoding='utf-8')
            if progress:progress('Raport masy gotowy; podgląd niedostępny: '+str(exc))
    if rows_out is not None:rows_out.extend(rows)
    return folder, summary
