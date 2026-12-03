<script lang="ts">
 import {tick} from 'svelte';
 import {Box, FolderOpen} from 'lucide-svelte';
 import {asset,call} from './api';
 import {fileName,indexedRows,needsReview,statuses,type Summary} from './model';
 let {summary,folder,onerror}:{summary:Summary;folder:string;onerror:(e:unknown)=>void}=$props();
 let filter=$state(''),query=$state(''),page=$state(0),frame=$state(''),dialog=$state<HTMLDialogElement>(),viewer=$state<HTMLIFrameElement>();
 const all=$derived(indexedRows(summary));
 const counts=$derived.by(()=>{
   if(!Array.isArray(summary.records))return summary.statuses||{};
   const counts:Record<string,number>={};
   for(const row of all){const status=needsReview(row)?'UNCERTAIN':row.status;counts[status]=(counts[status]||0)+1;}
   return counts;
 });
 const categories=$derived([...new Set(['SAME','ADDED','REMOVED','UNCERTAIN',...Object.keys(counts)])]);
 const rows=$derived.by(()=>{
   const term=query.trim().toLocaleLowerCase('pl');
   return all.filter(row=>(filter==='ALL'||filter===(needsReview(row)?'UNCERTAIN':row.status)) &&
    (!term||[row.name_a,row.name_b,row.path_a,row.path_b,row.record_index+1].join(' ').toLocaleLowerCase('pl').includes(term)));
 });
 const pageSize=50;
 const alignment=$derived(summary.alignment as {applied?:boolean;translation_B_to_A_mm?:number[]}|undefined);
 let pending=0, recordToFocus:number|null=null;
 async function output(name:string){try{await call('open_artifact',{folder,name});}catch(e){onerror(e);}}
 function choose(status:string){filter=status;query='';page=0;}
 async function showPair(index:number){
   const request=++pending;
   try{
    const path=await call<string>('artifact_path',{folder,name:'PODGLAD_KOLOROW_3D.html'});
    if(request!==pending||!dialog?.isConnected)return;
    recordToFocus=index;
    frame=asset(path)+'#pair=PAIR_'+String(index).padStart(6,'0');
    await tick();dialog?.showModal();
   }catch(e){onerror(e);}
 }
 function configure(e:MessageEvent){
   if(!viewer || e.source!==viewer.contentWindow || e.data?.type!=='dscompare:ready')return;
   const target=viewer.contentWindow;
   target?.postMessage({type:'dscompare:command',action:'configure',embedded:true},'*');
   // Older self-contained previews reset their camera after processing the URL fragment.
   if(!e.data.hashPairFit && recordToFocus!==null)
    target?.postMessage({type:'dscompare:command',action:'select',record_index:recordToFocus,pair:true},'*');
 }
