import "./style.css";
// @ts-nocheck
// Il file e' compilato da TypeScript in JSX compatibile con la demo offline.
// Il componente e' React; la distribuzione Electron finale usera' una versione React supportata.
import * as React from "react";
import {createRoot} from "react-dom/client";
import {PDFTools} from "./PDFTools";
import type {PDFTool} from "./PDFTools";

type Group = {
  id: string;
  label: string;
  name: string;
  start: number | string;
  end: number | string;
  review: boolean;
  note: string;
  recognized: boolean;
  first: string;
  last: string;
  cf: string;
};
type Mode = 'moduli' | 'pagopa' | 'manuale';
type Screen = 'home' | 'upload' | 'review' | 'settings' | 'help' | 'tools';

const glyphs: Record<string,string> = {
  home:'M3 10 12 3l9 7v10H3V10z M9 20v-7h6v7',
  files:'M7 3h10a2 2 0 0 1 2 2v14H7z M5 7H4a2 2 0 0 0-2 2v12h13',
  users:'M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M19 8a4 4 0 0 1 0 8 M22 20v-2a4 4 0 0 0-3-3.9',
  scissors:'M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M8 8l13 13 M14 10l7-7 M8 16l5-5',
  settings:'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M4.9 4.9L7 7 M17 17l2.1 2.1 M19.1 4.9L17 7 M7 17l-2.1 2.1',
  help:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20 M9.2 9a3 3 0 1 1 5.4 2c-.8.8-2.1 1.3-2.1 3 M12.5 17h.01',
  upload:'M12 16V3 M7 8l5-5 5 5 M3 16v5h18v-5',
  down:'M12 3v12 M7 10l5 5 5-5 M4 18v3h16v-3',
  trash:'M4 7h16 M10 3h4 M6 7l1 14h10l1-14 M10 11v6 M14 11v6',
  plus:'M12 5v14 M5 12h14',
  left:'M15 18l-6-6 6-6',
  right:'M9 18l6-6-6-6',
  zoom:'M3 8V3h5 M16 3h5v5 M3 16v5h5 M21 16v5h-5',
  search:'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16 M17 17l5 5',
  check:'M5 12l4 4 10-10',
  warn:'M12 3l10 18H2L12 3z M12 9v5 M12 18h.01',
  undo:'M3 7v6h6 M3 13a9 9 0 1 1 3 6',
  close:'M18 6L6 18 M6 6l12 12',
  edit:'M16 5l3 3 M4 20l4.5-1 11-11a2.1 2.1 0 0 0-3-3l-11 11z',
  shield:'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z M9 12l2 2 4-4',
  eye:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6',
  refresh:'M20 11a8 8 0 1 0-2 6 M20 4v7h-7',
  folder:'M3 5h7l2 3h9v12H3z',
  menu:'M4 6h16 M4 12h16 M4 18h16',
  lock:'M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4',
  archive:'M3 4h18v5H3z M5 9v12h14V9 M9 13h6',
  redact:'M4 4h16v16H4z M7 10h10 M7 14h7 M7 18h10'
};
function Icon({name,size=18}: {name:string,size?:number}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d={glyphs[name]||glyphs.files}/></svg>;
}
const normalize = (s:string) => String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toUpperCase().replace(/[^A-Z]/g,'');
function cfPart(s:string, first:boolean):string {const all=normalize(s), c=all.replace(/[AEIOU]/g,''),v=all.replace(/[^AEIOU]/g,'');return ((first&&c.length>=4?c[0]+c[2]+c[3]:c)+v+'XXX').slice(0,3)}
function identity(g:Group):'missing'|'format'|'mismatch'|'match' {
  if(!g.first.trim() || !g.last.trim() || !g.cf.trim())return 'missing';
  const cf=g.cf.toUpperCase().replace(/\s/g,'');
  if(!/^[A-Z0-9]{16}$/.test(cf))return 'format';
  return cf.slice(0,6)===cfPart(g.last,false)+cfPart(g.first,true)?'match':'mismatch';
}
function sanitizeName(x:string):string {return String(x||'').replace(/\.pdf$/i,'').replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').trim().slice(0,120)}
function validate(groups:Group[], total:number) {
  const owns=Array.from({length:total},()=>[] as Group[]);
  let malformed=groups.length===0;
  const used=new Set<string>();let dupNames=false;
  groups.forEach(g=>{
    const a=Number(g.start),b=Number(g.end);
    const stem=sanitizeName(g.name).toLocaleLowerCase('it');
    if(!stem||!Number.isInteger(a)||!Number.isInteger(b)||a<1||b>total||a>b)malformed=true;
    if(used.has(stem))dupNames=true;used.add(stem);
    if(Number.isInteger(a)&&Number.isInteger(b)&&a>=1&&b<=total&&a<=b){for(let i=a;i<=b;i++)owns[i-1].push(g)}
  });
  const gaps=owns.flatMap((a,i)=>a.length===0?[i+1]:[]);
  const overlaps=owns.flatMap((a,i)=>a.length>1?[i+1]:[]);
  return {owns,gaps,overlaps,malformed,dupNames,valid:!malformed&&!dupNames&&!gaps.length&&!overlaps.length};
}
function contiguousFirstGap(gaps:number[]){if(!gaps.length)return null;let end=gaps[0];while(gaps.includes(end+1))end++;return {start:gaps[0],end};}
async function jsonFetch(url:string,options?:RequestInit) {
  const r=await fetch(url,options);const body=await r.json().catch(()=>({error:'Risposta non valida'}));if(!r.ok)throw Error(body.error||'Errore del server locale');return body;
}
const FALLBACK_VERSION = typeof __APP_VERSION__ !== 'undefined' ? __APP_VERSION__ : '0.11.0-beta.1';
const FALLBACK_CHANNEL = /-(alpha|beta|rc)/i.test(FALLBACK_VERSION) ? 'beta' : 'stable';
const REPO_URL = 'https://github.com/Comune-di-Salo/PDF-Suite-Desktop';
const DEFAULT_RELEASES_URL = FALLBACK_CHANNEL === 'beta' ? `${REPO_URL}/releases` : `${REPO_URL}/releases/latest`;
const defaultDesktopInfo = {
  version: FALLBACK_VERSION,
  channel: FALLBACK_CHANNEL,
  displayName: FALLBACK_CHANNEL === 'beta' ? 'PDF Suite Beta' : 'PDF Suite',
  repoUrl: REPO_URL,
  releasesUrl: DEFAULT_RELEASES_URL,
  isPackaged: false,
  canUninstall: false,
};
const defaultUpdateState = {
  status: 'idle',
  currentVersion: FALLBACK_VERSION,
  channel: FALLBACK_CHANNEL,
  remoteVersion: null as string | null,
  releaseUrl: DEFAULT_RELEASES_URL,
  notes: '',
  progress: null as number | null,
  message: '',
};
const seedState={screen:'home' as Screen,mode:'moduli' as Mode,tool:'redact' as PDFTool,search:'',filename:'',fileMeta:null,groups:[] as Group[],original:[] as Group[],history:[] as Group[][],selected:'',page:1,version:0,busy:false,error:'',notice:'',identityOpen:'',newName:'Nuovo_documento',showAdd:false,full:false,exportOpen:false,csv:true,appInfo:defaultDesktopInfo,updateState:defaultUpdateState,updateDismissed:false};
export class PDFSuiteApp extends React.Component<{},typeof seedState> {
  fileInput:any;
  unsubscribeUpdates:any;
  constructor(props:any){super(props);this.state={...seedState};this.fileInput={current:null};this.unsubscribeUpdates=null;}
  componentDidMount(){
    const bridge=(window as any).pdfSuiteDesktop;
    if(!bridge)return;
    bridge.getAppInfo?.().then((info:any)=>{
      if(!info)return;
      this.setState({
        appInfo:{...defaultDesktopInfo,...info},
        updateState:info.updateState?{...defaultUpdateState,...info.updateState}:this.state.updateState,
      });
    }).catch(()=>{});
    if(typeof bridge.onUpdateState==='function'){
      this.unsubscribeUpdates=bridge.onUpdateState((next:any)=>{
        if(!next)return;
        this.setState(prev=>({
          updateState:{...prev.updateState,...next},
          updateDismissed:next.status==='available'?false:prev.updateDismissed,
        }));
      });
    }
  }
  componentWillUnmount(){if(typeof this.unsubscribeUpdates==='function')this.unsubscribeUpdates();}
  checkUpdates=async()=>{
    const bridge=(window as any).pdfSuiteDesktop;
    if(!bridge?.checkForUpdates){
      this.setState({notice:'Il controllo aggiornamenti automatico è attivo nella versione desktop installata su Windows.'});
      return;
    }
    try{
      const next=await bridge.checkForUpdates();
      if(next)this.setState({updateState:{...defaultUpdateState,...next}});
    }catch(e:any){
      this.setState({error:e?.message||String(e)});
    }
  };
  installUpdate=async()=>{
    const bridge=(window as any).pdfSuiteDesktop;
    if(!bridge?.installUpdate)return;
    try{
      const next=await bridge.installUpdate();
      if(next)this.setState({updateState:{...defaultUpdateState,...next}});
    }catch(e:any){
      this.setState({error:e?.message||String(e)});
    }
  };
  uninstallApp=async()=>{
    const bridge=(window as any).pdfSuiteDesktop;
    if(!bridge?.uninstallApp)return;
    try{
      const res=await bridge.uninstallApp();
      if(res?.message)this.setState({notice:res.message});
    }catch(e:any){
      this.setState({error:e?.message||String(e)});
    }
  };
  openRepoUrl=(url:string)=>{
    const bridge=(window as any).pdfSuiteDesktop;
    if(bridge?.openExternal){bridge.openExternal(url);return;}
    window.open(url,'_blank','noopener,noreferrer');
  };
  switchMode=(mode:Mode)=>this.setState({...seedState,appInfo:this.state.appInfo,updateState:this.state.updateState,updateDismissed:this.state.updateDismissed,mode,screen:'upload',version:this.state.version+1});
  openTool=(tool:PDFTool)=>this.setState({...seedState,appInfo:this.state.appInfo,updateState:this.state.updateState,updateDismissed:this.state.updateDismissed,tool,screen:'tools',version:this.state.version+1});
  goHome=()=>this.setState({screen:'home',notice:'',full:false});
  async receiveFile(file:File|null){if(!file)return;this.setState({busy:true,error:'',notice:''});try{
    const array=await file.arrayBuffer();const response=await jsonFetch('/api/upload',{method:'POST',headers:{'Content-Type':'application/pdf','X-Pdf-Name':encodeURIComponent(file.name)},body:array});
    this.setState({filename:response.filename,fileMeta:response,groups:[],original:[],history:[],selected:'',page:1,busy:false,screen:'upload',version:this.state.version+1},()=>this.analyze());
  }catch(e:any){this.setState({error:e.message||String(e),busy:false})}}
  analyze=async()=>{if(!this.state.fileMeta||this.state.busy)return;this.setState({busy:true,error:'',notice:'Analisi in corso. Il riconoscimento delle scansioni può richiedere alcuni secondi.'});
    try{const result=await jsonFetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:this.state.mode})});
      const gs:Group[]=result.segments;
      this.setState({groups:gs,original:JSON.parse(JSON.stringify(gs)),history:[],selected:gs[0]?.id||'',page:Number(gs[0]?.start)||1,screen:'review',busy:false,notice:`Analisi completata: ${gs.length} documenti individuati.`});
    }catch(e:any){this.setState({error:e.message||String(e),busy:false,notice:''})}}
  audit=()=>validate(this.state.groups,this.state.fileMeta?.pages||0);
  current=()=>this.state.groups.find(g=>g.id===this.state.selected)||this.state.groups[0];
  select=(g:Group)=>this.setState({selected:g.id,page:Number(g.start)||1,identityOpen:''});
  change=(id:string,key:keyof Group,value:any)=>{
    const history=this.state.history.concat([JSON.parse(JSON.stringify(this.state.groups))]).slice(-30);
    const groups=this.state.groups.map(g=>g.id!==id?g:{...g,[key]:value});
    this.setState({groups,history,notice:'',error:''});
  };
  undo=()=>{const history=this.state.history.slice();const last=history.pop();if(last)this.setState({groups:last,history,notice:'Ultima modifica annullata.'})};
  reset=()=>{const groups=JSON.parse(JSON.stringify(this.state.original));this.setState({groups,history:[],selected:groups[0]?.id||'',page:Number(groups[0]?.start)||1,notice:'Risultati iniziali ripristinati.',showAdd:false})};
  delete=(id:string)=>{
    const g=this.state.groups.find(x=>x.id===id);if(!g)return;
    if(!window.confirm(`Eliminare «${g.label}» dall'elenco? Le pagine ${g.start}-${g.end} torneranno disponibili. Il PDF originale resterà invariato.`))return;
    const history=this.state.history.concat([JSON.parse(JSON.stringify(this.state.groups))]).slice(-30);
    const groups=this.state.groups.filter(x=>x.id!==id);
    this.setState({groups,history,selected:this.state.selected===id?(groups[0]?.id||''):this.state.selected,notice:'Gruppo eliminato. Ora puoi riassegnare le pagine libere.'});
  };
  add=()=>{const gap=contiguousFirstGap(this.audit().gaps);if(!gap){this.setState({showAdd:false});return}
    const name=sanitizeName(this.state.newName);
    if(!name){this.setState({error:'Inserisci un nome per il nuovo documento.'});return}
    if(this.state.groups.some(g=>sanitizeName(g.name).toLowerCase()===name.toLowerCase())){this.setState({error:'Esiste già un documento con questo nome.'});return}
    const g:Group={id:'new'+Date.now(),label:'Altro documento',name,start:gap.start,end:gap.end,recognized:false,review:true,note:'Gruppo aggiunto manualmente.',first:'',last:'',cf:''};
    const groups=this.state.groups.concat([g]).sort((a,b)=>Number(a.start)-Number(b.start));
    this.setState({groups,history:this.state.history.concat([JSON.parse(JSON.stringify(this.state.groups))]).slice(-30),showAdd:false,selected:g.id,page:Number(g.start),notice:`Creato nuovo documento: pagine ${gap.start}–${gap.end}.`,newName:'Nuovo_documento',error:''});
  };
  page=(step:number)=>{const page=Math.min(this.state.fileMeta?.pages||1,Math.max(1,this.state.page+step));const selected=this.audit().owns[page-1]?.[0]?.id||this.state.selected;this.setState({page,selected})};
  navigatePage=(page:number)=>{const selected=this.audit().owns[page-1]?.[0]?.id||this.state.selected;this.setState({page,selected})};
  export=async()=>{const {groups,csv}=this.state;const check=this.audit();if(!check.valid)return;
    this.setState({busy:true,error:''});try{
      const response=await fetch('/api/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({groups,csv})});
      if(!response.ok){const data=await response.json().catch(()=>({error:'Esportazione non riuscita'}));throw Error(data.error)}
      const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='PDF_Suite_Documenti.zip';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
      this.setState({busy:false,exportOpen:false,notice:`Archivio ZIP generato con ${groups.length} PDF e ${csv?'indice CSV':'senza indice CSV'}.`});
    }catch(e:any){this.setState({busy:false,error:e.message||String(e)})}}
  route=(screen:Screen)=>this.setState({screen,error:'',notice:''});
  renderRail(){const mode=this.state.mode,screen=this.state.screen;
    return <aside className="rail">
      <div className="railSectionLabel">INIZIA QUI</div>
      <button className={screen==='home'?'active':''} title="Tutti gli strumenti" onClick={this.goHome}><Icon name="home" size={20}/><span>Tutti gli strumenti</span></button>
      <div className="railSectionLabel">CONVERTI E PROTEGGI</div>
      <button className={screen==='tools'&&this.state.tool==='pdfa'?'active':''} title="Converti in PDF/A" onClick={()=>this.openTool('pdfa')}><Icon name="archive" size={20}/><span>Converti in PDF/A</span></button>
      <button className={screen==='tools'&&this.state.tool==='redact'?'active':''} title="Oscura dati" onClick={()=>this.openTool('redact')}><Icon name="redact" size={20}/><span>Oscura dati</span></button>
      <div className="railSectionLabel">DIVIDI DOCUMENTI</div>
      <button className={['upload','review'].includes(screen)&&mode==='moduli'?'active':''} title="Dividi moduli" onClick={()=>this.switchMode('moduli')}><Icon name="files" size={20}/><span>Dividi moduli</span></button>
      <button className={['upload','review'].includes(screen)&&mode==='pagopa'?'active':''} title="Separa avvisi pagoPA" onClick={()=>this.switchMode('pagopa')}><Icon name="users" size={20}/><span>Separa pagoPA</span></button>
      <button className={['upload','review'].includes(screen)&&mode==='manuale'?'active':''} title="Dividi per pagine" onClick={()=>this.switchMode('manuale')}><Icon name="scissors" size={20}/><span>Dividi per pagine</span></button>
      <div className="railBottom"><button className={screen==='help'?'active':''} title="Come funziona" onClick={()=>this.route('help')}><Icon name="help" size={20}/><span>Come funziona</span></button><button className={screen==='settings'?'active':''} title="Impostazioni" onClick={()=>this.route('settings')}><Icon name="settings" size={20}/><span>Impostazioni</span></button></div>
    </aside>}
  renderHome(){
    const tools=[
      {id:'pdfa',icon:'archive',name:'Converti in PDF/A',desc:'Trasforma anche molti PDF insieme. Scarica i risultati in un unico ZIP.',category:'CONSERVAZIONE',color:'blue',action:()=>this.openTool('pdfa')},
      {id:'redact',icon:'redact',name:'Oscura dati',desc:'Elimina definitivamente dati sensibili, codici fiscali e firme.',category:'PRIVACY',color:'coral',action:()=>this.openTool('redact')},
      {id:'moduli',icon:'files',name:'Dividi moduli',desc:'Riconosce e separa automaticamente i moduli amministrativi.',category:'DOCUMENTI',color:'mint',action:()=>this.switchMode('moduli')},
      {id:'pagopa',icon:'users',name:'Separa pagoPA',desc:'Divide gli avvisi per destinatario e li rinomina per te.',category:'AVVISI',color:'lilac',action:()=>this.switchMode('pagopa')},
      {id:'manuale',icon:'scissors',name:'Dividi per pagine',desc:'Scegli gli intervalli e crea PDF separati da un unico file.',category:'ORGANIZZA',color:'amber',action:()=>this.switchMode('manuale')}
    ];
    const query=this.state.search.trim().toLocaleLowerCase('it');
    const filtered=tools.filter(t=>(t.name+' '+t.desc+' '+t.category).toLocaleLowerCase('it').includes(query));
    const isBeta=this.state.appInfo.channel==='beta';
    return <div className="home-screen">
      <section className="homeHero">
        <div className="homeHeroText"><div className="homeHeroTag"><span className={'statusDot'+(isBeta?' beta':'')}/> {isBeta?`PDF SUITE DESKTOP · VERSIONE BETA v${this.state.appInfo.version} · TUTTO IN LOCALE`:`PDF SUITE DESKTOP · v${this.state.appInfo.version} · TUTTO IN LOCALE`}</div>
          <h1>Che cosa vuoi fare<br/>con i tuoi <em>PDF?</em></h1>
          <p>Seleziona uno strumento, aggiungi i tuoi documenti e scarica il risultato. Semplice, senza account e senza inviare file online.</p>
          <label className="homeSearch"><Icon name="search" size={21}/><input value={this.state.search} onChange={e=>this.setState({search:e.target.value})} placeholder="Cerca uno strumento, es. PDF/A, pagoPA…" aria-label="Cerca uno strumento"/>{this.state.search&&<button type="button" onClick={()=>this.setState({search:''})} aria-label="Cancella ricerca"><Icon name="close" size={17}/></button>}</label>
        </div>
        <div className="homeVisual" aria-hidden="true"><div className="homeVisualGlow"/><div className="homeSheet behind"><span/><span/><span/></div><div className="homeSheet front"><div className="homeSheetTop"><span>PDF</span><Icon name="files" size={24}/></div><i/><i/><i className="short"/><div className="homeSheetCheck"><Icon name="check" size={25}/></div></div><div className="homeVisualChip"><Icon name="shield" size={16}/> Privacy protetta</div></div>
      </section>
      {isBeta&&<div className="betaNotice" role="note"><Icon name="warn" size={16}/><span><strong>Versione Beta ({`v${this.state.appInfo.version}`})</strong> — Applicazione in fase di test: controlla sempre i PDF esportati e conserva i documenti originali. Gli aggiornamenti vengono verificati automaticamente da GitHub.</span></div>}
      <div className="homeToolsTitle"><div><span className="eyebrow">I TUOI STRUMENTI</span><h2>{query ? `${filtered.length} ${filtered.length===1?'risultato':'risultati'}` : 'Tutto quello che ti serve'}</h2></div><span>Seleziona una funzione per iniziare</span></div>
      {filtered.length ? <div className="homeToolGrid">{filtered.map(t=><button type="button" key={t.id} className={`homeToolCard ${t.color}`} onClick={t.action}>
        <span className="homeToolIcon"><Icon name={t.icon} size={29}/></span><span className="homeToolCategory">{t.category}</span><strong>{t.name}</strong><p>{t.desc}</p><span className="homeToolLink">Apri strumento <Icon name="right" size={17}/></span>
      </button>)}</div>:<div className="homeNoResults"><Icon name="help" size={25}/><strong>Nessuno strumento trovato</strong><p>Prova a cercare “converti”, “oscura”, “dividi” oppure “pagoPA”.</p><button className="btn light" onClick={()=>this.setState({search:''})}>Mostra tutti gli strumenti</button></div>}
      <div className="homeTrust"><span><Icon name="lock" size={17}/> I documenti rimangono sul tuo computer</span><span><Icon name="check" size={17}/> Nessuna registrazione necessaria</span><button onClick={()=>this.route('help')}>Guida rapida <Icon name="right" size={15}/></button></div>
    </div>;
  }
  stepBar(){const reviewing=this.state.screen==='review';return <div className="stepBar"><span className={reviewing?'done':'current'}><b>{reviewing?'✓':'1'}</b> Scegli il PDF</span><i/><span className={reviewing?'current':''}><b>2</b> Controlla i risultati</span><i/><span><b>3</b> Scarica i file</span></div>}
  renderUpload(){const {mode,filename,fileMeta,busy}=this.state;return <div className="uploadScreen"><div className="pageTitle"><div><div className="eyebrow">STRUMENTI / {mode==='moduli'?'MODULI AMMINISTRATIVI':mode==='pagopa'?'AVVISI PAGOPA':'DIVISIONE MANUALE'}</div><h1>Seleziona il tuo PDF</h1><p>Carica il documento: l'analisi parte da sola. Poi potrai controllare e scaricare i risultati.</p></div><button className="btn light" onClick={this.goHome}><Icon name="left"/> Tutti gli strumenti</button></div>{this.stepBar()}
    <section className="uploadCard"><div className="dropZone" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();if(!busy)this.receiveFile(e.dataTransfer.files?.[0])}}><div className="uploadIllustration"><Icon name="upload" size={31}/></div><h2>{busy?'Preparazione del documento…':'Trascina qui il tuo PDF'}</h2><p>{busy?'Stiamo leggendo il file. Attendi qualche istante.':'Oppure scegli il file dal computer per iniziare'}</p><button className="btn primary" disabled={busy} onClick={()=>this.fileInput.current?.click()}>{busy?'Analisi in corso…':'Scegli PDF e inizia'} <Icon name="right" size={17}/></button><input type="file" ref={(element:any)=>{this.fileInput.current=element}} accept=".pdf,application/pdf" style={{display:'none'}} onChange={e=>{this.receiveFile(e.target.files?.[0]);e.target.value=''}}/><small>Max 80 MB · Solo sul tuo computer · Nessun cloud</small></div>
    {fileMeta&&<div className="fileSelected"><span className="smallFileIcon"><Icon name="files" size={23}/></span><div><strong>{filename}</strong><p>{fileMeta.pages} pagine · {busy?'Analisi automatica in corso…':'File caricato'}</p></div><button className="btn small light" disabled={busy} onClick={this.analyze}><Icon name="refresh" size={16}/> {busy?'Attendi…':'Riprova analisi'}</button></div>}
    </section></div>}
  renderGroup(g:Group){const isSelected=this.state.selected===g.id;const status=identity(g),needsWarning=status==='format'||status==='mismatch';return <div className={'docCard '+(isSelected?'selected':'')} key={g.id}>
      <div className="groupHeading"><button className="pickGroup" onClick={()=>this.select(g)}><span className={'fileIcon '+(!g.recognized?'amber':'')}><Icon name="files" size={19}/></span><div><strong>{g.label}</strong><p>{sanitizeName(g.name)}.pdf · Pagine {g.start}–{g.end}{g.review?' · Da controllare':''}</p></div></button><button className="trashIcon" title={'Elimina '+g.label} aria-label={'Elimina '+g.label} onClick={()=>this.delete(g.id)}><Icon name="trash" size={17}/></button></div>
      <details className="groupEditor"><summary><Icon name="edit" size={14}/> Modifica nome e pagine</summary><div className="groupFields"><label>Nome file<div className="filenameField"><input value={g.name} aria-label={'Nome del PDF '+g.label} onChange={e=>this.change(g.id,'name',e.target.value)}/><span>.pdf</span></div></label><label>Da<input type="number" min="1" max={this.state.fileMeta?.pages} value={g.start} onChange={e=>this.change(g.id,'start',e.target.value===''?'':Number(e.target.value))}/></label><label>A<input type="number" min="1" max={this.state.fileMeta?.pages} value={g.end} onChange={e=>this.change(g.id,'end',e.target.value===''?'':Number(e.target.value))}/></label></div></details>
      <div className="groupFooter"><div className={'cfStatus '+(needsWarning?'warning':status==='match'?'matched':'')}>{needsWarning?<Icon name="warn" size={14}/>:<Icon name={status==='match'?'check':'eye'} size={14}/>} {status==='mismatch'?'Nome e CF non coerenti':status==='format'?'Formato CF da verificare':status==='match'?'Nome/CF compatibili':'Dati non disponibili'}</div><button className="link" onClick={()=>this.setState({identityOpen:this.state.identityOpen===g.id?'':g.id})}>{this.state.identityOpen===g.id?'Chiudi dati':'Verifica dati'} <Icon name="right" size={13}/></button></div>
      {this.state.identityOpen===g.id&&<div className="identityEditor"><div className="twoInputs"><label>Nome<input value={g.first} onChange={e=>this.change(g.id,'first',e.target.value)}/></label><label>Cognome<input value={g.last} onChange={e=>this.change(g.id,'last',e.target.value)}/></label></div><label>Codice fiscale<input value={g.cf} maxLength={16} onChange={e=>this.change(g.id,'cf',e.target.value.toUpperCase())}/></label><p>Verifica orientativa delle prime 6 lettere, non certifica l'identità. Nei PDF scansionati i dati non sono estratti automaticamente.</p></div>}
    </div>}
  renderReview(){const {groups,fileMeta,filename,page,selected,busy}=this.state;const audit=this.audit();const gap=contiguousFirstGap(audit.gaps);const warningCount=groups.filter(g=>['format','mismatch'].includes(identity(g))).length;const current=this.current();return <div className="reviewScreen">
    <div className="pageTitle"><div><div className="eyebrow">WORKSPACE / {this.state.mode==='moduli'?'MODULI AMMINISTRATIVI':this.state.mode==='pagopa'?'AVVISI PAGOPA':'DIVISIONE MANUALE'}</div><h1>Controlla i risultati</h1><p>{filename} · {fileMeta?.pages} pagine · Seleziona una scheda per vedere la sua anteprima</p></div><div className="titleActions"><button className="btn light" onClick={()=>this.setState({screen:'upload'})}><Icon name="upload" size={16}/> Cambia PDF</button><button className="btn primary" disabled={!audit.valid||busy} onClick={()=>this.setState({exportOpen:true})}><Icon name="down" size={16}/> Scarica ZIP</button></div></div>
    {this.stepBar()}
    <div className="workspace">
      <section className="docPanel"><div className="panelTitle"><div><h2>Documenti individuati</h2><p>{groups.length} documenti · Clicca «Modifica» per cambiare nome e pagine</p></div><button className="btn small light" disabled={!this.state.history.length} onClick={this.undo}><Icon name="undo" size={15}/> Annulla</button></div>
        <div className="docList">{groups.length?groups.map(g=>this.renderGroup(g)):<div className="emptyState">Nessun documento nell'elenco. Usa «Aggiungi documento» per recuperare le pagine libere.</div>}</div>
        {this.state.showAdd&&gap&&<div className="addRow"><label>Nome nuovo documento<input value={this.state.newName} onChange={e=>this.setState({newName:e.target.value})}/></label><button className="btn primary small" onClick={this.add}>Crea · p. {gap.start}–{gap.end}</button><button className="btn small light" onClick={()=>this.setState({showAdd:false})}>Annulla</button></div>}
        <div className="panelFooter"><div><button className="btn small light" disabled={!audit.gaps.length} onClick={()=>this.setState({showAdd:!this.state.showAdd})}><Icon name="plus" size={17}/> Aggiungi documento</button><small>{audit.gaps.length?`${audit.gaps.length} pagine libere`:'Tutte le pagine già assegnate'}</small></div><button className="btn small plain" onClick={this.reset}><Icon name="refresh" size={15}/> Ripristina</button></div>
      </section>
      <section className="previewPanel"><div className="previewTitle"><div><h2>Anteprima PDF</h2><p>{current?.label||'Nessun gruppo selezionato'}</p></div><button className="squareBtn" title="Ingrandisci" onClick={()=>this.setState({full:true})}><Icon name="zoom" size={19}/></button></div>
        <div className="pageNav"><div><button className="squareBtn" disabled={page<=1} onClick={()=>this.page(-1)}><Icon name="left" size={18}/></button><span>{page} / {fileMeta?.pages}</span><button className="squareBtn" disabled={page>=(fileMeta?.pages||1)} onClick={()=>this.page(1)}><Icon name="right" size={18}/></button></div><span>Adatta pagina</span></div>
        <div className="previewStage" key={'stage'+this.state.version}><img src={'/api/page/'+page+'?rev='+this.state.version} alt={'Anteprima reale della pagina '+page} onClick={()=>this.setState({full:true})} title="Clicca per ingrandire la pagina"/></div><div className="previewFooter"><Icon name="eye" size={15}/> Pagina completa · clicca per ingrandire</div>
      </section>
    </div>
    <div className={'auditBar '+(!audit.valid?'bad':'')}><span className="auditIcon"><Icon name={audit.valid?'check':'warn'} size={21}/></span><div className="auditMessage"><strong>{audit.valid?'Intervalli corretti': 'Intervalli da correggere'}</strong><span>{audit.valid?'Tutte le pagine sono state assegnate una sola volta.':`${audit.gaps.length} pagine libere · ${audit.overlaps.length} sovrapposte${audit.malformed?' · range non validi':''}${audit.dupNames?' · nomi duplicati':''}`}{warningCount?` · ${warningCount} avvisi anagrafici`:''}</span></div><div className="pageDots">{audit.owns.map((owners,i)=><button key={i} className={(page===i+1?'focused ':'')+(owners.length===0?'free':owners.length>1?'overlap':!owners[0].recognized?'unknown':'good')} title={'Vai a pagina '+(i+1)} onClick={()=>this.navigatePage(i+1)}>{i+1}</button>)}</div></div>
    </div>}
  renderExport(){if(!this.state.exportOpen)return null;const warningCount=this.state.groups.filter(g=>['format','mismatch'].includes(identity(g))).length;
    return <div className="dialogBackdrop" onMouseDown={e=>{if(e.target===e.currentTarget)this.setState({exportOpen:false})}}><div className="dialog" role="dialog" aria-modal="true" aria-labelledby="exportDialogTitle"><div className="dialogTop"><div><div className="eyebrow">ULTIMO PASSAGGIO</div><h2 id="exportDialogTitle">Esporta documenti</h2></div><button className="squareBtn" onClick={()=>this.setState({exportOpen:false})}><Icon name="close"/></button></div><p>Verrà creato un archivio ZIP locale contenente i PDF separati. Il documento sorgente rimane invariato.</p><div className="exportList">{this.state.groups.map(g=><div key={g.id}><span>{sanitizeName(g.name)}.pdf</span><b>{g.start}–{g.end}</b></div>)}</div><label className="checkOption"><input type="checkbox" checked={this.state.csv} onChange={e=>this.setState({csv:e.target.checked})}/> Includi indice CSV dei documenti</label>{warningCount>0&&<div className="exportWarning"><Icon name="warn" size={18}/> Sono presenti {warningCount} avvisi su nome e codice fiscale. Controlla i dati prima dell'uso amministrativo.</div>}<div className="securityNote"><Icon name="lock" size={16}/> La suddivisione può invalidare eventuali firme digitali: conserva sempre l'originale.</div><div className="dialogActions"><button className="btn light" onClick={()=>this.setState({exportOpen:false})}>Indietro</button><button className="btn primary" disabled={this.state.busy} onClick={this.export}><Icon name="down" size={16}/>{this.state.busy?'Generazione…':'Genera ZIP'}</button></div></div></div>}
  renderFull(){if(!this.state.full)return null;return <div className="fullPreview"><div className="fullPreviewTop"><div><strong>{this.current()?.label||'Documento'}</strong><span>Pagina {this.state.page} di {this.state.fileMeta?.pages}</span></div><div><button className="btn light" disabled={this.state.page<=1} onClick={()=>this.page(-1)}><Icon name="left"/> Precedente</button><button className="btn light" disabled={this.state.page>=(this.state.fileMeta?.pages||1)} onClick={()=>this.page(1)}>Successiva <Icon name="right"/></button><button className="btn light" onClick={()=>this.setState({full:false})}><Icon name="close"/> Chiudi</button></div></div><div className="fullImage"><img src={'/api/page/'+this.state.page+'?rev='+this.state.version} alt="Anteprima PDF ingrandita"/></div></div>}
  renderSettings(){
    const {appInfo,updateState}=this.state;
    const isBeta=appInfo.channel==='beta';
    const isBusyUpdate=updateState.status==='checking'||updateState.status==='downloading'||updateState.status==='installing';
    const hasDesktopBridge=Boolean((window as any).pdfSuiteDesktop);
    return <div className="secondaryPage">
      <div className="eyebrow">PERSONALIZZAZIONE E AGGIORNAMENTI</div>
      <h1>Impostazioni e informazioni</h1>
      <div className="secondaryCard">
        <div className="versionCardHead">
          <div>
            <h2>{appInfo.displayName}</h2>
            <p className="versionSubtitle">Comune di Salò · Gestione locale dei documenti PDF</p>
          </div>
          {isBeta&&<span className="betaPill">BETA</span>}
        </div>
        <div className="infoGrid">
          <div><span>Versione installata</span><strong>v{appInfo.version}</strong></div>
          <div><span>Canale aggiornamenti</span><strong>{isBeta?'Beta (Test / Pre-release)':'Stabile (Produzione)'}</strong></div>
          <div><span>Repository GitHub</span><button type="button" className="link" onClick={()=>this.openRepoUrl(appInfo.repoUrl)}>{appInfo.repoUrl.replace(/^https:\/\//,'')}</button></div>
        </div>
        <div className={'updateBox '+updateState.status}>
          <div className="updateStatusText">
            <strong>{
              updateState.status==='available'?`Nuova versione disponibile: v${updateState.remoteVersion}`:
              updateState.status==='up-to-date'?`Applicazione aggiornata (v${appInfo.version})`:
              updateState.status==='checking'?'Controllo aggiornamenti su GitHub in corso…':
              updateState.status==='downloading'?`Download versione v${updateState.remoteVersion}${updateState.progress!==null?` (${updateState.progress}%)`:'…'}`:
              updateState.status==='installing'?`Installazione versione v${updateState.remoteVersion} in corso…`:
              updateState.status==='error'?'Verifica aggiornamenti non riuscita':
              'Aggiornamenti automatici da GitHub Releases'
            }</strong>
            <span>{updateState.message||(hasDesktopBridge?'All\'avvio l\'app verifica automaticamente nuove release compatibili col tuo canale.':'In modalità sviluppo web il controllo automatico è disattivo; usa la versione installata su Windows.')}</span>
          </div>
          {updateState.status==='downloading'&&<progress className="updateProgress" max={100} value={updateState.progress??0}/>}
          <div className="updateActions">
            {updateState.status==='available'&&<button type="button" className="btn primary small" disabled={isBusyUpdate} onClick={this.installUpdate}><Icon name="down" size={15}/> Aggiorna ora a v{updateState.remoteVersion}</button>}
            <button type="button" className="btn light small" disabled={isBusyUpdate} onClick={this.checkUpdates}><Icon name="refresh" size={15}/> {updateState.status==='checking'?'Controllo…':'Controlla aggiornamenti'}</button>
            <button type="button" className="btn plain small" onClick={()=>this.openRepoUrl(updateState.releaseUrl||appInfo.releasesUrl)}>Apri GitHub Releases</button>
          </div>
        </div>
        {appInfo.canUninstall&&<div className="uninstallRow"><button type="button" className="btn danger small" onClick={this.uninstallApp}><Icon name="trash" size={15}/> Disinstalla {appInfo.displayName}</button><small>Rimuove il programma installato senza toccare i tuoi PDF.</small></div>}
      </div>
      <div className="secondaryCard"><h2>Esportazione locale</h2><label className="checkOption"><input type="checkbox" checked={this.state.csv} onChange={e=>this.setState({csv:e.target.checked})}/> Includi indice CSV nell'archivio ZIP</label><p>Le impostazioni e i documenti restano sul tuo PC. Solo la verifica della versione contatta GitHub, senza mai inviare alcun file o dato personale.</p><button className="btn light" onClick={()=>this.route(this.state.fileMeta&&this.state.groups.length?'review':'home')}>Indietro</button></div>
    </div>;}
  renderHelp(){return <div className="secondaryPage"><div className="eyebrow">ASSISTENZA</div><h1>Guida rapida</h1><div className="secondaryCard"><h2>Tre passi per lavorare sui PDF</h2><p>1. Apri uno strumento dalla schermata iniziale. 2. Scegli o trascina i tuoi PDF e segui le indicazioni sullo schermo. 3. Scarica il risultato. Non devi creare un account.</p><h2>Oscura dati</h2><p>Carica un PDF: la pagina si adatta completamente alla finestra. Clicca una miniatura per cambiare pagina senza ingrandimenti. Premi «Apri editor grande» oppure fai doppio clic sulla pagina per una vista più ampia. Usa la rotellina per scorrere, «Sposta pagina» per trascinarla e «Seleziona area» per creare i rettangoli. Puoi spostare e ridimensionare ogni rettangolo dagli angoli, annullare e ripristinare e usare «Adatta pagina» o «Larghezza» per regolare lo zoom. Premi «Verifica e scarica PDF», controlla il riepilogo e conferma l'eliminazione permanente. Il file originale resta intatto. Puoi anche attivare «Converti anche in PDF/A-2b».</p><h2>Converti PDF/A</h2><p>Apri «Converti in PDF/A»: seleziona uno o più documenti, avvia la conversione e scarica il PDF oppure lo ZIP. La verifica ISO completa richiede un validatore indipendente come veraPDF. La conversione può invalidare le firme digitali.</p><h2>Divisione PDF</h2><p>Apri «Dividi moduli», «Separa pagoPA» oppure «Dividi per pagine»: dopo il caricamento l'analisi si avvia automaticamente. Controlla i gruppi proposti e correggi, se necessario, nomi e intervalli. Infine premi «Esporta» per scaricare lo ZIP.</p><button className="btn light" onClick={this.goHome}>Torna agli strumenti</button></div></div>}
  render(){const {screen,notice,error,busy,appInfo,updateState,updateDismissed}=this.state;const isBeta=appInfo.channel==='beta';return <div className="appFrame"><header className="appHeader"><button className="brand" type="button" onClick={this.goHome} title="Torna a tutti gli strumenti"><span className={'brandIcon'+(isBeta?' beta':'')}><Icon name="files" size={21}/></span><span className="brandText"><strong>PDF<span> Suite</span>{isBeta&&<em className="brandBeta">BETA</em>}</strong><small>{isBeta?`VERSIONE BETA · v${appInfo.version}`:`STRUMENTI PER I DOCUMENTI · v${appInfo.version}`}</small></span></button><div className="headerRight">{updateState.status==='available'&&<button type="button" className="updateHeaderPill" onClick={()=>this.route('settings')} title="Nuovo aggiornamento disponibile"><Icon name="down" size={14}/> Aggiornamento v{updateState.remoteVersion}</button>}{(updateState.status==='downloading'||updateState.status==='installing')&&<button type="button" className="updateHeaderPill" onClick={()=>this.route('settings')}><Icon name="refresh" size={14}/> {updateState.status==='downloading'?`Download ${updateState.progress??0}%`:'Installazione…'}</button>}<span className="privacy"><Icon name="shield" size={15}/> I tuoi file restano sul PC</span></div></header><div className="appBody">{this.renderRail()}<main className="main">{updateState.status==='available'&&!updateDismissed&&screen!=='settings'&&<div className="updateBanner" role="status"><Icon name="down" size={17}/><span>È disponibile <strong>v{updateState.remoteVersion}</strong> (attuale: v{appInfo.version}).</span><button type="button" className="btn primary small" onClick={this.installUpdate}>Aggiorna ora</button><button type="button" className="btn light small" onClick={()=>this.setState({updateDismissed:true})}>Più tardi</button></div>}{screen==='home'?this.renderHome():screen==='tools'?<PDFTools key={this.state.tool} tool={this.state.tool} onBack={this.goHome}/>:screen==='upload'?this.renderUpload():screen==='review'?this.renderReview():screen==='settings'?this.renderSettings():this.renderHelp()}{(error||notice)&&<div className={'notice '+(error?'error':'')} role="status">{error?<Icon name="warn" size={18}/>:<Icon name={busy?'refresh':'check'} size={18}/>}<span>{error||notice}</span><button title="Chiudi messaggio" onClick={()=>this.setState({notice:'',error:''})}><Icon name="close" size={16}/></button></div>}</main></div>{this.renderExport()}{this.renderFull()}</div>}
}
// Se un componente dell'interfaccia genera un errore durante il rendering,
// mostra una schermata recuperabile invece di lasciare la finestra vuota.
class UIErrorBoundary extends React.Component<{children: React.ReactNode}, {failed: boolean}> {
  constructor(props: {children: React.ReactNode}) {super(props); this.state = {failed: false};}
  static getDerivedStateFromError() {return {failed: true};}
  componentDidCatch(error: Error) {console.error('Errore interfaccia PDF Suite:', error);}
  render() {
    if (this.state.failed) return <div className="secondaryPage" role="alert">
      <div className="secondaryCard">
        <h1>Impossibile mostrare questa schermata</h1>
        <p>Si è verificato un problema nell'interfaccia. Il PDF originale non è stato modificato.</p>
        <button className="btn primary" onClick={() => window.location.reload()}>Ricarica PDF Suite</button>
      </div>
    </div>;
    return this.props.children;
  }
}
const appRoot=document.getElementById('root');
if(appRoot)createRoot(appRoot).render(<UIErrorBoundary><PDFSuiteApp/></UIErrorBoundary>);

