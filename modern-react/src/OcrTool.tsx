import * as React from "react";
import type {
  DownloadProgress,
  OcrPageResult,
  OcrRunResponse,
  OcrStatusResponse,
  PiiStatus,
  UploadMeta,
} from "./types";

type OcrMode = "auto" | "force";
type OcrPreset = "fast" | "balanced" | "accurate";
type OutputFormat = "pdf" | "docx";

const MAX_PDF_SIZE = 80 * 1024 * 1024;

const TRIGGER_LABELS: Record<string, string> = {
  low_confidence: "Confidenza bassa",
  degraded: "Pagina degradata",
  complex_tables: "Tabelle complesse",
};

function sanitizeBaseName(name: string): string {
  return (
    name
      .replace(/(\.p7m)+$/i, "")
      .replace(/\.pdf$/i, "")
      .replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_")
      .trim()
      .slice(0, 90) || "Documento"
  );
}

function uploadContentType(name: string): string {
  return /\.p7m$/i.test(name) ? "application/pkcs7-mime" : "application/pdf";
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      const commaIdx = dataUrl.indexOf(",");
      resolve(commaIdx >= 0 ? dataUrl.slice(commaIdx + 1) : dataUrl);
    };
    reader.onerror = () => reject(new Error("Impossibile codificare il file esportato."));
    reader.readAsDataURL(blob);
  });
}

function triggerBrowserDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

function parentDirOf(filePath: string): string {
  const normalized = filePath.replace(/\\/g, "/");
  const idx = normalized.lastIndexOf("/");
  if (idx <= 0) return "";
  return filePath.slice(0, idx);
}

