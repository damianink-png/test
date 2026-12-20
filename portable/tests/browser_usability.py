"""Browser interaction tests with actual Tauri JS listeners and explicit native IPC simulation."""
import json,os,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
demo=Path(__file__).resolve().parent/'fixture';summary=json.loads((demo/'PODSUMOWANIE.json').read_text(encoding='utf8'))
summary['bom_csv']=False
script=r'''window.isTauri=true;window.__fixture=FIXTURE;window.__calls=[];window.__job=null;window.__callbacks={};window.__listeners={};let seq=1;
window.__TAURI_INTERNALS__={metadata:{currentWindow:{label:'main'},currentWebview:{label:'main'}},transformCallback:f=>{const id=seq++;window.__callbacks[id]=f;return id;},unregisterCallback:id=>delete window.__callbacks[id],convertFileSrc:p=>'http://127.0.0.1:8768/artifacts/'+p.split(/[\\/]/).pop(),invoke:async(cmd,args)=>{window.__calls.push({cmd,args});if(cmd==='load_settings')return null;if(cmd==='environment')return {engine_ready:true};if(cmd==='plugin:event|listen'){window.__listeners[args.event]=args.handler;return seq++;}if(cmd==='plugin:dialog|open')return '/test/results';if(cmd==='load_result')return window.__fixture;if(cmd==='artifact_path')return '/test/results/'+args.name;if(cmd==='start_job'){window.__job={id:'job'+seq++,folder:'/test/results',running:true,cancelled:false,events:['Common OCCT'],question:null,result:null,summary:null,error:null};return window.__job;}if(cmd==='poll_job')return window.__job;if(cmd==='cancel_job'){window.__job={...window.__job,running:false,cancelled:true};return null;}if(cmd==='answer_question'){window.__job.question=null;return null;}return null;}};
window.__drop=(paths,x,y)=>{const id=window.__listeners['tauri://drag-drop'];window.__callbacks[id]({payload:{paths,position:{x:x*devicePixelRatio,y:y*devicePixelRatio}}});};
'''.replace('FIXTURE',json.dumps(summary))
def rendered_preview(mass=False):
 template=(Path(__file__).resolve().parents[2]/'review/fix06/dsac29/preview_template.html').read_text(encoding='utf8')
 fixture=(demo/'PODGLAD_KOLOROW_3D.html').read_text(encoding='utf8')
 for key in ('scene','stats'):
  data,_=json.JSONDecoder().raw_decode(fixture.split('const '+key+'=',1)[1].lstrip())
  if mass and key=='scene':
   data=[dict(piece,role='B',status='SAME',part_index=i,record_index=i) for i,piece in enumerate(data[:3])]
  if mass and key=='stats':data['mass_view']=True
  template=template.replace('/*__'+key.upper()+'__*/',json.dumps(data).replace('<',r'\u003c'))
 return template

