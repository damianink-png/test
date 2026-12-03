<script lang="ts">
  import {Box, ChevronRight, Eye, Layers} from 'lucide-svelte';
  import {asset, call} from './api';
  import {indexModel, selectionTotals, selectedCsv, type TreeRow, type MassModel} from './massSelection';
  let {models,folder,partial=false,excluded=$bindable()}:{models:MassModel[];folder:string;partial?:boolean;excluded:Set<string>}=$props();
  let active=$state(0), expanded=$state.raw(new Set<string>(["0/0"]));
  let picked=$state<number|null>(null), inspected=$state<number|null>(null), canInspect=$state(false);
  let viewer=$state<HTMLIFrameElement>(), url=$state(''), previewError=$state(''), ready=$state(false);
  const indexed=$derived(models.map(indexModel));
  const totals=$derived(indexed.map(m=>selectionTotals(m.leaves,excluded)));
  const totalKg=$derived(totals.reduce((sum,m)=>sum+m.kg[m.kg.length-1],0));
  const totalCount=$derived(totals.reduce((sum,m)=>sum+m.count[m.count.length-1],0));
  const format=new Intl.NumberFormat('pl-PL',{maximumFractionDigits:6});
  const current=$derived(indexed[active]);
  $effect(()=>{
    const file=models[active]?.preview, currentFolder=folder;
    let live=true;
    url=''; previewError=''; ready=false; picked=null; inspected=null; canInspect=false;
    if(file) call<string>('artifact_path',{folder:currentFolder,name:file})
      .then(p=>{if(live)url=asset(p)}).catch(e=>{if(live)previewError=String(e)});
    return ()=>{live=false};
  });
  function receive(event:MessageEvent){
    if(!viewer || event.source!==viewer.contentWindow)return;
    if(event.data?.type==='dscompare:ready'){ready=true;canInspect=event.data.massInspect===true;}
    if(event.data?.type==='dscompare:selected'){
      const id=event.data.record_index;
      picked=Number.isInteger(id) && id>=0 && id<current.leaves.length ? id : null;
    }
  }
  $effect(()=>{
    if(ready && viewer) viewer.contentWindow?.postMessage({type:'dscompare:command',action:'massSelection',
      excluded:current.leaves.filter(p=>excluded.has(p.key)).map(p=>p.part)},'*');
  });
  function inspect(part:number|null){
    if(!canInspect || !viewer)return;
    inspected=part;
    viewer.contentWindow?.postMessage({type:'dscompare:command',action:'massInspect',part},'*');
  }
  function toggle(row:TreeRow,include:boolean){
    const next=new Set(excluded);
    for(let i=row.first;i<row.end;i++){
      const key=current.leaves[i].key;
      if(include)next.delete(key);else next.add(key);
    }
    excluded=next;
  }
  function saveCsv(){
    const href=URL.createObjectURL(new Blob([selectedCsv(models,excluded,partial)],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');
    link.href=href; link.download='Masa_zaznaczonych_czesci.csv'; link.click();
    setTimeout(()=>URL.revokeObjectURL(href),30000);
  }
  function excludePicked(){
    if(picked!==null){excluded=new Set([...excluded,active+'/'+picked]);picked=null;}
  }
  function disclose(key:string){
    const next=new Set(expanded);
    if(next.has(key))next.delete(key);else next.add(key);
    expanded=next;
  }
</script>

<svelte:window onmessage={receive}/>
{#snippet branch(row:TreeRow)}
  {@const key=active+'/'+row.id}
  {@const selected=totals[active].count[row.end]-totals[active].count[row.first]}
  {@const open=expanded.has(key)}
  {@const leaf=row.children.length ? null : current.leaves[row.first]}
  <li><div class="node" class:inspected={leaf && inspected===leaf.part}>
    {#if row.children.length}<button class="twisty" aria-label={(open?'Zwiń ':'Rozwiń ')+row.name} aria-expanded={open} onclick={()=>disclose(key)}><ChevronRight size={16} style={open?'transform:rotate(90deg)':''}/></button>{:else}<span class="spacer"></span>{/if}
    <label><input type="checkbox" checked={selected===row.end-row.first} indeterminate={selected>0&&selected<row.end-row.first} onchange={e=>toggle(row,e.currentTarget.checked)}/><span>{row.name}</span></label>
    <small>{format.format(row.children.length ? totals[active].kg[row.end]-totals[active].kg[row.first] : current.leaves[row.first].kg)} kg</small>
    {#if leaf && canInspect}<button class="eye" title={'Pokaż osobno w 3D · '+row.name+' · nr '+(leaf.part+1)} aria-label={'Pokaż w 3D '+row.name+' · nr '+(leaf.part+1)} aria-pressed={inspected===leaf.part} onclick={()=>inspect(leaf.part)}><Eye size={16}/></button>{:else if canInspect}<span class="eye-space"></span>{/if}
  </div>
  {#if row.children.length && open}
    <ul>{#each row.children as child (child.id)}{@render branch(child)}{/each}</ul>
  {/if}</li>
{/snippet}
<section class="panel mass-work" aria-label="Wybór części do obliczenia masy">
  <header><div><h2>Masa zaznaczonych części</h2><strong>{format.format(totalKg)} kg</strong><span> · Wybrane bryły: {totalCount}</span></div>
    <div class="actions"><button onclick={saveCsv}>Eksport wyboru CSV</button><button disabled={!excluded.size} onclick={()=>excluded=new Set()}>Zaznacz wszystkie</button></div></header>
  {#if models.length>1}<label class="picker">Model <select bind:value={active}>{#each models as m,i}<option value={i}>{i+1}. {m.name}</option>{/each}</select></label>{/if}
  <div class="mass-grid">
    <section class="tree-pane">
      <div class="pane-title"><Layers size={17}/><h3>Części złożenia</h3></div>
      <div class="tree"><ul>{@render branch(current.root)}</ul></div>
    </section>
    {#if url}
      <section class="scene">
        <div class="pane-title"><Box size={17}/><h3>Podgląd 3D</h3>
          {#if inspected!==null}<button class="restore" onclick={()=>inspect(null)}>Wróć do złożenia</button>{/if}</div>
        <p class="part-caption" aria-live="polite">{inspected===null ? models[active].name : (current.names.get(inspected) ?? 'Część')+' · nr '+(inspected+1)}</p>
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
  ul{list-style:none;padding:0;margin:0}ul ul{margin-left:.5rem;padding-left:.5rem;border-left:1px solid var(--line)}
  .node{min-height:34px;padding:.1rem .25rem;border-radius:4px}.node:hover{background:var(--hover)}.node.inspected{background:var(--soft);box-shadow:inset 2px 0 var(--accent)}
  .node label{display:flex;align-items:center;gap:.45rem;min-width:0;overflow-wrap:anywhere;cursor:pointer}
  .node input{width:auto;flex:none}.node small{margin-left:auto;white-space:nowrap;font-variant-numeric:tabular-nums;color:var(--muted)}
  .eye,.eye-space,.twisty,.spacer{width:26px;flex:none}.eye,.twisty{padding:3px;min-height:26px;display:grid;place-items:center}
  .eye[aria-pressed=true]{color:var(--accent);border-color:var(--accent)}
</style>