export function OcrTool({
  onBack,
  backLabel = "← Home",
  isOnline = true,
}: {
  onBack: () => void;
  backLabel?: string;
  isOnline?: boolean;
}) {
  const [file, setFile] = React.useState<UploadMeta | null>(null);
  const [page, setPage] = React.useState(1);
  const [revision, setRevision] = React.useState(0);
  const [dragActive, setDragActive] = React.useState(false);

  const [ocrStatus, setOcrStatus] = React.useState<OcrStatusResponse | null>(null);
  const [piiStatus, setPiiStatus] = React.useState<PiiStatus | null>(null);

  const [mode, setMode] = React.useState<OcrMode>("auto");
  const [preset, setPreset] = React.useState<OcrPreset>("balanced");
  const [aiFallback, setAiFallback] = React.useState(true);
  const [outputFormat, setOutputFormat] = React.useState<OutputFormat>("pdf");

  const [ocrRun, setOcrRun] = React.useState<OcrRunResponse | null>(null);
  const [uploading, setUploading] = React.useState(false);
  const [running, setRunning] = React.useState(false);
  const [exporting, setExporting] = React.useState(false);
  const [savedPath, setSavedPath] = React.useState("");
  const [notice, setNotice] = React.useState("");
  const [error, setError] = React.useState("");

  const inputRef = React.useRef<HTMLInputElement>(null);

  const refreshStatus = React.useCallback(async () => {
    try {
      const [ocrResp, piiResp] = await Promise.all([
        fetch("/api/ocr/status"),
        fetch("/api/pii/status"),
      ]);
      if (ocrResp.ok) {
        const ocrData = (await ocrResp.json()) as OcrStatusResponse;
        setOcrStatus(ocrData);
      }
      if (piiResp.ok) {
        const piiData = (await piiResp.json()) as PiiStatus;
        setPiiStatus(piiData);
      }
    } catch {
      // ignora in test offline senza mock
    }
  }, []);

  React.useEffect(() => {
    refreshStatus();
  }, [refreshStatus]);

  React.useEffect(() => {
    const downloading = piiStatus?.downloads?.ocr?.status === "downloading";
    if (!downloading) return;
    const timer = window.setInterval(() => {
      refreshStatus();
    }, 700);
    return () => window.clearInterval(timer);
  }, [piiStatus, refreshStatus]);

  async function handleDownloadOcrModels() {
    if (!isOnline) {
      setError("Download modelli OCR disabilitato perché non c'è connessione a internet.");
      return;
    }
    setError("");
    try {
      const resp = await fetch("/api/pii/download-ocr", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      const dl = (await resp.json().catch(() => null)) as DownloadProgress | null;
      if (!resp.ok) {
        throw new Error((dl as any)?.error || "Impossibile avviare il download OCR.");
      }
      setNotice("Download modelli OCR locali avviato (~65 MB).");
      await refreshStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleFileUpload(candidate?: File | null) {
    if (!candidate || uploading || running || exporting) return;
    if (!/\.(pdf|p7m)$/i.test(candidate.name)) {
      setError("Seleziona un documento .pdf, .pdf.p7m o .p7m.");
      return;
    }
    if (candidate.size > MAX_PDF_SIZE) {
      setError("Il limite per documento è 80 MB.");
      return;
    }

    setUploading(true);
    setError("");
    setNotice("");
    setSavedPath("");
    try {
      const resp = await fetch("/api/upload", {
        method: "POST",
        headers: {
          "Content-Type": uploadContentType(candidate.name),
          "X-Pdf-Name": encodeURIComponent(candidate.name),
        },
        body: await candidate.arrayBuffer(),
      });
      const meta = await resp.json().catch(() => ({error: "Caricamento non riuscito"}));
      if (!resp.ok) {
        throw new Error(meta.error || "Caricamento non riuscito");
      }
      const uploaded = meta as UploadMeta;
      setFile(uploaded);
      setPage(1);
      setRevision(Date.now());
      setOcrRun(null);
      setNotice(
        uploaded.extractedFromP7m
          ? `Busta firmata ${uploaded.originalFilename || candidate.name} sbustata automaticamente (${uploaded.pages} pagine).`
          : `Documento ${uploaded.filename} caricato (${uploaded.pages} pagine).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function handleRunOcr() {
    if (!file || running || uploading || exporting) return;
    setRunning(true);
    setError("");
    setSavedPath("");
    setNotice("Elaborazione OCR ibrida in corso (Livello 1 ONNX -> eventuale fallback AI)…");
    try {
      const resp = await fetch("/api/ocr/run", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mode, preset, aiFallback}),
      });
      const data = await resp.json().catch(() => ({error: "Elaborazione OCR non riuscita"}));
      if (!resp.ok) {
        throw new Error(data.error || "Elaborazione OCR non riuscita");
      }
      const run = data as OcrRunResponse;
      setOcrRun(run);
      const confPct = Math.round((run.avgConfidence || 0) * 100);
      const aiCount = run.aiFallbackPages?.length || 0;
      const cacheCount = run.cacheHits || 0;
      setNotice(
        `OCR completato su ${run.pages} pagine · Confidenza media ${confPct}%` +
          (aiCount > 0 ? ` · Fallback AI su ${aiCount} pag.` : "") +
          (cacheCount > 0 ? ` · Cache SHA-256: ${cacheCount} pag.` : "")
      );
      await refreshStatus();
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  }

  async function handleExport(formatOverride?: OutputFormat) {
    if (!file || exporting || running || uploading) return;
    const fmt = formatOverride || outputFormat;
    setExporting(true);
    setError("");
    setSavedPath("");
    setNotice(
      fmt === "pdf"
        ? "Generazione PDF ricercabile con livello di testo invisibile…"
        : "Generazione documento Word (.docx) formattato…"
    );
    try {
      const resp = await fetch("/api/ocr/export", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({format: fmt, mode, preset, aiFallback}),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({error: "Esportazione OCR non riuscita"}));
        throw new Error(errBody.error || "Esportazione OCR non riuscita");
      }
      const blob = await resp.blob();
      const suggestedName = `${sanitizeBaseName(file.filename)}_OCR.${fmt}`;
      const desktopBridge = (window as any).pdfSuiteDesktop;

      if (desktopBridge?.saveFile) {
        const base64Data = await blobToBase64(blob);
        const filters =
          fmt === "pdf"
            ? [{name: "PDF ricercabile (*.pdf)", extensions: ["pdf"]}]
            : [{name: "Documento Word (*.docx)", extensions: ["docx"]}];
        const saveRes = await desktopBridge.saveFile({
          title: fmt === "pdf" ? "Salva PDF ricercabile" : "Salva documento Word (.docx)",
          defaultPath: suggestedName,
          filters,
          base64Data,
        });
        if (saveRes?.cancelled) {
          setNotice("Salvataggio annullato.");
          return;
        }
        if (saveRes?.error) {
          throw new Error(saveRes.error);
        }
        setSavedPath(String(saveRes?.path || suggestedName));
        setNotice(`File salvato in: ${saveRes?.path || suggestedName}`);
        return;
      }

      const showSaveFilePicker = (window as any).showSaveFilePicker;
      if (typeof showSaveFilePicker === "function") {
        try {
          const handle = await showSaveFilePicker({
            suggestedName,
            types: [
              fmt === "pdf"
                ? {description: "Documento PDF ricercabile", accept: {"application/pdf": [".pdf"]}}
                : {
                    description: "Documento Word (.docx)",
                    accept: {
                      "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
                    },
                  },
            ],
          });
          const writable = await handle.createWritable();
          await writable.write(blob);
          await writable.close();
          const chosenName = handle.name || suggestedName;
          setSavedPath(chosenName);
          setNotice(`File salvato: ${chosenName}`);
          return;
        } catch (pickerErr: any) {
          if (pickerErr?.name === "AbortError") {
            setNotice("Salvataggio annullato.");
            return;
          }
          // Se il browser blocca showSaveFilePicker, prosegui con download standard
        }
      }

      triggerBrowserDownload(blob, suggestedName);
      setNotice(`Esportazione completata: ${suggestedName}`);
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  function handleDrop(e: React.DragEvent<HTMLElement>) {
    e.preventDefault();
    setDragActive(false);
    const dropped = e.dataTransfer?.files?.[0];
    if (dropped) {
      handleFileUpload(dropped);
    }
  }

  const currentPageResult: OcrPageResult | undefined = ocrRun?.pageResults?.find(p => p.page === page);
  const ocrAvailable = ocrStatus ? ocrStatus.available : piiStatus?.ocrAvailable !== false;
  const ocrDl = piiStatus?.downloads?.ocr;
  const isDownloadingOcr = ocrDl?.status === "downloading";
  const busy = uploading || running || exporting;

  return (
    <div className="tool-page ocr-page">
      <div className="tool-heading">
        <div>
          <div className="eyebrow">STRUMENTO TRASVERSALE · OCR IBRIDO</div>
          <h1>OCR PDF &amp; Documenti Firmati</h1>
          <p>
            Estrai testo ricercabile da PDF o buste <code>.p7m</code> / <code>.pdf.p7m</code> con motore ONNX locale,
            cache SHA-256 e fallback AI automatico solo su pagine a bassa confidenza, degradate o tabellari.
          </p>
        </div>
        <button type="button" className="btn light" onClick={onBack}>
          {backLabel}
        </button>
      </div>

      <input
        ref={inputRef}
        type="file"
        aria-label="Carica un file PDF, .pdf.p7m o .p7m"
        accept=".pdf,.p7m,application/pdf,application/pkcs7-mime"
        className="tool-hidden"
        onChange={e => handleFileUpload(e.target.files?.[0])}
      />

      {!ocrAvailable && (
        <div className="tool-warning ocr-model-banner">
          <div>
            <strong>Motore OCR ONNX locale non ancora scaricato.</strong>{" "}
            <span>
              {isDownloadingOcr
                ? `Download in corso (${Math.round(ocrDl?.progress || 0)}%)…`
                : "Scarica i modelli PaddleOCR ONNX (~65 MB) per abilitare l'OCR deterministico offline."}
            </span>
          </div>
          <button
            type="button"
            className="btn small primary"
            disabled={!isOnline || isDownloadingOcr}
            onClick={handleDownloadOcrModels}
          >
            {isDownloadingOcr ? "Download in corso…" : "Scarica OCR locale"}
          </button>
        </div>
      )}

      {!file ? (
        <section
          className={`tool-upload ${dragActive ? "tool-pdfa-drop-active" : ""}`}
          onDragOver={e => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
        >
          <div className="tool-upload-icon">OCR</div>
          <h2>{uploading ? "Sbustamento e caricamento in corso…" : "Trascina qui il file PDF o .pdf.p7m"}</h2>
          <p>
            Supporta file <strong>.pdf</strong>, <strong>.pdf.p7m</strong> e <strong>.p7m</strong> (DER, BER, PEM, Base64).
            Lo sbustamento avviene in memoria senza alterare il file firmato originale.
          </p>
          <button
            type="button"
            className="btn primary"
            disabled={uploading}
            onClick={() => inputRef.current?.click()}
          >
            {uploading ? "Lettura in corso…" : "Scegli PDF o .p7m"}
          </button>
          <small>
            Livello 1: ONNX locale + cache SHA-256 · Livello 2: Fallback AI automatico su confidenza bassa / tabelle · Output: PDF o DOCX
          </small>
        </section>
      ) : (
        <div
          className={`ocr-workspace ${dragActive ? "tool-pdfa-drop-active" : ""}`}
          onDragOver={e => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
        >
          <div className="tool-filebar ocr-filebar">
            <div className="tool-filemark">{file.extractedFromP7m ? "P7M" : "PDF"}</div>
            <div className="tool-filename">
              <strong>{file.filename}</strong>
              <span>
                {file.pages} pagine
                {file.extractedFromP7m && file.originalFilename
                  ? ` · Sbustato da ${file.originalFilename}`
                  : ""}
                {file.hasSignatures ? " · Firma rilevata" : ""}
              </span>
            </div>
            <button
              type="button"
              className="btn small light"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
            >
              Cambia file
            </button>
          </div>

          <div className="ocr-grid">
            <section className="tool-preview ocr-preview-card">
              <div className="tool-panel-head">
                <div>
                  <h2>Anteprima documento</h2>
                  <p>Verifica visiva della pagina {page} di {file.pages}</p>
                </div>
                <div className="tool-pdfa-pagenav">
                  <button
                    type="button"
                    className="btn small light"
                    disabled={page <= 1}
                    onClick={() => setPage(p => Math.max(1, p - 1))}
                  >
                    ← Prec.
                  </button>
                  <span>
                    Pagina {page} / {file.pages}
                  </span>
                  <button
                    type="button"
                    className="btn small light"
                    disabled={page >= file.pages}
                    onClick={() => setPage(p => Math.min(file.pages, p + 1))}
                  >
                    Succ. →
                  </button>
                </div>
              </div>
              <div className="tool-pdfa-preview-stage ocr-preview-stage">
                <img
                  src={`/api/page/${page}?rev=${revision}`}
                  alt={`Anteprima pagina ${page} di ${file.filename}`}
                />
              </div>
              <div className="tool-preview-caption">
                Trascina un altro PDF o .p7m in quest'area per sostituire il documento corrente.
              </div>
            </section>

            <section className="tool-options ocr-controls-card">
              <div className="tool-panel-head">
                <div>
                  <h2>Pipeline OCR ibrida &amp; Export</h2>
                  <p>Livello 1 deterministico (ONNX) + eventuale Livello 2 AI</p>
                </div>
              </div>

              <div className="ocr-form">
                <label className="ocr-field">
                  <span>Modalità pagine</span>
                  <select
                    value={mode}
                    disabled={busy}
                    onChange={e => setMode(e.target.value as OcrMode)}
                  >
                    <option value="auto">Automatica (solo pagine scansionate)</option>
                    <option value="force">Forza OCR su tutte le pagine</option>
                  </select>
                </label>

                <label className="ocr-field">
                  <span>Qualità modello ONNX</span>
                  <select
                    value={preset}
                    disabled={busy}
                    onChange={e => setPreset(e.target.value as OcrPreset)}
                  >
                    <option value="fast">Fast (veloce)</option>
                    <option value="balanced">Balanced (consigliato)</option>
                    <option value="accurate">Accurate (massima precisione layout)</option>
                  </select>
                </label>

                <label className="tool-check ocr-check">
                  <input
                    type="checkbox"
                    checked={aiFallback}
                    disabled={busy}
                    onChange={e => setAiFallback(e.target.checked)}
                  />
                  <span>Fallback automatico AI (bassa confidenza, pagine degradate, tabelle complesse)</span>
                </label>

                <button
                  type="button"
                  className="btn primary ocr-action-btn"
                  disabled={busy}
                  onClick={handleRunOcr}
                >
                  {running ? "Elaborazione OCR…" : "Esegui anteprima OCR"}
                </button>

                {ocrRun && (
                  <div className="ocr-summary-box" aria-live="polite">
                    <div className="ocr-summary-metrics">
                      <span className="tool-pdfa-badge ok">
                        Confidenza media {Math.round(ocrRun.avgConfidence * 100)}%
                      </span>
                      <span className="tool-pdfa-badge preflight">
                        OCR: {ocrRun.ocrPages.length}/{ocrRun.pages} pag.
                      </span>
                      {ocrRun.aiFallbackPages.length > 0 && (
                        <span className="tool-pdfa-badge meta">
                          AI: {ocrRun.aiFallbackPages.length} pag.
                        </span>
                      )}
                      {ocrRun.cacheHits > 0 && (
                        <span className="tool-pdfa-badge preflight">
                          Cache SHA-256: {ocrRun.cacheHits}
                        </span>
                      )}
                    </div>

                    {currentPageResult && (
                      <div className="ocr-page-result">
                        <div className="ocr-page-result-head">
                          <strong>
                            Testo pagina {page} ({currentPageResult.engine || "onnx"} ·{" "}
                            {Math.round(currentPageResult.avgConfidence * 100)}%)
                          </strong>
                          {currentPageResult.triggers && currentPageResult.triggers.length > 0 && (
                            <div className="ocr-trigger-pills">
                              {currentPageResult.triggers.map(tr => (
                                <span key={tr} className="ocr-trigger-pill">
                                  {TRIGGER_LABELS[tr] || tr}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                        <textarea
                          readOnly
                          aria-label={`Testo estratto pagina ${page}`}
                          value={currentPageResult.text || "(Nessun testo rilevato in questa pagina)"}
                          rows={7}
                        />
                      </div>
                    )}
                  </div>
                )}

                <div className="ocr-export-box">
                  <span className="ocr-export-title">Formato di output</span>
                  <div className="ocr-format-choices" role="radiogroup" aria-label="Formato di output OCR">
                    <label className={`ocr-format-choice ${outputFormat === "pdf" ? "selected" : ""}`}>
                      <input
                        type="radio"
                        name="ocrOutputFormat"
                        value="pdf"
                        checked={outputFormat === "pdf"}
                        onChange={() => setOutputFormat("pdf")}
                      />
                      <div>
                        <strong>.pdf ricercabile</strong>
                        <small>Livello di testo invisibile selezionabile</small>
                      </div>
                    </label>
                    <label className={`ocr-format-choice ${outputFormat === "docx" ? "selected" : ""}`}>
                      <input
                        type="radio"
                        name="ocrOutputFormat"
                        value="docx"
                        checked={outputFormat === "docx"}
                        onChange={() => setOutputFormat("docx")}
                      />
                      <div>
                        <strong>.docx formattato</strong>
                        <small>Titoli, paragrafi, elenchi e tabelle</small>
                      </div>
                    </label>
                  </div>

                  <button
                    type="button"
                    className="btn primary ocr-action-btn"
                    disabled={busy}
                    onClick={() => handleExport()}
                  >
                    {exporting
                      ? "Esportazione in corso…"
                      : outputFormat === "pdf"
                        ? "Salva PDF ricercabile…"
                        : "Salva Word (.docx)…"}
                  </button>

                  {savedPath && (
                    <div className="ocr-saved-path">
                      <span>Salvato in: <code>{savedPath}</code></span>
                      {(window as any).pdfSuiteDesktop?.openFolder && parentDirOf(savedPath) && (
                        <button
                          type="button"
                          className="btn small light"
                          onClick={() => (window as any).pdfSuiteDesktop.openFolder(parentDirOf(savedPath))}
                        >
                          Apri cartella
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </section>
          </div>
        </div>
      )}

      {(error || notice) && (
        <div className={`tool-message ${error ? "tool-error" : ""}`} role="status">
          <span>{error || notice}</span>
          <button
            type="button"
            aria-label="Chiudi avviso"
            onClick={() => {
              setError("");
              setNotice("");
            }}
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
}