with sync_playwright() as p:
 browser=p.chromium.launch(headless=True,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 page=browser.new_page(viewport={'width':1280,'height':720},device_scale_factor=1.25);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 def route_artifact(route):
  name=route.request.url.rsplit('/',1)[-1]
  if name in ('BOM_A.html','BOM_B.html'):route.fulfill(body='<html><body><h1>'+name+'</h1><table><tr><td>Osłona</td></tr></table></body></html>',content_type='text/html')
  elif name=='PODGLAD_KOLOROW_3D.html':route.fulfill(body=rendered_preview(),content_type='text/html')
  elif name=='MASA_3D_1.html':route.fulfill(body=rendered_preview(mass=True),content_type='text/html')
  else:route.fulfill(path=str(demo/name),content_type='text/html')
 page.route('**/artifacts/*',route_artifact)
 page.add_init_script(script);page.goto('http://127.0.0.1:8768');page.wait_for_function("window.__listeners['tauri://drag-drop']!==undefined")
 assert page.locator('.rail-bottom > button').all_inner_texts()==['O programie','Ustawienia']
 page.get_by_role('button',name='Porównanie',exact=True).click()
 assert page.locator('aside.rail nav button').count()==2
 assert page.get_by_label('Tolerancja geometryczna',exact=True).count()==1
 assert not page.get_by_label('Tolerancja geometryczna',exact=True).is_visible()
 page.get_by_role('button',name='Ustawienia',exact=True).click()
 page.get_by_text('Eksperymentalne opcje eksportu',exact=True).click()
 assert page.locator('.advanced-export select:visible').count()==2
 page.get_by_text('Eksperymentalne opcje eksportu',exact=True).click()
 expected=['Bez zmian','Bez zmian w detalu','Dodany materiał','Usunięty materiał',
           'Nowe B','Usunięte A','Przesunięte — stare A','Przesunięte — nowe B',
           'Do sprawdzenia — A','Do sprawdzenia — B']
 assert page.locator('.colors label').all_inner_texts()==expected
 assert page.locator('.colors input[type="color"]').count()==10
 page.screenshot(path=str(out/'palette-10.png'))
 page.get_by_role('button',name='Porównanie',exact=True).click()
 def drop(paths,role):
  box=page.locator('[data-drop-role="'+role+'"]').bounding_box();assert box
  page.evaluate('(v)=>window.__drop(v.paths,v.x,v.y)',{'paths':paths,'x':box['x']+box['width']/2,'y':box['y']+box['height']/2});page.wait_for_timeout(100)
 drop(['C:\\Modele\\Osłona A.STEP'],'a');drop(['D:\\Modele\\Osłona B.stp'],'b')
 assert 'Osłona A.STEP' in page.locator('[data-drop-role=a]').inner_text();assert 'Osłona B.stp' in page.locator('[data-drop-role=b]').inner_text()
 drop(['C:\\bad.exe'],'a');assert page.get_by_role('alert').is_visible();page.get_by_label('Zamknij komunikat').click()
 compare_button=page.get_by_role('button',name='Porównaj rewizje',exact=True).bounding_box()
 new_button=page.get_by_role('button',name='Nowe porównanie',exact=True).bounding_box()
 assert compare_button and new_button
 assert new_button['y'] >= compare_button['y'] + compare_button['height'] - 1, 'Nowe porównanie must be below Porównaj rewizje'
 assert abs(new_button['x']-compare_button['x']) < 20, 'Comparison actions must share a column'
 page.screenshot(path=str(out/'compare-1280.png'))
 page.get_by_role('button',name='Nowe porównanie',exact=True).click();assert 'Wybierz model A' in page.locator('[data-drop-role=a]').inner_text()
 page.get_by_role('button',name='Masa części',exact=True).click();drop(['C:\\A.step','C:\\A.step','D:\\B.step'],'mass');assert page.locator('.file-list li').count()==2
 drop([f'part{i}.step' for i in range(499)],'mass')
 assert '500' in page.get_by_role('alert').inner_text(timeout=3000)
 assert page.locator('.file-list li').count()==2
 page.get_by_label('Zamknij komunikat').click()
 page.get_by_role('button',name='Oblicz masę',exact=True).click()
 page.evaluate("window.__job={...window.__job,running:false,result:{ok:true,podsumowanie:{masa_calosci_kg:44.931862,liczba_plikow:2,liczba_bryl:553,gestosc_kg_m3:7850,selection_models:[{name:'Uchwyt.step',preview:'MASA_3D_1.html',nodes:[{name:'Wspornik',children:[{name:'Tuleja',group:4,part:0,kg:40},{name:'Tuleja',group:4,part:2,kg:3.931862}]},{name:'Pokrywa',part:1,kg:1}]}]}}}")
 page.get_by_label('Wynik obliczenia masy').wait_for();assert '44,932' in page.get_by_label('Wynik obliczenia masy').inner_text()
 work=page.get_by_role('region',name='Wybór części do obliczenia masy')
 frame=page.frame_locator('.scene iframe')
 def inspected_parts():
  return frame.locator('body').evaluate('()=>Array.from(massInspect)')
 branch=work.get_by_role('button',name='Pokaż podzłożenie w 3D · Wspornik')
 branch.click()
 frame.locator('#treeCount').get_by_text('2/3',exact=True).wait_for(state='attached')
 assert inspected_parts()==[0,2] and branch.get_attribute('aria-pressed')=='true'
 assert work.locator('.part-caption').inner_text()=='Wspornik · 2 szt.'
 work.get_by_role('button',name='Rozwiń Wspornik').click()
 copies=work.get_by_role('checkbox',name='Tuleja',exact=True)
 copies.first.uncheck()
 assert copies.last.is_checked() and work.locator('header strong').inner_text()=='4,931862 kg'
 assert work.get_by_role('checkbox',name='Uchwyt.step',exact=True).evaluate('n=>n.indeterminate')
 # An excluded occurrence remains inspectable independently of the mass selection.
 work.get_by_role('button',name='Pokaż w 3D Tuleja · nr 1').click()
 frame.locator('#treeCount').get_by_text('1/3',exact=True).wait_for(state='attached')
 assert work.locator('.part-caption').inner_text()=='Tuleja · nr 1'
 assert work.locator('.node-name').get_by_text('Tuleja · nr 1',exact=True).count()==1
 work.get_by_text('Widok',exact=True).click()
 work.get_by_role('button',name='Góra',exact=True).click()
 work.get_by_role('button',name='Pełny ekran',exact=True).click()
 work.locator('.scene.maximized').wait_for()
 work.get_by_role('button',name='Zakończ pełny ekran',exact=True).click()
 assert not copies.first.is_checked() and work.locator('header strong').inner_text()=='4,931862 kg'
 frame.locator('body').evaluate("""() => {
    window.massCommands = [];
    window.addEventListener('message', e => {
      if (e.data?.action === 'massSelection') window.massCommands.push(e.data.excluded);
    });
 }""")
 work.get_by_role('button',name='Pokaż całe złożenie').click()
 assert not copies.first.is_checked()
 frame.locator('#treeCount').get_by_text('3/3',exact=True).wait_for(state='attached')
 work.get_by_role('button',name='Tylko wliczane').click()
 frame.locator('#treeCount').get_by_text('2/3',exact=True).wait_for(state='attached')
 selection_messages=frame.locator('body').evaluate('()=>window.massCommands')
 assert selection_messages==[[],[0]], selection_messages
 copies.first.check()
 frame.locator('#treeCount').get_by_text('3/3',exact=True).wait_for(state='attached',timeout=4000)
 copies.first.uncheck()
 frame.locator('#treeCount').get_by_text('2/3',exact=True).wait_for(state='attached',timeout=4000)
 branch.click()
 frame.locator('#treeCount').get_by_text('2/3',exact=True).wait_for(state='attached')
 assert inspected_parts()==[0,2]
 assert not copies.first.is_checked() and work.locator('header strong').inner_text()=='4,931862 kg'
 work.get_by_role('button',name='Zaznacz wszystkie').click()
 assert copies.first.is_checked()
 work.get_by_role('button',name='Pokaż w 3D Tuleja · nr 3').click()
 assert work.locator('.part-caption').inner_text()=='Tuleja · nr 3'
 work.get_by_role('button',name='Pokaż całe złożenie').click()
 frame.locator('#treeCount').get_by_text('3/3',exact=True).wait_for(state='attached')
 work.get_by_label('Grupuj powtarzające się części').check()
 work.get_by_role('button',name='Pokaż grupę w 3D · Tuleja').click()
 frame.locator('#treeCount').get_by_text('2/3',exact=True).wait_for(state='attached')
 assert inspected_parts()==[0,2]
 work.get_by_role('button',name='Pokaż całe złożenie').click()
 frame.locator('#treeCount').get_by_text('3/3',exact=True).wait_for(state='attached')
 work.get_by_role('button',name='Rozwiń Tuleja',exact=True).click()
 work.get_by_role('button',name='Materiał Tuleja · grupa').click()
 work.locator('form select').select_option(label='Aluminium 6061')
 work.get_by_role('button',name='Zastosuj',exact=True).click()
 assert 'Tuleja · 2 szt.' in work.inner_text()
 adjusted=work.locator('header strong').inner_text()
 assert adjusted!='44,931862 kg'
 page.get_by_role('button',name='Porównanie',exact=True).click()
 page.get_by_role('button',name='Masa części',exact=True).click()
 assert work.get_by_role('button',name='Zwiń Tuleja',exact=True).is_visible()
 assert work.locator('header strong').inner_text()==adjusted
 with page.expect_download() as downloaded:work.get_by_role('button',name='Eksport wyboru CSV').click()
 assert ';2;"Aluminium 6061";2700' in downloaded.value.path().read_text(encoding='utf-8-sig')
 assert 'masa_calosci_kg' not in page.locator('main').inner_text();page.get_by_role('button',name='Raport bazowy HTML').click()
 assert page.evaluate("window.__calls.some(c=>c.cmd==='open_artifact'&&c.args.name==='RAPORT_MASY.html')")
 page.screenshot(path=str(out/'mass-1280.png'))
 page.get_by_role('button',name='Otwórz wyniki',exact=True).click();assert page.get_by_role('heading',name='Wyniki porównania',exact=True).is_visible();assert page.get_by_label('Wyniki porównania').count()==1;assert page.locator('aside.rail nav button').count()==2;assert page.locator('iframe').count()==0
 page.get_by_role('button',name='Do sprawdzenia 1').click()
 assert page.locator('.match').count()==1 and 'Do kontroli B' in page.locator('.match').inner_text()
 page.get_by_role('button',name='Pokaż parę A/B').click()
 pair=page.frame_locator('.pair-dialog iframe')
 pair.get_by_text('Widok pary A/B · Do kontroli B',exact=True).wait_for()
 assert pair.locator('#treeCount').inner_text()=='2/13'
 canvas=pair.locator('#cad')
 def pair_view():
  # Compare the real camera matrix and pixels at the same mouse position.
  page.mouse.move(1,1)
  matrix=canvas.evaluate("""async el => {
    await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
    const gl=el.getContext('webgl'), program=gl.getParameter(gl.CURRENT_PROGRAM);
    return Array.from(gl.getUniform(program,gl.getUniformLocation(program,'mat')));
  }""")
  assert len(matrix)==16 and any(matrix)
  return matrix,canvas.screenshot(animations="disabled")
 opening=pair_view()
 pair.get_by_role('button',name='Dopasuj widoczne').click()
 assert pair_view()==opening, 'Opening a pair must already fit its visible geometry'
 pair.get_by_role('button',name='Pokaż wszystko',exact=True).click()
 assert pair.locator('#treeCount').inner_text()!='2/13'
 pair.locator('#cad').evaluate("el=>el.dataset.loadedOnce='yes'")
 page.get_by_role('button',name='Wróć do wyników').click()
 assert page.locator('.match').count()==1
 page.get_by_role('button',name='Pokaż parę A/B').click()
 assert pair.locator('#cad').get_attribute('data-loaded-once')=='yes'
 pair.get_by_text('Widok pary A/B · Do kontroli B',exact=True).wait_for()
 page.get_by_role('button',name='Wróć do wyników').click()
 page.get_by_role('button',name='Zamknij listę').click()
 assert page.get_by_text('Eksportuj',exact=True).count()==0
 page.get_by_role('button',name='BOM A · HTML',exact=True).click();assert page.evaluate("window.__calls.some(c=>c.cmd==='open_artifact'&&c.args.name==='BOM_A.html')")
 page.get_by_role('button',name='BOM B · HTML',exact=True).click();assert page.evaluate("window.__calls.some(c=>c.cmd==='open_artifact'&&c.args.name==='BOM_B.html')")
 assert page.locator('iframe:visible').count()==0
 page.screenshot(path=str(out/'results-1280.png'))
 page.get_by_role('button',name='Otwórz podgląd 3D').click()
 assert page.evaluate("window.__calls.some(c=>c.cmd==='open_artifact'&&c.args.name==='PODGLAD_KOLOROW_3D.html')")
 assert page.locator('iframe:visible').count()==0;page.screenshot(path=str(out/'preview-link-1280.png'))
 for width,height in [(1920,1080),(1366,768),(1024,600),(800,600),(640,480),(480,360)]:
  page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(100)
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),('preview overflow',width,page.evaluate('document.documentElement.scrollWidth'))
 page.get_by_role('button',name='Nowe porównanie',exact=True).click();page.wait_for_timeout(900);assert page.get_by_role('heading',name='Porównaj modele',exact=True).is_visible();assert page.locator('iframe').count()==0
 for width,height in [(1366,768),(1024,600),(640,480),(480,360)]:
  page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(100);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),('compare overflow',width)
 page.screenshot(path=str(out/'compare-480.png'));page.set_viewport_size({'width':1280,'height':720})
 drop(['A.step','B.step'],'a');page.get_by_role('button',name='Porównaj rewizje',exact=True).click();assert page.get_by_role('button',name='Nowe porównanie',exact=True).is_disabled()
 page.evaluate("window.__job.progress={phase:'Szukanie wyrównania',stage:'align',tekst:'Wyrównanie: hipoteza 2/12',completed:7,total:17,stage_started_ms:Date.now()-4000}")
 page.locator('li[aria-current=step]').get_by_text('Wyrównanie',exact=True).wait_for()
 assert page.get_by_label('Postęp analizy').get_by_text('7 / 17').is_visible()
 page.evaluate("window.__job.question={token:'t',unresolved:true,material_unverified:false,translation_mm:[0,0,0],reason:'No anchor',unverified_A:0,unverified_B:0}")
 page.get_by_role('alertdialog').wait_for();assert 'Automatyczne wyrównanie niepotwierdzone' in page.get_by_role('alertdialog').inner_text();assert page.locator('.translation').count()==0
 page.screenshot(path=str(out/'alignment-unresolved.png'))
 assert page.get_by_role('button',name='Szukaj dokładniej',exact=True).count()==0
 assert page.get_by_role('button',name='Wyrównaj modele',exact=True).count()==0
 page.get_by_role('button',name='Oryginalne położenie',exact=True).click()
 page.wait_for_function("window.__calls.some(c=>c.cmd==='answer_question'&&c.args.token==='t'&&c.args.decision==='original')")
 page.get_by_role('alertdialog').wait_for(state='hidden')
 page.evaluate("window.__job.question={token:'t-final',unresolved:true,search_failed:true,material_unverified:false,translation_mm:[0,0,0],reason:'Expanded search unverified',unverified_A:0,unverified_B:0}")
 page.get_by_role('alertdialog').wait_for()
 assert page.get_by_role('button',name='Szukaj dokładniej',exact=True).count()==0
 page.get_by_role('button',name='Oryginalne położenie',exact=True).click()
 # Unconfirmed surface evidence remains visible for diagnosis, but cannot
 # bypass engine validation. Include rotation-only poses (zero translation).
 page.get_by_role('alertdialog').wait_for(state='hidden')
 page.evaluate("window.__job.question={token:'surface-pose',unresolved:false,translation_mm:[0,0,0],rotation_deg:90,surface_anchor_count:16,surface_parts_a:8,surface_parts_b:8,reason:'preserved_native_faces'}")
 page.get_by_role('alertdialog').wait_for()
 assert '16 zachowanych powierzchniach' in page.get_by_role('alertdialog').inner_text()
 assert '90.0000°' in page.get_by_role('alertdialog').inner_text()
 assert page.locator('.translation').count()==1
 assert not page.evaluate("window.__calls.some(c=>c.cmd==='answer_question'&&c.args.token==='surface-pose')")
 page.screenshot(path=str(out/'alignment-surface-rotation.png'))
 assert page.get_by_role('button',name='Wyrównaj modele',exact=True).count()==0
 page.get_by_role('button',name='Przerwij',exact=True).click()
 page.wait_for_function("window.__calls.some(c=>c.cmd==='answer_question'&&c.args.token==='surface-pose'&&c.args.decision==='cancel')")
 page.get_by_role('alertdialog').wait_for(state='hidden')
 # A B-Rep proposal retained when the search budget expires can be applied.
 page.evaluate("window.__job.question={token:'budget-pose',unresolved:false,search_budget_exhausted:true,translation_mm:[-130,-280,-410],reason:'42/48 par B-Rep'}")
 page.get_by_role('alertdialog').wait_for()
 assert '-410.0000' in page.locator('.translation').inner_text()
 page.get_by_role('button',name='Wyrównaj modele',exact=True).click()
 page.wait_for_function("window.__calls.some(c=>c.cmd==='answer_question'&&c.args.token==='budget-pose'&&c.args.decision==='align')")
 page.get_by_role('alertdialog').wait_for(state='hidden')
 # Material uncertainty must never require a user decision or show the old modal.
 page.evaluate("window.__job.question={token:'material-case',unresolved:false,material_unverified:true,translation_mm:[0,0,0],reason:'INVALID_BREP_AFTER_REPAIR',unverified_A:2,unverified_B:2}")
 page.wait_for_function("window.__calls.some(c=>c.cmd==='answer_question'&&c.args.token==='material-case'&&c.args.decision==='review')",timeout=5000)
 assert page.get_by_role('alertdialog').count()==0
 assert 'Niepełna analiza geometrii' not in page.locator('body').inner_text()
 assert 'Raport częściowy jest tworzony automatycznie.' in page.locator('main').inner_text()
 page.evaluate("window.__job={...window.__job,running:false,summary:window.__fixture}")
 page.get_by_role('heading',name='Wyniki porównania',exact=True).wait_for(timeout=5000)
 assert page.get_by_label('Postęp analizy').count()==0
 assert page.get_by_label('Wyniki porównania').count()==1
 page.get_by_role('button',name='Nowe porównanie',exact=True).click();page.wait_for_timeout(200)
 assert page.get_by_label('Wyniki porównania').count()==0
 idle_count=page.evaluate("window.__calls.filter(c=>c.cmd==='poll_job').length")
 page.wait_for_timeout(1650)
 idle_delta=page.evaluate("window.__calls.filter(c=>c.cmd==='poll_job').length")-idle_count
 # A small job can already be finished when start_job returns its first snapshot.
 page.evaluate("""() => {
   const api=window.__TAURI_INTERNALS__, invoke=api.invoke;
   api.invoke=async (cmd,args) => {
     const value=await invoke(cmd,args);
     if(cmd!=='start_job')return value;
     return window.__job={...value,running:false,summary:window.__fixture};
   };
 }""")
 drop(['old.step','new.step'],'a')
 page.get_by_role('button',name='Porównaj rewizje',exact=True).click()
 page.get_by_label('Wyniki porównania',exact=True).wait_for(timeout=4000)
 assert idle_delta==0, f'Unnecessary idle poll_job calls: {idle_delta}'
 assert not errors,errors
 print('USABILITY_BROWSER_PASS: native SDK drop events at 125% DPI, A/B and batch drops, dedup/rejection, formatted mass, HTML BOM routing, inline results/external HTML 3D, fresh comparison/stale job reset, 480–1920px layouts, unresolved alignment, automatic partial report, correct new-comparison placement, active-job guard',flush=True)
 # Exercise the shipped WebGL template with the existing paired scene fixture.
 view=browser.new_page(viewport={'width':1280,'height':720})
 view.set_content(rendered_preview())
 view.get_by_role('button',name='Pokaż wszystko',exact=True).click()
 baseline=view.locator('#treeCount').inner_text()
 leaf=view.locator('.tree-leaf').first
 # Observe the actual selection-overlay draw, including any later animation frames.
 view.evaluate("""() => {window.yellowDraws=0;const proto=WebGLRenderingContext.prototype;
 const original=proto.uniform3fv;proto.uniform3fv=function(loc,rgb,...args){
 if(rgb[0]===1&&rgb[1]===.86&&rgb[2]===.20)window.yellowDraws++;
 return original.call(this,loc,rgb,...args);};}""")
 leaf.evaluate("row=>{for(let node=row.parentElement;node;node=node.parentElement){if(node.tagName==='DETAILS')node.open=true;}}")
 # Count actual DOM writes, including attempts to set the same value again.
 view.evaluate("""() => {
    window.treeWrites=0; window.treePasses=0;
    new MutationObserver(changes=>window.treePasses+=changes.length)
      .observe(document.querySelector('#treeCount'),{childList:true});
    new MutationObserver(changes=>window.treeWrites+=changes.length)
      .observe(document.querySelector('#tree'),{subtree:true,attributes:true,attributeFilter:['aria-selected']});
 }""")
 leaf.click()
 view.wait_for_function('window.yellowDraws>0')
 assert leaf.get_attribute('aria-selected')=='true'
 assert view.evaluate('window.treeWrites')==1
 view.evaluate('window.treePasses=0')
 view.get_by_role('button',name='Pokaż parę A/B').click()
 assert view.evaluate('window.treePasses')==1
 assert view.evaluate('window.treeWrites')==1
 assert view.locator('#treeCount').inner_text()!=baseline
 assert view.locator('.tree-leaf input:checked').count()==int(view.locator('#treeCount').inner_text().split('/')[0])
 draws=view.evaluate('window.yellowDraws')
 view.get_by_role('button',name='Góra',exact=True).click()
 view.evaluate('new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))')
 assert view.evaluate('window.yellowDraws')==draws
 search=view.get_by_role('searchbox',name='Szukaj części')
 search.fill('---brak---')
 assert view.locator('#treeNone').is_visible()
 back=view.get_by_role('button',name='Wróć do złożenia')
 bounds=back.bounding_box()
 assert bounds and bounds['y']+bounds['height']<=720
 view.evaluate('window.treePasses=0')
 back.click()
 assert view.evaluate('window.treePasses')==1
 assert view.evaluate('window.treeWrites')==2
 assert not view.locator('.tree-leaf input:not(:checked)').count()
 assert search.input_value()==''
 assert view.locator('#treeCount').inner_text()==baseline
 assert not view.locator('.tree-leaf.selected').count()
 # Inspect the values the GPU actually receives, in overlay and split mode.
 # The fixture has 7 old parts, of which 3 are coincident, and 6 new parts.
 view.evaluate("""() => {
    const gl=document.querySelector('#cad').getContext('webgl'), draw=gl.drawArrays.bind(gl);
    const program=gl.getParameter(gl.CURRENT_PROGRAM);
    const location=name=>gl.getUniformLocation(program,name);
    const alpha=location('opacity'), plane=location('clipPlane'), placement=location('placement');
    gl.drawArrays=(...args)=>{
      window.draws.push({alpha:gl.getUniform(program,alpha),
        plane:[...gl.getUniform(program,plane)],offset:gl.getUniform(program,placement)[12],
        viewport:gl.getParameter(gl.VIEWPORT)[0]});
      return draw(...args);
    };
    window.draws=[];
 }""")
 def draw_state(layout, original=False, axis='off'):
  return view.evaluate("""async ([layout,original,axis]) => {
   await new Promise(requestAnimationFrame);
   window.draws=[];
   const set=(id,field,value)=>{
     const el=document.getElementById(id);
     el[field]=value;
     el.dispatchEvent(new Event('change'));
   };
   set('layout','value',layout);
   set('original','checked',original);
   set('sectionAxis','value',axis);
   await new Promise(requestAnimationFrame);
   return window.draws;
  }""", [layout, original, axis])
 def transparent(draw):
  return abs(draw['alpha']-.4)<1e-6
 overlay=draw_state('overlay')
 assert len(overlay)==10 and all(d['alpha']==1 for d in overlay[:6])
 assert all(transparent(d) for d in overlay[6:])
 assert all(d['plane']==[0,0,0,1] and d['offset']==0 for d in overlay)
 split=draw_state('split',axis='1')
 assert len(split)==13 and all(d['plane'][:3]==[0,1,0] for d in split)
 assert all(d['viewport']==0 and transparent(d) for d in split[:7])
 assert all(d['viewport']>0 and d['alpha']==1 for d in split[7:])
 original=draw_state('overlay',original=True,axis='0')
 assert len(original)==13 and all(d['plane'][:3]==[1,0,0] for d in original)
 assert all(d['offset']!=0 for d in original[:6])
 assert all(d['offset']==0 and transparent(d) for d in original[6:])
 assert draw_state('overlay')==overlay
 view.close()
 print('PAIR_VIEW_AND_SHOW_ALL_PASS',flush=True)
 browser.close()
