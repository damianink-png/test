<script lang="ts">
  import {ChevronRight} from 'lucide-svelte';
  import {asset, call} from './api';
  import {indexModel, selectionTotals, selectedCsv, type TreeRow, type MassModel} from './massSelection';
  let {models,folder,partial=false,excluded=$bindable()}:{models:MassModel[];folder:string;partial?:boolean;excluded:Set<string>}=$props();
  let active=$state(0), expanded=$state.raw(new Set<string>(["0/0"]));
  let picked=$state<number|null>(null);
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
    url=''; previewError=''; ready=false; picked=null;
    if(file) call<string>('artifact_path',{folder:currentFolder,name:file})
      .then(p=>{if(live)url=asset(p)}).catch(e=>{if(live)previewError=String(e)});
    return ()=>{live=false};
  });
  function receive(event:MessageEvent){
    if(!viewer || event.source!==viewer.contentWindow)return;
    if(event.data?.type==='dscompare:ready') ready=true;
    if(event.data?.type==='dscompare:selected'){
      const id=event.data.record_index;
      picked=Number.isInteger(id) && id>=0 && id<current.leaves.length ? id : null;
    }
  }
  $effect(()=>{
    if(ready && viewer) viewer.contentWindow?.postMessage({type:'dscompare:command',action:'massSelection',
      excluded:current.leaves.filter(p=>excluded.has(p.key)).map(p=>p.part)},'*');
  });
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
  <li><div class="node">
    {#if row.children.length}<button class="twisty" aria-label={(open?'Zwiń ':'Rozwiń ')+row.name} aria-expanded={open} onclick={()=>disclose(key)}><ChevronRight size={16} style={open?'transform:rotate(90deg)':''}/></button>{:else}<span class="spacer"></span>{/if}
    <label><input type="checkbox" checked={selected===row.end-row.first} indeterminate={selected>0&&selected<row.end-row.first} onchange={e=>toggle(row,e.currentTarget.checked)}/><span>{row.name}</span></label>
    <small>{format.format(row.children.length ? totals[active].kg[row.end]-totals[active].kg[row.first] : current.leaves[row.first].kg)} kg</small>
  </div>
  {#if row.children.length && open}
    <ul>{#each row.children as child (child.id)}{@render branch(child)}{/each}</ul>
  {/if}</li>
{/snippet}
<section class="panel mass-work" aria-label="Wybór części do obliczenia masy">
  <header><div><h2>Masa zaznaczonych części</h2><strong>{format.format(totalKg)} kg</strong><span> · Wybrane bryły: {totalCount}</span></div>
    <div class="actions"><button onclick={saveCsv}>Eksport wyboru CSV</button><button disabled={!excluded.size} onclick={()=>excluded=new Set()}>Zaznacz wszystkie</button></div></header>
  {#if models.length>1}<label class="picker">Model <select bind:value={active}>{#each models as m,i}<option value={i}>{i+1}. {m.name}</option>{/each}</select></label>{/if}
  <div class="workspace"><div class="tree"><ul>{@render branch(current.root)}</ul></div>
    {#if url}<div class="scene"><iframe title="Podgląd 3D zaznaczonych części" sandbox="allow-scripts" src={url} bind:this={viewer}></iframe>
      {#if picked!==null}<button onclick={excludePicked}>Odznacz wskazaną część (nr {picked+1})</button>{/if}</div>
    {:else if previewError || models[active].preview_error}<p role="status">Podgląd niedostępny. {previewError || models[active].preview_error}</p>{/if}
  </div>
</section>
<style>
  .mass-work{margin-block:1rem}.mass-work header,.node{display:flex;align-items:center;gap:.45rem}.mass-work header{justify-content:space-between;margin-bottom:1rem}
  h2{font-size:1.05rem;margin:0 0 .4rem}.mass-work strong{font-size:1.5rem;font-variant-numeric:tabular-nums}.picker{display:flex;align-items:center;gap:.5rem;margin-bottom:.75rem}
  .workspace{display:flex;flex-wrap:wrap;gap:1rem}.tree{flex:1 1 270px;max-height:430px;overflow:auto}.actions{display:flex;flex-wrap:wrap;gap:.45rem}.scene{flex:2 1 320px;min-width:0}.scene button{margin-top:.45rem}iframe{width:100%;min-width:0;height:400px;border:0;border-radius:8px;background:#111921}
  ul{list-style:none;padding:0;margin:0}ul ul{padding-left:1rem}.node{min-height:32px}.node label{display:flex;align-items:center;gap:.5rem;overflow-wrap:anywhere;cursor:pointer}
  .node input{width:auto}.node small{margin-left:auto;white-space:nowrap;font-variant-numeric:tabular-nums}.twisty,.spacer{width:24px;flex:none}.twisty{padding:2px;min-height:24px;display:grid;place-items:center}
</style>
