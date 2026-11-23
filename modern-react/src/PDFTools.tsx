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
  const [drag, setDrag] = React.useState<{start: Point; end: Point} | null>(null);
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
      setPage(1); setBoxes([]); setDrag(null); setZoom(1);
      setRevision(Date.now());
      setNotice("Documento caricato. Il file originale resterà invariato.");
    } catch (err) {setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false); if (inputRef.current) inputRef.current.value = "";}
  }

  function coordinates(event: React.PointerEvent<SVGSVGElement>): Point {
    const r = event.currentTarget.getBoundingClientRect();
    return {x: clamp((event.clientX - r.left) / r.width), y: clamp((event.clientY - r.top) / r.height)};
  }

  function startDrawing(event: React.PointerEvent<SVGSVGElement>) {
    if (busy || boxes.length >= 500 || event.button !== 0) return;
    const point = coordinates(event);
    event.currentTarget.setPointerCapture(event.pointerId);
    setDrag({start: point, end: point});
  }

  function moveDrawing(event: React.PointerEvent<SVGSVGElement>) {
    if (drag) setDrag(prev => prev ? {...prev, end: coordinates(event)} : null);
  }

  function stopDrawing(event: React.PointerEvent<SVGSVGElement>) {
    if (!drag) return;
    const end = coordinates(event);
    const box: Box = {page, x0: Math.min(drag.start.x, end.x), y0: Math.min(drag.start.y, end.y),
      x1: Math.max(drag.start.x, end.x), y1: Math.max(drag.start.y, end.y)};
    if (box.x1 - box.x0 > 0.002 && box.y1 - box.y0 > 0.002) {
      setBoxes(prev => [...prev, box]); setNotice(""); setError("");
    }
    setDrag(null);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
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

  const currentRect = drag && {x0: Math.min(drag.start.x, drag.end.x),
    y0: Math.min(drag.start.y, drag.end.y),
    x1: Math.max(drag.start.x, drag.end.x), y1: Math.max(drag.start.y, drag.end.y)};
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
          <div className="tool-pagenav"><button className="btn small light" disabled={page <= 1} onClick={() => {setPage(p => p - 1); setDrag(null);}}>← Precedente</button><strong>Pagina {page} di {file.pages}</strong><button className="btn small light" disabled={page >= file.pages} onClick={() => {setPage(p => p + 1); setDrag(null);}}>Successiva →</button></div>
          <div className="tool-canvas-scroll"><div className="tool-image-wrap" style={{width: `${Math.round(zoom * 100)}%`}}>
            <img draggable={false} src={`/api/page/${page}?rev=${revision}`} alt={`Pagina ${page} da oscurare`}/>
            <svg className="tool-draw-layer" viewBox="0 0 1000 1000" preserveAspectRatio="none"
              onPointerDown={startDrawing} onPointerMove={moveDrawing} onPointerUp={stopDrawing}
              onPointerCancel={() => setDrag(null)} aria-label="Disegna le aree da oscurare">
              {pageBoxes.map((box, index) => <rect key={index} x={box.x0 * 1000} y={box.y0 * 1000} width={(box.x1 - box.x0) * 1000} height={(box.y1 - box.y0) * 1000} fill="rgba(0,0,0,0.84)" stroke="#d9c6a4" strokeWidth="2" vectorEffect="non-scaling-stroke"/>)}
              {currentRect && <rect x={currentRect.x0 * 1000} y={currentRect.y0 * 1000} width={(currentRect.x1 - currentRect.x0) * 1000} height={(currentRect.y1 - currentRect.y0) * 1000} fill="rgba(0,0,0,0.52)" stroke="#e49b50" strokeWidth="3" strokeDasharray="7 5" vectorEffect="non-scaling-stroke"/>}
            </svg>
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
