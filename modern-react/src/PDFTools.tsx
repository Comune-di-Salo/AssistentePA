import * as React from "react";
import "./tools.css";

export type PDFTool = "redact" | "pdfa";
type Upload = {filename: string; pages: number; signatureFlag: number};
type Box = {page: number; x0: number; y0: number; x1: number; y1: number};
type Point = {x: number; y: number};

function basename(name: string) {
  return name.replace(/\.pdf$/i, "").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").slice(0, 90) || "Documento";
}

function downloadPDF(blob: Blob, filename: string) {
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
  const isRedact = tool === "redact";
  const pageBoxes = boxes.filter(box => box.page === page);

  async function upload(candidate?: File) {
    if (!candidate || busy) return;
    if (!/\.pdf$/i.test(candidate.name)) {setError("Seleziona un documento PDF."); return;}
    if (candidate.size > 80 * 1024 * 1024) {setError("Il limite per documento è 80 MB."); return;}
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
      downloadPDF(blob, basename(file.filename) + suffix + ".pdf");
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
        <p>{isRedact ? "Seleziona con il mouse le informazioni da rimuovere definitivamente." : "Prepara un documento PDF/A-2b per la conservazione documentale."}</p>
      </div>
      <button type="button" className="btn light" onClick={onBack}>← Panoramica</button>
    </div>

    <div className="tool-steps">
      <span className="completed">01 · Carica PDF</span><span>›</span>
      <span className={file ? "completed" : ""}>{isRedact ? "02 · Seleziona aree" : "02 · Verifica documento"}</span><span>›</span>
      <span>03 · Esporta</span>
    </div>

    <input ref={inputRef} type="file" accept=".pdf,application/pdf" className="tool-hidden" aria-label="Carica un PDF"
      onChange={event => upload(event.target.files?.[0])}/>

    {!file ? <div className="tool-upload" onDragOver={event => event.preventDefault()} onDrop={event => {event.preventDefault(); upload(event.dataTransfer.files?.[0]);}}>
      <div className="tool-upload-icon">{isRedact ? "▣" : "PDF/A"}</div>
      <h2>Trascina qui il documento</h2>
      <p>Oppure scegli un PDF dal computer. Puoi lavorare anche su documenti scansionati.</p>
      <button className="btn primary" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>{busy ? "Caricamento…" : "Seleziona PDF"}</button>
      <small>Massimo 80 MB · Solo elaborazione locale · Nessun caricamento su cloud</small>
    </div> : <>
      <div className="tool-filebar">
        <div className="tool-filemark">PDF</div>
        <div className="tool-filename"><strong title={file.filename}>{file.filename}</strong><span>{file.pages} {file.pages === 1 ? "pagina" : "pagine"} · Documento originale conservato</span></div>
        <button className="btn small light" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>Cambia PDF</button>
      </div>

      {file.signatureFlag > 0 && <div className="tool-warning" role="alert">Questo PDF contiene campi firma: conversione e oscuramento possono invalidare le firme digitali. Conserva l'originale e verifica il risultato.</div>}

      {isRedact ? <div className="tool-redaction-workspace">
        <section className="tool-preview">
          <div className="tool-panel-head"><div><h2>Anteprima e selezione</h2><p>Trascina il mouse per disegnare un rettangolo nero sulle informazioni da eliminare.</p></div><div className="tool-zoom"><button type="button" onClick={() => setZoom(z => Math.max(0.8, +(z - 0.2).toFixed(2)))} disabled={zoom <= 0.8}>−</button><span>{Math.round(zoom * 100)}%</span><button type="button" onClick={() => setZoom(z => Math.min(2, +(z + 0.2).toFixed(2)))} disabled={zoom >= 2}>+</button></div></div>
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
          <div className="tool-mark-list">{boxes.length === 0 ? <div className="tool-empty-mark">Nessuna area selezionata. Apri la pagina che contiene i dati sensibili e disegna un riquadro sopra ciascun dato.</div>
            : boxes.map((box, index) => <div className="tool-mark" key={index}><div><strong>Oscuramento {index + 1}</strong><span>Pagina {box.page}</span></div><button type="button" title={`Rimuovi oscuramento ${index + 1}`} onClick={() => setBoxes(prev => prev.filter((_, i) => i !== index))}>Rimuovi</button></div>)}
          </div>
          <button className="tool-undo" type="button" disabled={boxes.length === 0} onClick={() => setBoxes(prev => prev.slice(0, -1))}>↶ Annulla ultima selezione</button>
          <div className="tool-privacy-tip"><strong>Prima di esportare</strong><p>Verifica pagina per pagina: data e luogo di nascita, codice fiscale, firme e altri dati personali. I riquadri sono manuali anche nei PDF scansionati.</p></div>
          <label className="tool-check"><input type="checkbox" checked={asPdfa} onChange={event => setAsPdfa(event.target.checked)}/> <span>Converti anche in PDF/A-2b</span></label>
          <button className="btn primary tool-export" disabled={busy || boxes.length === 0} type="button" onClick={exportFile}>{busy ? "Elaborazione…" : asPdfa ? "Oscura e crea PDF/A" : "Applica e scarica PDF"}</button>
          <small className="tool-hint">Il testo e i pixel interessati vengono rimossi, non soltanto coperti. Non si modifica il file originale.</small>
        </aside>
      </div> : <div className="tool-pdfa-workspace">
        <div className="tool-pdfa-icon">A</div>
        <div><div className="eyebrow">FORMATO DI ARCHIVIAZIONE</div><h2>PDF/A-2b</h2><p>Converte il PDF incorporando un profilo colore sRGB e le informazioni PDF/A necessarie all'archiviazione. Il formato delle pagine (A4, A3 ecc.) non viene volutamente modificato.</p>
          <div className="tool-pdfa-features"><span>✓ Elaborazione offline</span><span>✓ Profilo colore integrato</span><span>✓ Pre-verifica automatica</span></div>
          <div className="tool-privacy-tip">La verifica automatica controlla la dichiarazione PDF/A-2b e la presenza dell'OutputIntent. Per certificare la conformità completa alla norma ISO è necessario un validatore indipendente come veraPDF.</div>
          <button className="btn primary" disabled={busy} type="button" onClick={exportFile}>{busy ? "Conversione in corso…" : "Converti e scarica PDF/A-2b"}</button>
        </div>
      </div>}
    </>}

    {(error || notice) && <div className={`tool-message ${error ? "tool-error" : ""}`} role={error ? "alert" : "status"}><span>{error || notice}</span><button type="button" onClick={() => {setError(""); setNotice("");}} aria-label="Chiudi messaggio">×</button></div>}
  </div>;
}
