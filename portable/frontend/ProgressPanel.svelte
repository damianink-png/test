<script lang="ts">
 import {onMount} from 'svelte';
 import {call} from './api';
 import type {Job} from './model';
 let {job,elapsed,mass=false,oncancel}:{job:Job;elapsed:number;mass?:boolean;oncancel:()=>void}=$props();
 let now=$state(Date.now()),history=$state(''),loading=$state(false);
 const progress=$derived(job.progress);
 const stages=$derived(mass?[['import','Import'],['compare','Masa części'],['report','Raport']]:
  [['import','Import'],['align','Wyrównanie'],['compare','Porównanie'],['report','Raport']]);
 const active=$derived(job.question?'align':progress?.stage||'import');
 const message=$derived(progress?.tekst||job.events.at(-1)||'Przygotowywanie analizy…');
 function clock(seconds:number){return Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');}
 async function fullLog(){loading=true;try{history=await call<string>('progress_log',{folder:job.folder});}catch(e){history=String(e);}finally{loading=false;}}
 onMount(()=>{const timer=setInterval(()=>now=Date.now(),1000);return()=>clearInterval(timer)});
</script>
<section class="job-panel" aria-label="Postęp analizy">
 <div class="job-header"><span class="job-indicator" class:running-dot={job.running}></span><strong>{job.question?'Oczekiwanie na decyzję':'Analiza w toku'}</strong>
 <span>Łącznie {clock(elapsed)}</span><button class="cancel-button" onclick={oncancel}>Anuluj</button></div>
 <ol>{#each stages as [id,label]}<li aria-current={active===id?'step':undefined}>{label}</li>{/each}</ol>
 <p><strong>{job.question?'Wybierz sposób dalszej analizy':progress?.phase||'Uruchamianie'}</strong>
 {#if progress?.stage_started_ms}<span> · Czas etapu {clock(Math.max(0,Math.floor((now-progress.stage_started_ms)/1000)))}</span>{/if}</p>
 <p class="event">{message}</p>
 {#if progress?.total && progress.completed!==undefined}<span>{progress.completed} / {progress.total}</span>
 <progress aria-label="Postęp bieżącego etapu" max={progress.total} value={progress.completed}></progress>{/if}
 <details><summary>Szczegóły</summary>{#if !history}<pre>{job.events.join('\n')}</pre>{/if}
 <button disabled={loading} onclick={fullLog}>{history?'Odśwież pełny dziennik':'Pokaż pełny dziennik'}</button>
 {#if history}<pre>{history}</pre>{/if}</details>
</section>
<style>
 ol{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:.45rem}
 li{padding:.35rem .7rem;border:1px solid var(--line);border-radius:5px;color:var(--muted)}
 li[aria-current]{color:var(--text);border-color:var(--accent);font-weight:650}
 .event{overflow-wrap:anywhere}summary{cursor:pointer}pre{max-height:28vh;overflow:auto;white-space:pre-wrap}
</style>
