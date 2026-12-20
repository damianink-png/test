<script lang="ts">
  import {tick} from 'svelte';
  import {Box, ChevronRight, Eye, Layers, Maximize, Pencil} from '@lucide/svelte';
  import {asset, call} from './api';
  import {indexModel, selectionTotals, selectedCsv, massKg, newMassView, type Material, type TreeRow, type MassModel} from './massSelection';
  let {models,folder,onreport,base,materials,view=$bindable(),adjustedMass=$bindable(),partial=false,excluded=$bindable()}:
    {models:MassModel[];folder:string;onreport:()=>void;base:Material;materials:Material[];view:ReturnType<typeof newMassView>;adjustedMass:number|null;partial?:boolean;excluded:Set<string>}=$props();
  const active=$derived(view.active);
  let whole=$state(false), editing=$state<TreeRow|null>(null), materialName=$state(''), density=$state<number|undefined>();
  let scene=$state<HTMLElement>(), maximized=$state(false), compact=$state(false);
  let picked=$state<number|null>(null), inspected=$state<number|null>(null), canInspect=$state(false);
  let inspectedBranch=$state<{id:string;name:string;count:number;bundle:boolean}|null>(null), canInspectBranch=$state(false);
  let viewer=$state<HTMLIFrameElement>(), url=$state(''), previewError=$state(''), ready=$state(false);
  const indexed=$derived(models.map((m,i)=>indexModel(m,i,view.grouped)));
  const totals=$derived(indexed.map(m=>selectionTotals(m.leaves,excluded,base.density,view.overrides)));
  const totalKg=$derived(totals.reduce((sum,m)=>sum+m.kg[m.kg.length-1],0));
  const totalCount=$derived(totals.reduce((sum,m)=>sum+m.count[m.count.length-1],0));
  const format=new Intl.NumberFormat('pl-PL',{maximumFractionDigits:6});
  const current=$derived(indexed[active]);
  $effect(()=>{adjustedMass=totals.reduce((sum,m)=>sum+m.allKg,0);});
  function edit(row:TreeRow){
    const material=view.overrides.get(current.leaves[row.first].key)??base;
    editing=row;materialName=material.name;density=material.density;
  }
  function applyMaterial(reset=false){
    if(!editing)return;
    const updated=new Map(view.overrides);
    let material:Material|undefined;
    if(!reset){
      if(typeof density!=='number' || !Number.isFinite(density) || density<=0 || density>25000)return;
      material={name:materialName.trim()||'Własny',density};
    }
    for(let i=editing.first;i<editing.end;i++){
      const key=current.leaves[i].key;
      if(material)updated.set(key,material);
      else updated.delete(key);
    }
    view.overrides=updated;editing=null;
  }
  $effect(()=>{
    const file=models[active]?.preview, currentFolder=folder;
    let live=true;
    url=''; previewError=''; ready=false; whole=false;editing=null; picked=null; inspected=null; inspectedBranch=null; canInspectBranch=false; canInspect=false; compact=false;
    if(file) call<string>('artifact_path',{folder:currentFolder,name:file})
      .then(p=>{if(live)url=asset(p)}).catch(e=>{if(live)previewError=String(e)});
    return ()=>{live=false};
  });
  function receive(event:MessageEvent){
    if(!viewer || event.source!==viewer.contentWindow)return;
    if(event.data?.type==='dscompare:ready'){ready=true;canInspect=event.data.massInspect===true;canInspectBranch=event.data.massInspectBranch===true;compact=event.data.massCamera===true;}
    if(event.data?.type==='dscompare:selected'){
      const id=event.data.record_index;
      picked=Number.isInteger(id) && current.names.has(id) ? id : null;
    }
  }
  $effect(()=>{
    if(ready && viewer) viewer.contentWindow?.postMessage({type:'dscompare:command',action:'massSelection',compactCamera:compact,
      excluded:whole?[]:current.leaves.filter(p=>excluded.has(p.key)).map(p=>p.part)},'*');
  });
  function inspect(part:number|null){
    if(!canInspect || !viewer)return;
    inspected=part; inspectedBranch=null; picked=null;
    viewer.contentWindow?.postMessage({type:'dscompare:command',action:'massInspect',part},'*');
  }
  function inspectBranch(row:TreeRow){
    const target=viewer?.contentWindow;
    if(!canInspectBranch || !target)return;
    const parts=current.leaves.slice(row.first,row.end).map(leaf=>leaf.part);
    inspected=null; picked=null;
    inspectedBranch={id:row.id,name:row.name,count:parts.length,bundle:!!row.bundle};
    target.postMessage({type:'dscompare:command',action:'massInspect',parts},'*');
  }
  async function assembly(all:boolean){
    whole=all; inspected=null; inspectedBranch=null; picked=null;
    const target=viewer?.contentWindow;
    // Let the selection effect update the hidden parts before fitting the camera.
    await tick();
    if(!target || target!==viewer?.contentWindow || inspected!==null || inspectedBranch)return;
    if(canInspect)target?.postMessage({type:'dscompare:command',action:'massInspect',part:null},'*');
    else target?.postMessage({type:'dscompare:command',action:'all'},'*');
  }
  function camera(value:string){
    viewer?.contentWindow?.postMessage({type:'dscompare:command',action:'massCamera',view:value},'*');
  }
  async function fullscreen(){
    if(document.fullscreenElement){await document.exitFullscreen();return;}
    if(maximized){maximized=false;return;}
    try{if(!scene?.requestFullscreen)throw Error();await scene.requestFullscreen();}
    catch{maximized=true;}
  }
  function toggle(row:TreeRow,include:boolean){
    const next=new Set(excluded);
    for(let i=row.first;i<row.end;i++){
      const key=current.leaves[i].key;
      if(include)next.delete(key);else next.add(key);
    }
    whole=false;excluded=next;
  }
  function saveCsv(){
    const href=URL.createObjectURL(new Blob([selectedCsv(models,excluded,partial,base,view.overrides,view.grouped)],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');
    link.href=href; link.download='Masa_zaznaczonych_czesci.csv'; link.click();
    setTimeout(()=>URL.revokeObjectURL(href),30000);
  }
  function excludePicked(){
    if(picked!==null){whole=false;excluded=new Set([...excluded,active+'/'+picked]);picked=null;}
  }
  function disclose(key:string){
    const next=new Set(view.expanded);
    if(next.has(key))next.delete(key);else next.add(key);
    view.expanded=next;
  }
</script>

<svelte:window onmessage={receive} onkeydown={e=>{if(e.key==='Escape')maximized=false}}/>
<svelte:document onfullscreenchange={()=>maximized=!!document.fullscreenElement}/>
{#snippet branch(row:TreeRow,depth=0)}
  {@const key=active+'/'+row.id}
  {@const selected=totals[active].count[row.end]-totals[active].count[row.first]}
  {@const open=row===current.root ? !view.expanded.has(key) : view.expanded.has(key)}
  {@const leaf=row.children.length ? null : current.leaves[row.first]}
  {@const assigned=leaf && view.overrides.get(leaf.key)}
  <li><div class="node" class:inspected={leaf ? inspected===leaf.part : inspectedBranch?.id===row.id}>
    <input type="checkbox" aria-label={row.name} checked={selected===row.end-row.first} indeterminate={selected>0&&selected<row.end-row.first} onchange={e=>toggle(row,e.currentTarget.checked)}/>
    <div class="node-name" style:padding-left={Math.min(depth,5)*0.45+'rem'}>
      {#if row.children.length}<button class="twisty" aria-label={(open?'Zwiń ':'Rozwiń ')+row.name} aria-expanded={open} onclick={()=>disclose(key)}><ChevronRight size={16} style={open?'transform:rotate(90deg)':''}/></button>{/if}
      <span>{row.name+(row.bundle?' · '+(selected===row.end-row.first?'':selected+'/')+(row.end-row.first)+' szt.':leaf && current.repeated.has(row.name)?' · nr '+(leaf.part+1):'')}{#if assigned}<span class="material-value">{assigned.name} · {format.format(assigned.density)} kg/m³</span>{/if}</span>
    </div>
    {#if leaf || row.bundle}<button class="edit-material" disabled={!(base.density>0)} title={base.density>0?'Zmień materiał lub gęstość':'Brak gęstości bazowej w tym wyniku'} aria-label={'Materiał '+row.name+(leaf?' · nr '+(leaf.part+1):' · grupa')} onclick={()=>edit(row)}><Pencil size={14}/></button>{:else}<span></span>{/if}
    <small>{format.format(row.children.length ? totals[active].kg[row.end]-totals[active].kg[row.first] : massKg(current.leaves[row.first],base.density,view.overrides))} kg</small>
    {#if leaf && canInspect}<button class="eye" title={'Pokaż osobno w 3D · '+row.name+' · nr '+(leaf.part+1)} aria-label={'Pokaż w 3D '+row.name+' · nr '+(leaf.part+1)} aria-pressed={inspected===leaf.part} onclick={()=>inspect(leaf.part)}><Eye size={16}/></button>
    {:else if canInspectBranch && row.children.length && row!==current.root}
      {@const label=(row.bundle?'Pokaż grupę w 3D · ':'Pokaż podzłożenie w 3D · ')+row.name}
      <button class="eye" title={label} aria-label={label} aria-pressed={inspectedBranch?.id===row.id} onclick={()=>inspectBranch(row)}><Eye size={16}/></button>
    {:else if canInspect}<span class="eye-space"></span>{/if}
  </div>
  {#if row.children.length && open}
    <ul>{#each row.children as child (child.id)}{@render branch(child,depth+1)}{/each}</ul>
  {/if}</li>
{/snippet}
<section class="panel mass-work" aria-label="Wybór części do obliczenia masy">
  <header><div><h2>Wybrane części we wszystkich plikach</h2><strong>{format.format(totalKg)} kg</strong><span> · Wybrane bryły: {totalCount}</span></div>
    {#if models.length>1}<div><h2>Wybrane części w bieżącym modelu</h2><strong>{format.format(totals[active].kg.at(-1)??0)} kg</strong></div>{/if}
    <div class="actions"><button onclick={onreport}>Raport bazowy HTML</button><button onclick={saveCsv}>Eksport wyboru CSV</button><button disabled={!excluded.size} onclick={()=>excluded=new Set()}>Zaznacz wszystkie</button></div></header>
  {#if models.length>1}<label class="picker">Model <select bind:value={view.active}>{#each models as m,i}<option value={i}>{i+1}. {m.name}</option>{/each}</select></label>{/if}
  <div class="mass-grid">
    <section class="tree-pane">
      <div class="pane-title"><Layers size={17}/><h3>Części złożenia</h3></div>
      <label class="group-parts"><input type="checkbox" bind:checked={view.grouped} onchange={()=>{editing=null;if(inspectedBranch?.bundle)assembly(whole)}}/>Grupuj powtarzające się części</label>
      {#if editing}
      <form class="material-editor" onsubmit={e=>{e.preventDefault();applyMaterial()}}>
        <strong>{editing.name} · {editing.end-editing.first} szt.</strong>
        <label>Materiał <select value={materials.some(m=>m.name===materialName&&m.density===density)?materialName:''} onchange={e=>{
          const m=materials.find(m=>m.name===e.currentTarget.value);materialName=m?.name||'Własny';if(m)density=m.density;
        }}><option value="">Własny</option>{#each materials as m}<option value={m.name}>{m.name}</option>{/each}</select></label>
        <label>Gęstość [kg/m³] <input type="number" step="any" min="0.000001" max="25000" required bind:value={density} oninput={()=>materialName='Własny'}/></label>
        <div class="actions"><button class="primary" type="submit">Zastosuj</button><button type="button" onclick={()=>applyMaterial(true)}>Przywróć bazowy</button><button type="button" onclick={()=>editing=null}>Anuluj</button></div>
      </form>{/if}
      <div class="tree"><div class="columns"><span>Wliczaj</span><span>Część</span><span title="Materiał i gęstość">Mat.</span><span>Masa</span><span>{canInspect?'Podgląd':''}</span></div><ul>{@render branch(current.root)}</ul></div>
    </section>
    {#if url}
      <section class="scene" bind:this={scene} class:maximized>
        <div class="pane-title"><Box size={17}/><h3 class="part-caption">{inspectedBranch ? inspectedBranch.name+' · '+inspectedBranch.count+' szt.' : inspected===null ? models[active].name+(whole?' · całe złożenie':'') : (current.names.get(inspected) ?? 'Część')+' · nr '+(inspected+1)}</h3>
          <button class="restore" disabled={!ready} onclick={()=>assembly(true)}>Pokaż całe złożenie</button>{#if whole && excluded.size}<button onclick={()=>assembly(false)}>Tylko wliczane</button>{/if}</div>
        <div class="camera-tools">
          {#if compact}<details><summary>Widok</summary><div>
            {#each [['iso','Izometria'],['front','Przód'],['top','Góra'],['right','Bok'],['fitVisible','Dopasuj widoczne']] as [value,label]}
             <button onclick={e=>{camera(value);e.currentTarget.closest('details')?.removeAttribute('open')}}>{label}</button>
            {/each}
          </div></details>{/if}
          <button onclick={fullscreen}><Maximize size={14}/>{maximized?'Zakończ pełny ekran':'Pełny ekran'}</button>
        </div>
        <iframe title="Podgląd 3D zaznaczonych części" sandbox="allow-scripts" src={url} bind:this={viewer}></iframe>
        {#if picked!==null}
          <div class="pick-actions">
            {#if canInspect && picked!==inspected}<button onclick={()=>inspect(picked)}><Eye size={15}/> Pokaż wskazaną część osobno</button>{/if}
            {#if !excluded.has(active+'/'+picked)}<button onclick={excludePicked}>Odznacz wskazaną część (nr {picked+1})</button>{/if}
          </div>
        {/if}
      </section>
    {:else if previewError || models[active].preview_error}<p role="status">Podgląd niedostępny. {previewError || models[active].preview_error}</p>{/if}
  </div>
</section>
<style>
  .mass-work{margin-block:1rem}.mass-work header,.node{display:flex;align-items:center;gap:.45rem}.mass-work header{justify-content:space-between;margin-bottom:1rem}
  h2{font-size:1.05rem;margin:0 0 .4rem}.mass-work strong{font-size:1.5rem;font-variant-numeric:tabular-nums}.picker{display:flex;align-items:center;gap:.5rem;margin-bottom:.75rem}
  .mass-grid{display:flex;flex-wrap:wrap;gap:.8rem;align-items:flex-start}
  .tree-pane,.scene{min-width:0;background:var(--surface);border:1px solid var(--line);border-radius:10px;overflow:hidden}
  .tree-pane{flex:1 1 310px}.scene{flex:1.55 1 320px}.tree{max-height:440px;overflow:auto;padding:.45rem}
  .pane-title{display:flex;align-items:center;gap:.5rem;padding:.65rem .8rem;min-height:43px;background:var(--raised);border-bottom:1px solid var(--line)}
  h3{margin:0;font-size:.95rem}.pane-title .restore{margin-left:auto;font-size:.85rem;padding:.3rem .6rem}
  .part-caption{margin:.45rem .8rem;font-size:.85rem;color:var(--muted);overflow-wrap:anywhere}
  .actions,.pick-actions{display:flex;flex-wrap:wrap;gap:.45rem}.pick-actions{padding:.45rem}
  iframe{display:block;width:100%;height:clamp(280px,48vh,460px);border:0;background:#111921}
  ul{list-style:none;padding:0;margin:0}ul ul{margin:0;padding:0}
  .node{min-height:34px;padding:.1rem .25rem;border-radius:4px}.node:hover{background:var(--hover)}.node.inspected{background:var(--soft);box-shadow:inset 2px 0 var(--accent)}
  .mass-work header{flex-wrap:wrap}.group-parts,.material-editor{padding:.55rem .7rem}.group-parts{display:flex;align-items:center;gap:.45rem}.group-parts input{width:auto}.material-editor{display:grid;gap:.4rem;background:var(--raised)}.material-editor label{display:grid;grid-template-columns:1fr 1.4fr;align-items:center;gap:.35rem}.material-editor input,.material-editor select{min-width:0;width:100%}.edit-material{padding:3px;min-height:26px}

  .node,.columns{display:grid;grid-template-columns:2.6rem minmax(0,1fr) 2rem max-content 3rem;gap:.3rem;align-items:center}
  .columns{position:sticky;top:0;background:var(--raised);font-size:.78rem;padding:.4rem .25rem;border-bottom:1px solid var(--line)}
  .material-value{display:block;color:var(--muted);font-size:.77rem}
  .node-name{display:flex;align-items:center;gap:.25rem;overflow-wrap:anywhere;min-width:0}
  .node input,.node .eye{justify-self:center}
  .camera-tools,.camera-tools details div{display:flex;align-items:center;gap:.35rem;flex-wrap:wrap}
  .camera-tools{padding:.35rem .65rem}.camera-tools summary{cursor:pointer;padding:.35rem}
  .scene.maximized{position:fixed;inset:0;z-index:90;display:flex;flex-direction:column;background:var(--surface)}
  .scene.maximized iframe{flex:1;min-height:0}.pane-title{flex-wrap:wrap}.part-caption{flex:1;min-width:5rem}
  .node small,.columns{color:var(--text)}

  .node input{width:auto;flex:none}.node small{margin-left:auto;white-space:nowrap;font-variant-numeric:tabular-nums;color:var(--text)}
  .eye,.eye-space,.twisty{width:26px;flex:none}.eye,.twisty{padding:3px;min-height:26px;display:grid;place-items:center}
  .eye[aria-pressed=true]{color:var(--accent);border-color:var(--accent)}
</style>
