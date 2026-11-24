import * as React from "react";
import JSZip from "jszip";
import "./tools.css";

export type PDFTool = "redact" | "pdfa";
type Upload = {filename: string; pages: number; signatureFlag: number};
type Box = {page: number; x0: number; y0: number; x1: number; y1: number};
type Point = {x: number; y: number};
type BatchStatus = "pending" | "converting" | "completed" | "failed";
type BatchItem = {id: number; source: File; status: BatchStatus; message?: string};
const MAX_PDF_SIZE = 80 * 1024 * 1024;
const MAX_BATCH_FILES = 30;
const MAX_BATCH_SIZE = 500 * 1024 * 1024;

function basename(name: string) {
  return name.replace(/\.pdf$/i, "").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").slice(0, 90) || "Documento";
}

function downloadFile(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

async function downloadResult(url: string, input: object) {
  const response = await fetch(url, {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({error: "Operazione non riuscita"}));
    throw new Error(body.error || "Impossibile completare l'operazione");
  }
  if (!response.headers.get("Content-Type")?.includes("application/pdf")) {
    throw new Error("Il motore non ha restituito un PDF valido");
  }
  return response.blob();
}

function clamp(value: number) {return Math.max(0, Math.min(1, value));}

export function PDFTools({tool, onBack}: {tool: PDFTool; onBack: () => void}) {
  const [file, setFile] = React.useState<Upload | null>(null);
  const [page, setPage] = React.useState(1);
  const [revision, setRevision] = React.useState(0);
  const [boxes, setBoxes] = React.useState<Box[]>([]);
  const dragRef = React.useRef<{start: Point; end: Point} | null>(null);
  const previewRef = React.useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = React.useState(1);
  const [asPdfa, setAsPdfa] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [notice, setNotice] = React.useState("");
  const inputRef = React.useRef<HTMLInputElement>(null);
  const batchIdRef = React.useRef(0);
  const [batch, setBatch] = React.useState<BatchItem[]>([]);
  const [batchProgress, setBatchProgress] = React.useState(0);
  const isRedact = tool === "redact";
  const hasSelection = isRedact ? Boolean(file) : batch.length > 0;
  const pageBoxes = boxes.filter(box => box.page === page);

  async function upload(candidate?: File) {
    if (!candidate || busy) return;
    if (!/\.pdf$/i.test(candidate.name)) {setError("Seleziona un documento PDF."); return;}
    if (candidate.size > MAX_PDF_SIZE) {setError("Il limite per documento è 80 MB."); return;}
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch("/api/upload", {
        method: "POST",
        headers: {"Content-Type": "application/pdf", "X-Pdf-Name": encodeURIComponent(candidate.name)},
        body: await candidate.arrayBuffer(),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Caricamento non riuscito");
      setFile(result as Upload);
      setPage(1); setBoxes([]); cancelDrawing(); setZoom(1);
      setRevision(Date.now());
      setNotice("Documento caricato. Il file originale resterà invariato.");
    } catch (err) {setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false); if (inputRef.current) inputRef.current.value = "";}
  }

  function addBatchFiles(candidates: File[]) {
    if (busy || candidates.length === 0) return;
    setError(""); setNotice(""); setBatchProgress(0);
    const rejected: string[] = [];
    const accepted: BatchItem[] = [];
    const known = new Set(batch.map(item => `${item.source.name}\u0000${item.source.size}\u0000${item.source.lastModified}`));
    let size = batch.reduce((total, item) => total + item.source.size, 0);
    for (const source of candidates) {
      const identity = `${source.name}\u0000${source.size}\u0000${source.lastModified}`;
      if (!/\.pdf$/i.test(source.name)) {rejected.push(`${source.name}: non è un PDF`); continue;}
      if (source.size > MAX_PDF_SIZE) {rejected.push(`${source.name}: supera 80 MB`); continue;}
      if (known.has(identity)) {rejected.push(`${source.name}: già nell'elenco`); continue;}
      if (batch.length + accepted.length >= MAX_BATCH_FILES || size + source.size > MAX_BATCH_SIZE) {
        rejected.push(`${source.name}: raggiunto il limite di 30 PDF o 500 MB complessivi`);
        continue;
      }
      known.add(identity); size += source.size;
      accepted.push({id: ++batchIdRef.current, source, status: "pending"});
    }
    if (accepted.length) setBatch(previous => [...previous, ...accepted]);
    if (rejected.length) setError(rejected.slice(0, 4).join(" · ") + (rejected.length > 4 ? ` · e altri ${rejected.length - 4} file esclusi` : ""));
    if (inputRef.current) inputRef.current.value = "";
  }

  function markBatchItem(id: number, status: BatchStatus, message?: string) {
    setBatch(previous => previous.map(item => item.id === id ? {...item, status, message} : item));
  }

  async function convertBatch() {
    if (isRedact || busy || batch.length === 0) return;
    setBusy(true); setError(""); setBatchProgress(0);
    setBatch(previous => previous.map(item => ({...item, status: "pending", message: undefined})));
    const archive = new JSZip();
    const names = new Set<string>();
    let successes = 0;
    let signed = 0;
    let onlyResult: {blob: Blob; name: string} | null = null;
    try {
      for (const [index, item] of batch.entries()) {
        markBatchItem(item.id, "converting");
        setNotice(`Conversione ${index + 1} di ${batch.length}: ${item.source.name}`);
        try {
          const response = await fetch("/api/upload", {
            method: "POST",
            headers: {"Content-Type": "application/pdf", "X-Pdf-Name": encodeURIComponent(item.source.name)},
            body: await item.source.arrayBuffer(),
          });
          const meta = await response.json();
          if (!response.ok) throw new Error(meta.error || "Caricamento non riuscito");
          if (meta.signatureFlag > 0) signed += 1;
          const blob = await downloadResult("/api/pdfa", {});
          const stem = basename(item.source.name);
          let name = `${stem}_PDF-A-2b.pdf`;
          let number = 2;
          while (names.has(name.toLowerCase())) name = `${stem}_${number++}_PDF-A-2b.pdf`;
          names.add(name.toLowerCase());
          archive.file(name, blob);
          onlyResult = {blob, name};
          successes++;
          markBatchItem(item.id, "completed");
        } catch (err) {
          markBatchItem(item.id, "failed", err instanceof Error ? err.message : String(err));
        }
        setBatchProgress(index + 1);
      }
      if (successes === 1 && batch.length === 1 && onlyResult) {
        downloadFile(onlyResult.blob, onlyResult.name);
      } else if (successes > 0) {
        setNotice(`Preparazione ZIP: ${successes} PDF convertiti…`);
        const zip = await archive.generateAsync({type: "blob", compression: "STORE"});
        downloadFile(zip, "PDF_Suite_PDF-A-2b.zip");
      }
      const failures = batch.length - successes;
      if (failures) setError(`${failures} document${failures === 1 ? "o non è stato convertito" : "i non sono stati convertiti"}. Controlla gli errori nell'elenco e riprova. ${successes ? "I file riusciti sono stati scaricati." : ""}`);
      setNotice(successes ? `${successes} PDF/A-2b ${successes === 1 ? "creato" : "creati"} e scaricato${successes === 1 ? "" : "i"}${successes > 1 || batch.length > 1 ? " in un ZIP" : ""}. ${signed ? `Attenzione: ${signed} PDF con firma digitale, che può essere invalidata dalla conversione. ` : ""}Per verificare la conformità ISO completa usa veraPDF.` : "");
    } catch (err) {setNotice(""); setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false);}
  }

  function coordinates(event: React.PointerEvent<HTMLDivElement>): Point {
    const r = event.currentTarget.getBoundingClientRect();
    return {x: clamp((event.clientX - r.left) / Math.max(r.width, 1)),
      y: clamp((event.clientY - r.top) / Math.max(r.height, 1))};
  }

  function cancelDrawing() {
    dragRef.current = null;
    if (previewRef.current) previewRef.current.style.display = "none";
  }

  function updatePreview(start: Point, end: Point) {
    const element = previewRef.current;
    if (!element) return;
    element.style.display = "block";
    element.style.left = `${Math.min(start.x, end.x) * 100}%`;
    element.style.top = `${Math.min(start.y, end.y) * 100}%`;
    element.style.width = `${Math.abs(end.x - start.x) * 100}%`;
    element.style.height = `${Math.abs(end.y - start.y) * 100}%`;
  }

  function startDrawing(event: React.PointerEvent<HTMLDivElement>) {
    if (busy || boxes.length >= 500 || event.button !== 0) return;
    // Evita setPointerCapture e i re-render continui dell'intera anteprima.
    event.preventDefault();
    const point = coordinates(event);
    const next = {start: point, end: point};
    dragRef.current = next;
    updatePreview(point, point);
  }

  function moveDrawing(event: React.PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return;
    const next = {...dragRef.current, end: coordinates(event)};
    dragRef.current = next;
    updatePreview(next.start, next.end);
  }

  function stopDrawing(event: React.PointerEvent<HTMLDivElement>) {
    const current = dragRef.current;
    if (!current) return;
    cancelDrawing();
    const end = coordinates(event);
    const box: Box = {page, x0: Math.min(current.start.x, end.x), y0: Math.min(current.start.y, end.y),
      x1: Math.max(current.start.x, end.x), y1: Math.max(current.start.y, end.y)};
    if (box.x1 - box.x0 > 0.002 && box.y1 - box.y0 > 0.002) {
      setBoxes(prev => [...prev, box]); setNotice(""); setError("");
    }
  }

  async function exportFile() {
    if (!file || busy || (isRedact && boxes.length === 0)) return;
    if (isRedact && !window.confirm(`Applicare definitivamente ${boxes.length} oscuramenti al nuovo PDF? Le aree selezionate non saranno più recuperabili dal file esportato. L'originale resterà invariato.`)) return;
    setBusy(true); setError(""); setNotice(isRedact ? "Applicazione degli oscuramenti in corso…" : "Conversione PDF/A-2b in corso…");
    try {
      const blob = await downloadResult(isRedact ? "/api/redact" : "/api/pdfa",
        isRedact ? {boxes, pdfa: asPdfa} : {});
      const suffix = isRedact ? (asPdfa ? "_OSCURATO_PDF-A-2b" : "_OSCURATO") : "_PDF-A-2b";
      downloadFile(blob, basename(file.filename) + suffix + ".pdf");
      setNotice(isRedact
        ? `Esportazione completata: ${boxes.length} aree oscurate${asPdfa ? " e conversione PDF/A-2b" : ""}. Controlla il risultato prima di distribuirlo.`
        : "PDF/A-2b creato. Verificati metadati dichiarati e profilo colore; per la conformità ISO completa è necessaria una verifica indipendente con veraPDF.");
    } catch (err) {setNotice(""); setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false);}
  }

  return <div className="tool-page">
    <div className="tool-heading">
      <div>
        <div className="eyebrow">STRUMENTI PDF / {isRedact ? "PRIVACY" : "ARCHIVIAZIONE"}</div>
        <h1>{isRedact ? "Oscura dati sensibili" : "Converti in PDF/A"}</h1>
        <p>{isRedact ? "Carica un PDF, disegna le aree da eliminare e scarica il documento protetto." : "Scegli uno o più PDF, converti e scarica il risultato in pochi passaggi."}</p>
      </div>
      <button type="button" className="btn light" onClick={onBack}>← Tutti gli strumenti</button>
    </div>

    <div className="tool-steps">
      <span className={hasSelection ? "completed" : "current"}><b>{hasSelection ? "✓" : "1"}</b> Scegli {isRedact ? "il PDF" : "i PDF"}</span><i/>
      <span className={hasSelection ? "current" : ""}><b>2</b> {isRedact ? "Oscura le aree" : "Converti"}</span><i/>
      <span><b>3</b> Scarica</span>
    </div>

    <input ref={inputRef} type="file" accept=".pdf,application/pdf" multiple={!isRedact} className="tool-hidden"
      aria-label={isRedact ? "Carica un PDF" : "Carica uno o più PDF"}
      onChange={event => isRedact ? upload(event.target.files?.[0]) : addBatchFiles(Array.from(event.target.files || []))}/>

    {!hasSelection ? <div className="tool-upload" onDragOver={event => event.preventDefault()} onDrop={event => {event.preventDefault(); if (isRedact) upload(event.dataTransfer.files?.[0]); else addBatchFiles(Array.from(event.dataTransfer.files || []));}}>
      <div className="tool-upload-icon">{isRedact ? "▣" : "PDF/A"}</div>
      <h2>{isRedact ? "Trascina qui il tuo PDF" : "Trascina qui i tuoi PDF"}</h2>
      <p>{isRedact ? "Oppure scegli un documento dal computer, anche scansionato." : "Puoi selezionare più documenti insieme o aggiungerli in seguito."}</p>
      <button className="btn primary" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>{busy ? "Caricamento…" : isRedact ? "Seleziona PDF" : "Seleziona uno o più PDF"}</button>
      <small>{isRedact ? "Massimo 80 MB" : "Fino a 30 PDF · 80 MB ciascuno · 500 MB complessivi"} · Solo elaborazione locale · Nessun cloud</small>
    </div> : isRedact && file ? <>
      <div className="tool-filebar">
        <div className="tool-filemark">PDF</div>
        <div className="tool-filename"><strong title={file.filename}>{file.filename}</strong><span>{file.pages} {file.pages === 1 ? "pagina" : "pagine"} · Documento originale conservato</span></div>
        <button className="btn small light" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>Cambia PDF</button>
      </div>

      {file.signatureFlag > 0 && <div className="tool-warning" role="alert">Questo PDF contiene campi firma: conversione e oscuramento possono invalidare le firme digitali. Conserva l'originale e verifica il risultato.</div>}

      <div className="tool-redaction-workspace">
        <section className="tool-preview">
          <div className="tool-panel-head"><div><h2>Seleziona cosa oscurare</h2><p>Disegna un rettangolo nero sui dati da eliminare. Ripeti sulle altre pagine.</p></div><div className="tool-zoom"><button type="button" onClick={() => setZoom(z => Math.max(0.8, +(z - 0.2).toFixed(2)))} disabled={zoom <= 0.8}>−</button><span>{Math.round(zoom * 100)}%</span><button type="button" onClick={() => setZoom(z => Math.min(2, +(z + 0.2).toFixed(2)))} disabled={zoom >= 2}>+</button></div></div>
          <div className="tool-pagenav"><button className="btn small light" disabled={page <= 1} onClick={() => {setPage(p => p - 1); cancelDrawing();}}>← Precedente</button><strong>Pagina {page} di {file.pages}</strong><button className="btn small light" disabled={page >= file.pages} onClick={() => {setPage(p => p + 1); cancelDrawing();}}>Successiva →</button></div>
          <div className="tool-canvas-scroll"><div className="tool-image-wrap" style={{width: `${Math.round(zoom * 100)}%`}}>
            <img draggable={false} src={`/api/page/${page}?rev=${revision}`} alt={`Pagina ${page} da oscurare`}/>
            <div className="tool-draw-layer" onPointerDown={startDrawing} onPointerMove={moveDrawing}
              onPointerUp={stopDrawing} onPointerLeave={stopDrawing}
              onPointerCancel={cancelDrawing}
              aria-label="Disegna le aree da oscurare">
              {pageBoxes.map((box, index) => <div className="tool-redact-area" key={index}
                style={{left: `${box.x0 * 100}%`, top: `${box.y0 * 100}%`,
                  width: `${(box.x1 - box.x0) * 100}%`, height: `${(box.y1 - box.y0) * 100}%`}}/>)}
              <div ref={previewRef} className="tool-redact-area drawing" style={{display:"none"}}/>
            </div>
          </div></div>
          <div className="tool-preview-caption">Il nero indica le aree che saranno effettivamente eliminate nel PDF esportato.</div>
        </section>

        <aside className="tool-options">
          <div className="tool-panel-head"><div><h2>Aree selezionate</h2><p>{boxes.length} {boxes.length === 1 ? "oscuramento" : "oscuramenti"} complessivi</p></div></div>
          <div className="tool-mark-list">{boxes.length === 0 ? <div className="tool-empty-mark"><strong>Come iniziare</strong><p>1. Trova il dato sensibile nella pagina.</p><p>2. Trascina il mouse per coprirlo.</p><p>3. Premi «Scarica PDF oscurato».</p></div>
            : boxes.map((box, index) => <div className="tool-mark" key={index}><div><strong>Oscuramento {index + 1}</strong><span>Pagina {box.page}</span></div><button type="button" title={`Rimuovi oscuramento ${index + 1}`} onClick={() => setBoxes(prev => prev.filter((_, i) => i !== index))}>Rimuovi</button></div>)}
          </div>
          <button className="tool-undo" type="button" disabled={boxes.length === 0} onClick={() => setBoxes(prev => prev.slice(0, -1))}>↶ Annulla ultima selezione</button>
          <details className="tool-more"><summary>Prima di scaricare: cosa verificare</summary><p>Controlla tutte le pagine, comprese data e luogo di nascita, codice fiscale e firme. I riquadri sono manuali anche nei PDF scansionati.</p></details>
          <label className="tool-check"><input type="checkbox" checked={asPdfa} onChange={event => setAsPdfa(event.target.checked)}/> <span>Converti anche in PDF/A-2b</span></label>
          <button className="btn primary tool-export" disabled={busy || boxes.length === 0} type="button" onClick={exportFile}>{busy ? "Elaborazione…" : asPdfa ? "Scarica PDF oscurato in PDF/A" : "Scarica PDF oscurato"}</button>
          <small className="tool-hint">Il testo e i pixel interessati vengono rimossi, non soltanto coperti. Non si modifica il file originale.</small>
        </aside>
      </div>
    </> : <div className="tool-batch-workspace">
      <section className="tool-batch-panel">
        <div className="tool-batch-head">
          <div><div className="eyebrow">I TUOI FILE</div><h2>{batch.length} {batch.length === 1 ? "PDF pronto" : "PDF pronti"}</h2><p>Controlla i documenti prima della conversione.</p></div>
          <div className="tool-batch-actions"><button className="btn small light" type="button" disabled={busy || batch.length >= MAX_BATCH_FILES} onClick={() => inputRef.current?.click()}>+ Aggiungi PDF</button><button className="btn small plain" type="button" disabled={busy} onClick={() => {setBatch([]);setBatchProgress(0);setError("");setNotice("");}}>Svuota</button></div>
        </div>
        <div className="tool-batch-drop" onDragOver={event => event.preventDefault()} onDrop={event => {event.preventDefault(); addBatchFiles(Array.from(event.dataTransfer.files || []));}}>Trascina altri documenti qui per aggiungerli alla lista</div>
        <ul className="tool-batch-list" aria-label="Documenti per conversione PDF/A">
          {batch.map((item, index) => <li className="tool-batch-item" key={item.id}>
            <div className="tool-batch-number">{index + 1}</div>
            <div className="tool-batch-name"><strong title={item.source.name}>{item.source.name}</strong><span>{(item.source.size / 1024 / 1024).toLocaleString("it-IT", {maximumFractionDigits: 1})} MB</span>{item.message && <small role="alert">{item.message}</small>}</div>
            <span className={`tool-batch-status ${item.status}`} aria-label={`Stato: ${item.status}`}>
              {item.status === "pending" ? "In attesa" : item.status === "converting" ? "Conversione…" : item.status === "completed" ? "✓ Completato" : "✕ Errore"}
            </span>
            <button type="button" className="tool-batch-remove" title={`Rimuovi ${item.source.name}`} aria-label={`Rimuovi ${item.source.name}`} disabled={busy} onClick={() => {setBatch(previous => previous.filter(f => f.id !== item.id)); setBatchProgress(0); setError(""); setNotice("");}}>×</button>
          </li>)}
        </ul>
        <div className="tool-batch-footer"><span>{(batch.reduce((total, item) => total + item.source.size, 0) / 1024 / 1024).toLocaleString("it-IT", {maximumFractionDigits: 1})} MB totali · Massimo 30 documenti</span><span>{busy ? `${batchProgress} di ${batch.length} elaborati` : batch.length === 1 ? "Download PDF" : "Download ZIP"}</span></div>
        {busy && <progress className="tool-batch-progress" max={batch.length} value={batchProgress} aria-label="Avanzamento conversione PDF/A"/>}
      </section>
      <aside className="tool-batch-info">
        <div className="tool-pdfa-icon">A</div>
        <div className="eyebrow">PRONTO PER L'ARCHIVIAZIONE</div>
        <h2>Converti in PDF/A-2b</h2>
        <p>Ogni PDF verrà convertito separatamente. Le dimensioni delle pagine e i file originali rimarranno invariati.</p>
        <div className="tool-pdfa-features"><span>✓ Sul tuo PC</span><span>✓ Un PDF/A per file</span></div>
        <div className="tool-batch-result"><strong>Il tuo download</strong><span>{batch.length === 1 ? "1 documento PDF/A-2b" : `1 archivio ZIP con ${batch.length} PDF/A-2b`}</span></div>
        <button className="btn primary tool-batch-convert" disabled={busy} type="button" onClick={convertBatch}>{busy ? `Conversione ${batchProgress}/${batch.length}…` : batch.length === 1 ? "Converti e scarica PDF/A" : `Converti ${batch.length} PDF e scarica ZIP`}</button>
        <details className="tool-more batch"><summary>Informazioni sulla conversione</summary><p>La pre-verifica controlla i dati PDF/A e il profilo colore. Per la conformità ISO completa usa veraPDF. Le firme digitali possono perdere validità. Se un documento fallisce, gli altri vengono comunque esportati.</p></details>
      </aside>
    </div>}

    {(error || notice) && <div className={`tool-message ${error ? "tool-error" : ""}`} role={error ? "alert" : "status"}><span>{error || notice}</span><button type="button" onClick={() => {setError(""); setNotice("");}} aria-label="Chiudi messaggio">×</button></div>}
  </div>;
}