</script>
<svelte:window onmessage={configure}/>
<div class="page-heading"><h2>Wyniki porównania</h2><button onclick={()=>output('folder')}><FolderOpen size={16}/>Folder wyników</button></div>
<section class="panel result-summary" aria-label="Podsumowanie analizy">
 <div class="revision-names">
 {#each [['A · poprzednia',summary.source_A,summary.solids_A],['B · nowa',summary.source_B,summary.solids_B]] as [label,path,count]}
  <div><small>{label}</small><b title={String(path||'')}>{fileName(String(path||''))||'Model STEP'}</b><span>{count??'—'} brył</span></div>
 {/each}
 </div>
 {#if summary.analysis_complete===false}<p class="banner warning">Analiza częściowa. Sprawdź pozycje o niepotwierdzonej geometrii.</p>{/if}
 <div class="result-counts">
  {#each categories as status}<button disabled={!Array.isArray(summary.records)} aria-pressed={filter===status} onclick={()=>choose(status)}><span>{statuses[status]||status}</span><b>{counts[status]??0}</b></button>{/each}
 </div>
 <div class="result-actions"><button class="primary" disabled={!summary.preview_3d} onclick={()=>output('PODGLAD_KOLOROW_3D.html')}><Box size={16}/>Otwórz podgląd 3D</button>
 <button disabled={!all.length} onclick={()=>choose('ALL')}>Wszystkie pozycje</button>
 <details class="export-menu"><summary>Eksportuj</summary><div>
 <button onclick={()=>output('RAPORT.html')}>Raport HTML / PDF</button><button onclick={()=>output('ZMIANY.csv')}>Zmiany CSV</button>
 <button disabled={summary.step_ready===false} onclick={()=>output('POROWNANIE_KOLORY.step')}>Kolorowy STEP</button>
 {#each ['A','B'] as role}<button disabled={summary.full_bom===false} onclick={()=>output('BOM_'+role+'.html')}>BOM {role} · HTML</button>
 {#if summary.bom_csv!==false}<button disabled={summary.full_bom===false} onclick={()=>output('BOM_'+role+'.csv')}>BOM {role} CSV</button>{/if}{/each}
 </div></details></div>
 {#if alignment?.applied}<details><summary>Widok po wyrównaniu B → A</summary><p>{(alignment.translation_B_to_A_mm||[]).map((v,i)=>'XYZ'[i]+' '+v.toLocaleString('pl',{maximumFractionDigits:4})+' mm').join(' · ')}</p></details>{/if}
</section>
{#if filter}<section class="panel matches">
 <div class="result-actions"><h3>{statuses[filter]||'Wszystkie pozycje'} · {rows.length}</h3>
 <input type="search" aria-label="Szukaj pozycji" placeholder="Nazwa lub numer pozycji" bind:value={query} oninput={()=>page=0}/>
 <button onclick={()=>choose('')}>Zamknij listę</button></div>
 {#each rows.slice(page*pageSize,(page+1)*pageSize) as row (row.record_index)}
 <div class="match">
 <div><small>A · poprzednia</small><span>{row.name_a||(row.a_index!=null?'Nr '+(row.a_index+1):'—')}</span></div>
 <div><small>B · nowa</small><span>{row.name_b||(row.b_index!=null?'Nr '+(row.b_index+1):'—')}</span></div>
 <div><small>Pozycja {row.record_index+1}</small><span>{statuses[row.status]||row.status}</span></div>
 <button disabled={!summary.preview_3d} onclick={()=>showPair(row.record_index)}>{row.a_index!=null&&row.b_index!=null?'Pokaż parę A/B':'Pokaż w 3D'}</button>
 <details><summary>Szczegóły pozycji</summary>
 {#if row.diagnostic_reason||row.note}<p>{String(row.diagnostic_reason||row.note)}</p>{/if}
 {#each [['ΔX',row.delta_x],['ΔY',row.delta_y],['ΔZ',row.delta_z],['Odległość',row.distance_mm]] as [label,value]}
 {#if typeof value==='number'}<span>{label} {value.toLocaleString('pl',{maximumFractionDigits:4})} mm · </span>{/if}{/each}
 {#if typeof row.rotation_deg==='number'}<span>Obrót {row.rotation_deg.toLocaleString('pl')}°</span>{/if}
 {#if row.blocked_operation_operand}<p>Operacja geometryczna z udziałem tej pozycji zakończyła się błędem.</p>{/if}
 <pre>{JSON.stringify(row,null,2)}</pre></details>
 </div>
 {:else}<p>Brak pozycji spełniających te warunki.</p>{/each}
 {#if rows.length>pageSize}<div class="result-actions"><button disabled={page===0} onclick={()=>page--}>Poprzednia</button><span>Strona {page+1} z {Math.ceil(rows.length/pageSize)}</span><button disabled={(page+1)*pageSize>=rows.length} onclick={()=>page++}>Następna</button></div>{/if}
</section>{/if}
<dialog class="pair-dialog" bind:this={dialog} onclose={()=>{frame='';pending++}} aria-label="Podgląd pozycji w 3D">
 <div class="result-actions"><button onclick={()=>dialog?.close()}>Wróć do wyników</button></div>
 {#if frame}<iframe title="Podgląd pozycji w 3D" bind:this={viewer} src={frame} sandbox="allow-scripts"></iframe>{/if}
</dialog>
<style>
 .result-summary,.matches{display:grid;gap:1rem;margin-bottom:1rem}
 .revision-names,.result-actions,.result-counts{display:flex;flex-wrap:wrap;gap:.55rem;align-items:center}
 .revision-names>div,.match>div{display:grid;gap:.2rem;min-width:0;overflow-wrap:anywhere}
 .revision-names>div{flex:1 1 11rem}.revision-names small,.match small{color:var(--muted)}
 .result-counts button{flex:1 1 7rem;align-items:flex-start;flex-direction:column;gap:.3rem}
 .result-counts b{font-size:1.35rem}.result-counts [aria-pressed=true]{border-color:var(--accent)}
 .result-actions h3{margin:0 auto 0 0}.export-menu summary{cursor:pointer;padding:.6rem;border:1px solid var(--line);border-radius:8px}
 .export-menu[open]{flex-basis:100%}.export-menu div{display:flex;gap:.45rem;flex-wrap:wrap;padding-top:.45rem}
 .match{display:grid;grid-template-columns:repeat(2,minmax(0,1.3fr)) minmax(0,.8fr) auto;align-items:center;gap:.5rem;border-top:1px solid var(--line);padding-top:.6rem}
 .match details{grid-column:1/-1}.match p,.match pre{overflow-wrap:anywhere}.match pre{white-space:pre-wrap;max-height:14rem;overflow:auto}
 .pair-dialog{width:min(96vw,1350px);height:90vh;padding:.65rem;background:var(--surface);color:var(--text);border:1px solid var(--line);border-radius:12px}
 .pair-dialog[open]{display:flex;flex-direction:column;gap:.5rem}.pair-dialog::backdrop{background:#0b1523bd}
 iframe{width:100%;flex:1;min-height:0;border:0}
 @media(max-width:720px){.match{grid-template-columns:1fr 1fr}.result-actions input{min-width:0;max-width:100%}}
</style>
