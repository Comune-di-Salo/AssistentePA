import * as React from "react";
import JSZip from "jszip";
import "./tools.css";
import type {DownloadProgress, PiiStatus, PiiSuggestResponse, PiiSuggestion, UploadMeta} from "./types";

export type PDFTool = "redact" | "pdfa";
type Upload = UploadMeta;
type Box = {
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  id?: string;
  label?: string;
  labelIt?: string;
  text?: string;
  source?: string;
  validated?: boolean;
  enabled?: boolean;
  kind?: "manual" | "auto";
};
type Point = {x: number; y: number};
type Corner = "nw" | "ne" | "sw" | "se";
type EditorMode = "select" | "pan" | "toggle";
type DrawAction =
  | {kind: "create"; start: Point; end: Point}
  | {kind: "move" | "resize"; start: Point; end: Point; index: number; original: Box; corner?: Corner};
type BatchStatus = "pending" | "converting" | "completed" | "failed";
type BatchItem = {id: number; source: File; status: BatchStatus; message?: string};
const MAX_PDF_SIZE = 80 * 1024 * 1024;
const MAX_BATCH_FILES = 30;
const MAX_BATCH_SIZE = 500 * 1024 * 1024;
const PA_ADMIN_TAGS = new Set(["AMOUNT", "DATE", "TIME", "DOCID", "ORG"]);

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

function suggestionsToBoxes(suggestions: PiiSuggestion[]): Box[] {
  return suggestions.map(s => ({
    id: s.id,
    page: s.page,
    x0: s.x0,
    y0: s.y0,
    x1: s.x1,
    y1: s.y1,
    label: s.label,
    labelIt: s.labelIt,
    text: s.text,
    source: s.source,
    validated: s.validated,
    enabled: s.enabled !== false,
    kind: "auto",
  }));
}

export function PDFTools({
  tool,
  onBack,
  backLabel = "← Tutti gli strumenti",
  initialFile = null,
  initialPii = null,
  isOnline = true,
}: {
  tool: PDFTool;
  onBack: () => void;
  backLabel?: string;
  initialFile?: Upload | null;
  initialPii?: PiiSuggestResponse | null;
  isOnline?: boolean;
}) {
  const [file, setFile] = React.useState<Upload | null>(initialFile);
  const [page, setPage] = React.useState(1);
  const [revision, setRevision] = React.useState(() => (initialFile ? Date.now() : 0));
  const [boxes, setBoxes] = React.useState<Box[]>(() =>
    initialPii?.suggestions ? suggestionsToBoxes(initialPii.suggestions) : []
  );
  const [piiSummary, setPiiSummary] = React.useState<PiiSuggestResponse["summary"] | null>(
    initialPii?.summary || null
  );
  const [piiStatus, setPiiStatus] = React.useState<PiiStatus | null>(null);
  const [piiPanelOpen, setPiiPanelOpen] = React.useState(false);
  const [uninstallingModel, setUninstallingModel] = React.useState<"ner" | "ocr" | null>(null);
  const [ocrMode, setOcrMode] = React.useState<"auto" | "force" | "off">("auto");
  const [showDisabled, setShowDisabled] = React.useState(true);
  const [detecting, setDetecting] = React.useState(false);

  const dragRef = React.useRef<DrawAction | null>(null);
  const previewRef = React.useRef<HTMLDivElement>(null);
  const layerRef = React.useRef<HTMLDivElement>(null);
  const editingElementRef = React.useRef<HTMLElement | null>(null);
  const viewportRef = React.useRef<HTMLDivElement>(null);
  const panRef = React.useRef<{x: number; y: number; left: number; top: number} | null>(null);
  const [zoom, setZoom] = React.useState(1);
  const [fitPage, setFitPage] = React.useState(true);
  const [pageAspect, setPageAspect] = React.useState(595 / 842);
  const [viewportSize, setViewportSize] = React.useState({width: 0, height: 0});
  const [expanded, setExpanded] = React.useState(false);
  const [editorMode, setEditorMode] = React.useState<EditorMode>("select");
  const [selectedBox, setSelectedBox] = React.useState<number | null>(null);
  const [undoStack, setUndoStack] = React.useState<Box[][]>([]);
  const [redoStack, setRedoStack] = React.useState<Box[][]>([]);
  const [reviewOpen, setReviewOpen] = React.useState(false);
  const [reviewConfirmed, setReviewConfirmed] = React.useState(false);
  const [asPdfa, setAsPdfa] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [notice, setNotice] = React.useState(() =>
    initialFile && initialPii?.suggestions?.length
      ? `Caricato da Trasparenza con ${initialPii.suggestions.length} suggerimenti Rizzo PII: clicca sui tag o sull'anteprima per attivare, disattivare o aggiungere oscuramenti.`
      : ""
  );
  const inputRef = React.useRef<HTMLInputElement>(null);
  const batchIdRef = React.useRef(0);
  const [batch, setBatch] = React.useState<BatchItem[]>([]);
  const [batchProgress, setBatchProgress] = React.useState(0);
  const isRedact = tool === "redact";
  const hasSelection = isRedact ? Boolean(file) : batch.length > 0;

  const isEnabled = (box: Box) => box.enabled !== false;
  const activeBoxes = boxes.filter(isEnabled);
  const autoBoxes = boxes.filter(b => b.kind === "auto");
  const pageBoxes = boxes
    .map((box, index) => ({box, index}))
    .filter(item => item.box.page === page && (showDisabled || isEnabled(item.box)));
  const pageCounts = new Map<number, number>();
  for (const box of activeBoxes) pageCounts.set(box.page, (pageCounts.get(box.page) || 0) + 1);

  const tagStats = React.useMemo(() => {
    const map = new Map<string, {labelIt: string; total: number; active: number}>();
    for (const box of boxes) {
      if (box.kind !== "auto" || !box.label) continue;
      const prev = map.get(box.label) || {labelIt: box.labelIt || box.label, total: 0, active: 0};
      prev.total += 1;
      if (isEnabled(box)) prev.active += 1;
      map.set(box.label, prev);
    }
    return [...map.entries()].sort((a, b) => b[1].total - a[1].total);
  }, [boxes]);

  const fittedWidth = viewportSize.width > 0 && viewportSize.height > 0
    ? Math.max(1, Math.floor(Math.min(viewportSize.width, viewportSize.height * pageAspect))) : 0;
  const imageWidth = fitPage ? (fittedWidth ? `${fittedWidth}px` : "100%") : `${Math.round(zoom * 100)}%`;
  const zoomDisplay = fitPage ? "Pagina intera" : `${Math.round(zoom * 100)}%`;

  const prevDlRef = React.useRef<{ner?: string; ocr?: string}>({});

  const openExternalRepo = (url: string) => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (bridge?.openExternal) {
      bridge.openExternal(url);
      return;
    }
    window.open(url, "_blank", "noopener,noreferrer");
  };

  const refreshPiiStatus = React.useCallback(async () => {
    try {
      const r = await fetch("/api/pii/status");
      if (r.ok) {
        const data = (await r.json()) as PiiStatus;
        const prev = prevDlRef.current;
        if (prev.ner === "downloading" && data.downloads?.ner?.status === "completed") {
          setNotice(data.downloads.ner.message || "OK — Modello AI Rizzo PII installato e pronto all'uso.");
          setError("");
        } else if (prev.ocr === "downloading" && data.downloads?.ocr?.status === "completed") {
          setNotice(data.downloads.ocr.message || "OK — Modelli OCR locali installati e pronti all'uso.");
          setError("");
        } else if (prev.ner === "downloading" && data.downloads?.ner?.status === "error") {
          setError(data.downloads.ner.error || data.downloads.ner.message || "Download modello AI non riuscito.");
        } else if (prev.ocr === "downloading" && data.downloads?.ocr?.status === "error") {
          setError(data.downloads.ocr.error || data.downloads.ocr.message || "Download modelli OCR non riuscito.");
        }
        prevDlRef.current = {
          ner: data.downloads?.ner?.status,
          ocr: data.downloads?.ocr?.status,
        };
        setPiiStatus(data);
        return data;
      }
    } catch {
      // ignora in test offline
    }
    return null;
  }, []);

  React.useEffect(() => {
    const downloading =
      piiStatus?.downloads?.ner?.status === "downloading" ||
      piiStatus?.downloads?.ocr?.status === "downloading";
    if (!downloading) return;
    const timer = window.setInterval(() => {
      refreshPiiStatus();
    }, 700);
    return () => window.clearInterval(timer);
  }, [piiStatus, refreshPiiStatus]);

  async function runRizzoDetect() {
    if (!file || busy || detecting) return;
    setDetecting(true);
    setError("");
    setNotice("Rilevamento automatico dati sensibili (Rizzo PII) in corso…");
    try {
      const resp = await fetch("/api/pii/suggest", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ocrMode}),
      });
      const data = await resp.json().catch(() => ({error: "Rilevamento PII non riuscito"}));
      if (!resp.ok) throw new Error(data.error || "Rilevamento PII non riuscito");
      const manual = boxes.filter(b => b.kind !== "auto");
      const suggested = suggestionsToBoxes(data.suggestions || []);
      commitBoxes([...manual, ...suggested]);
      setPiiSummary(data.summary || null);
      setNotice(
        suggested.length
          ? `Rizzo PII ha suggerito ${suggested.length} oscuramenti (${data.summary?.engineLabel || "locale"}). Clicca sui tag o sull'anteprima per togliere o riattivare singoli riquadri.`
          : "Nessun dato personale rilevato automaticamente. Puoi comunque disegnare riquadri manualmente."
      );
      await refreshPiiStatus();
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDetecting(false);
    }
  }

  async function triggerModelDownload(kind: "ner" | "ocr") {
    if (!isOnline) {
      setError("Download modelli disabilitato perché non c'è connessione a internet.");
      return;
    }
    if (piiStatus?.downloads?.[kind]?.status === "downloading") return;
    try {
      const url = kind === "ner" ? "/api/pii/download-model" : "/api/pii/download-ocr";
      const resp = await fetch(url, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      const dlState = (await resp.json().catch(() => null)) as DownloadProgress | null;
      if (!resp.ok) throw new Error((dlState as any)?.error || "Impossibile avviare il download");
      prevDlRef.current = {...prevDlRef.current, [kind]: "downloading"};
      setPiiPanelOpen(true);
      setPiiStatus(prev => {
        const emptyDl: DownloadProgress = {status: "idle", phase: "idle", progress: 0, message: "", error: "", steps: []};
        const base: PiiStatus = prev || {
          regexAvailable: true,
          nerRuntimeOk: true,
          nerAvailable: false,
          nerLoaded: false,
          nerModelDir: "",
          nerModelName: "rizzo-pii-0.3B-v1.5.0",
          nerRepoUrl: "https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B",
          ocrAvailable: false,
          ocrRuntimeOk: true,
          ocrPresets: [],
          ocrModelsDir: "",
          ocrRepoUrl: "https://huggingface.co/rizzoaiacademy/rizzo-ocr",
          downloads: {ner: {...emptyDl}, ocr: {...emptyDl}},
          tags: [],
        };
        return {
          ...base,
          downloads: {
            ...base.downloads,
            [kind]: {
              ...emptyDl,
              ...(dlState || {}),
              status: dlState?.status || "downloading",
              progress: typeof dlState?.progress === "number" ? dlState.progress : 1,
            },
          },
        };
      });
      setError("");
      setNotice(
        kind === "ner"
          ? "Download modello AI Rizzo PII avviato (~1,2 GB)."
          : "Download modelli OCR locali avviato (~65 MB)."
      );
      await refreshPiiStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function triggerModelUninstall(kind: "ner" | "ocr") {
    if (uninstallingModel || piiStatus?.downloads?.[kind]?.status === "downloading") return;
    const confirmMsg = kind === "ner"
      ? "Vuoi disinstallare il modello neurale Rizzo PII (~1,2 GB) dal tuo computer? Potrai scaricarlo di nuovo in qualsiasi momento."
      : "Vuoi disinstallare i modelli OCR locali (~65 MB) dal tuo computer? Potrai scaricarli di nuovo in qualsiasi momento.";
    if (!window.confirm(confirmMsg)) return;
    setUninstallingModel(kind);
    setError("");
    try {
      const url = kind === "ner" ? "/api/pii/uninstall-model" : "/api/pii/uninstall-ocr";
      const resp = await fetch(url, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({}),
      });
      const data = await resp.json().catch(() => ({error: "Impossibile disinstallare il modello"}));
      if (!resp.ok) throw new Error(data.error || "Impossibile disinstallare il modello");
      if (data.status) {
        setPiiStatus(data.status as PiiStatus);
      } else {
        await refreshPiiStatus();
      }
      prevDlRef.current = {...prevDlRef.current, [kind]: "idle"};
      setNotice(
        data.message || (kind === "ner"
          ? "Modello AI Rizzo PII disinstallato dal computer."
          : "Modelli OCR locali disinstallati dal computer.")
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUninstallingModel(null);
    }
  }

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
      setPage(1); setBoxes([]); setPiiSummary(null); setSelectedBox(null); setUndoStack([]); setRedoStack([]);
      setReviewOpen(false); setReviewConfirmed(false); cancelDrawing(); setZoom(1);
      setFitPage(true); setExpanded(false); setEditorMode("select"); panRef.current = null;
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
        downloadFile(zip, "Assistente_PA_PDF-A-2b.zip");
      }
      const failures = batch.length - successes;
      if (failures) setError(`${failures} document${failures === 1 ? "o non è stato convertito" : "i non sono stati convertiti"}. Controlla gli errori nell'elenco e riprova. ${successes ? "I file riusciti sono stati scaricati." : ""}`);
      setNotice(successes ? `${successes} PDF/A-2b ${successes === 1 ? "creato" : "creati"} e scaricato${successes === 1 ? "" : "i"}${successes > 1 || batch.length > 1 ? " in un ZIP" : ""}. ${signed ? `Attenzione: ${signed} PDF con firma digitale, che può essere invalidata dalla conversione. ` : ""}Per verificare la conformità ISO completa usa veraPDF.` : "");
    } catch (err) {setNotice(""); setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false);}
  }

  function coordinates(event: React.PointerEvent<HTMLElement>): Point {
    const r = (layerRef.current || event.currentTarget).getBoundingClientRect();
    return {x: clamp((event.clientX - r.left) / Math.max(r.width, 1)),
      y: clamp((event.clientY - r.top) / Math.max(r.height, 1))};
  }

  function cancelDrawing() {
    dragRef.current = null;
    if (previewRef.current) previewRef.current.style.display = "none";
    if (editingElementRef.current) editingElementRef.current.style.visibility = "";
    editingElementRef.current = null;
  }

  React.useEffect(() => {
    if (!isRedact || !file) return;
    const viewport = viewportRef.current;
    if (!viewport) return;
    const measure = () => {
      const style = window.getComputedStyle(viewport);
      const horizontal = parseFloat(style.paddingLeft || "0") + parseFloat(style.paddingRight || "0");
      const vertical = parseFloat(style.paddingTop || "0") + parseFloat(style.paddingBottom || "0");
      setViewportSize({width: Math.max(0, viewport.clientWidth - horizontal),
        height: Math.max(0, viewport.clientHeight - vertical)});
    };
    measure();
    if (typeof ResizeObserver !== "undefined") {
      const observer = new ResizeObserver(measure);
      observer.observe(viewport);
      return () => observer.disconnect();
    }
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [file, isRedact, expanded]);

  React.useEffect(() => {
    if (viewportRef.current) {
      viewportRef.current.scrollTop = 0;
      viewportRef.current.scrollLeft = 0;
    }
    panRef.current = null;
  }, [page, expanded]);

  React.useEffect(() => {
    if (!expanded) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {document.body.style.overflow = previous;};
  }, [expanded]);

  function changeZoom(delta: number) {
    cancelDrawing(); panRef.current = null;
    const current = fitPage && viewportSize.width
      ? Math.min(viewportSize.width, viewportSize.height * pageAspect) / viewportSize.width
      : zoom;
    setZoom(Math.max(0.5, Math.min(3, +(current + delta).toFixed(2))));
    setFitPage(false);
  }

  function changeEditorMode(mode: EditorMode) {
    cancelDrawing(); panRef.current = null;
    setEditorMode(mode); setSelectedBox(null);
  }

  function openLargeEditor(nextPage = page) {
    cancelDrawing(); panRef.current = null; setSelectedBox(null);
    setPage(nextPage); setExpanded(true); setFitPage(true); setEditorMode("select");
  }

  function startPanning(event: React.PointerEvent<HTMLDivElement>) {
    if (editorMode !== "pan" || busy || event.button !== 0 || !viewportRef.current) return;
    event.preventDefault();
    const viewport = viewportRef.current;
    panRef.current = {x: event.clientX, y: event.clientY,
      left: viewport.scrollLeft, top: viewport.scrollTop};
  }

  function movePanning(event: React.PointerEvent<HTMLDivElement>) {
    const start = panRef.current, viewport = viewportRef.current;
    if (!start || !viewport) return;
    viewport.scrollLeft = start.left + start.x - event.clientX;
    viewport.scrollTop = start.top + start.y - event.clientY;
  }

  function stopPanning() {panRef.current = null;}

  function updatePreview(box: Box) {
    const element = previewRef.current;
    if (!element) return;
    element.style.display = "block";
    element.style.left = `${box.x0 * 100}%`;
    element.style.top = `${box.y0 * 100}%`;
    element.style.width = `${(box.x1 - box.x0) * 100}%`;
    element.style.height = `${(box.y1 - box.y0) * 100}%`;
  }

  function candidateBox(action: DrawAction, end: Point): Box {
    if (action.kind === "create") return {
      page,
      x0: Math.min(action.start.x, end.x), y0: Math.min(action.start.y, end.y),
      x1: Math.max(action.start.x, end.x), y1: Math.max(action.start.y, end.y),
      kind: "manual",
      enabled: true,
    };
    const original = action.original;
    if (action.kind === "move") {
      const width = original.x1 - original.x0, height = original.y1 - original.y0;
      const x0 = Math.max(0, Math.min(1 - width, original.x0 + end.x - action.start.x));
      const y0 = Math.max(0, Math.min(1 - height, original.y0 + end.y - action.start.y));
      return {...original, x0, x1: x0 + width, y0, y1: y0 + height};
    }
    const minSize = 0.006;
    const corner = action.corner || "se";
    return {...original,
      x0: corner.includes("w") ? Math.min(end.x, original.x1 - minSize) : original.x0,
      x1: corner.includes("e") ? Math.max(end.x, original.x0 + minSize) : original.x1,
      y0: corner.includes("n") ? Math.min(end.y, original.y1 - minSize) : original.y0,
      y1: corner.includes("s") ? Math.max(end.y, original.y0 + minSize) : original.y1};
  }

  function commitBoxes(next: Box[]) {
    setUndoStack(previous => [...previous.slice(-49), boxes]);
    setRedoStack([]); setBoxes(next); setNotice(""); setError("");
  }

  function undo() {
    if (busy || undoStack.length === 0) return;
    setRedoStack(previous => [...previous, boxes]);
    setBoxes(undoStack[undoStack.length - 1]); setUndoStack(undoStack.slice(0, -1));
    setSelectedBox(null); setReviewConfirmed(false); cancelDrawing();
  }

  function redo() {
    if (busy || redoStack.length === 0) return;
    setUndoStack(previous => [...previous, boxes]);
    setBoxes(redoStack[redoStack.length - 1]); setRedoStack(redoStack.slice(0, -1));
    setSelectedBox(null); setReviewConfirmed(false); cancelDrawing();
  }

  function removeBox(index: number) {
    if (busy) return;
    commitBoxes(boxes.filter((_, i) => i !== index));
    setSelectedBox(null); setReviewConfirmed(false);
  }

  function toggleBoxEnabled(index: number) {
    if (busy) return;
    commitBoxes(
      boxes.map((item, i) => (i === index ? {...item, enabled: !isEnabled(item)} : item))
    );
    setReviewConfirmed(false);
  }

  function toggleTagGroup(tag: string) {
    if (busy) return;
    const matching = boxes.filter(b => b.kind === "auto" && b.label === tag);
    const anyActive = matching.some(isEnabled);
    commitBoxes(
      boxes.map(b => (b.kind === "auto" && b.label === tag ? {...b, enabled: !anyActive} : b))
    );
    setReviewConfirmed(false);
  }

  function applyTagPreset(preset: "all" | "pa" | "none") {
    if (busy) return;
    commitBoxes(
      boxes.map(b => {
        if (b.kind !== "auto") return b;
        if (preset === "all") return {...b, enabled: true};
        if (preset === "none") return {...b, enabled: false};
        return {...b, enabled: !PA_ADMIN_TAGS.has(b.label || "")};
      })
    );
    setReviewConfirmed(false);
  }

  React.useEffect(() => {
    if (!isRedact || !file) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape" && expanded && !reviewOpen) {
        event.preventDefault(); cancelDrawing(); stopPanning(); setExpanded(false); return;
      }
      if (event.target instanceof HTMLElement && event.target.closest("input,textarea,[contenteditable='true']")) return;
      if (reviewOpen) {
        if (event.key === "Escape") setReviewOpen(false);
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
        event.preventDefault(); if (event.shiftKey) redo(); else undo();
      } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "y") {
        event.preventDefault(); redo();
      } else if (event.key === "Escape") {
        cancelDrawing(); setSelectedBox(null);
      } else if ((event.key === "Delete" || event.key === "Backspace") && selectedBox !== null) {
        event.preventDefault(); removeBox(selectedBox);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isRedact, file, boxes, undoStack, redoStack, selectedBox, busy, reviewOpen, expanded]);

  function startDrawing(event: React.PointerEvent<HTMLDivElement>) {
    if (editorMode !== "select" || busy || boxes.length >= 500 || event.button !== 0) return;
    event.preventDefault();
    const point = coordinates(event);
    dragRef.current = {kind: "create", start: point, end: point};
    setSelectedBox(null);
    updatePreview({page, x0: point.x, y0: point.y, x1: point.x, y1: point.y});
  }

  function startEditing(event: React.PointerEvent<HTMLElement>, index: number, kind: "move" | "resize", corner?: Corner) {
    if (busy || event.button !== 0) return;
    const original = boxes[index];
    if (!original) return;
    if (editorMode === "toggle" || !isEnabled(original)) {
      event.preventDefault();
      event.stopPropagation();
      toggleBoxEnabled(index);
      return;
    }
    if (editorMode !== "select") return;
    event.preventDefault(); event.stopPropagation();
    const start = coordinates(event);
    dragRef.current = {kind, start, end: start, original, index, corner};
    setSelectedBox(index);
    editingElementRef.current = kind === "resize"
      ? (event.currentTarget.parentElement as HTMLElement) : event.currentTarget;
    editingElementRef.current.style.visibility = "hidden";
    updatePreview(original);
  }

  function moveDrawing(event: React.PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return;
    const end = coordinates(event);
    dragRef.current = {...dragRef.current, end};
    updatePreview(candidateBox(dragRef.current, end));
  }

  function stopDrawing(event: React.PointerEvent<HTMLDivElement>) {
    const current = dragRef.current;
    if (!current) return;
    const box = candidateBox(current, coordinates(event));
    cancelDrawing();
    if (box.x1 - box.x0 > 0.002 && box.y1 - box.y0 > 0.002) {
      if (current.kind === "create") {
        commitBoxes([...boxes, box]); setSelectedBox(boxes.length);
      } else if (JSON.stringify(box) !== JSON.stringify(current.original)) {
        commitBoxes(boxes.map((existing, i) => i === current.index ? box : existing));
        setSelectedBox(current.index);
      }
      setReviewConfirmed(false);
    }
  }

  async function exportFile() {
    if (!file || busy || (isRedact && activeBoxes.length === 0)) return;
    if (isRedact && !reviewConfirmed) return;
    setReviewOpen(false);
    setBusy(true); setError(""); setNotice(isRedact ? "Applicazione degli oscuramenti in corso…" : "Conversione PDF/A-2b in corso…");
    try {
      const payloadBoxes = activeBoxes.map(({page: p, x0, y0, x1, y1}) => ({page: p, x0, y0, x1, y1}));
      const blob = await downloadResult(isRedact ? "/api/redact" : "/api/pdfa",
        isRedact ? {boxes: payloadBoxes, pdfa: asPdfa} : {});
      const suffix = isRedact ? (asPdfa ? "_OSCURATO_PDF-A-2b" : "_OSCURATO") : "_PDF-A-2b";
      downloadFile(blob, basename(file.filename) + suffix + ".pdf");
      setNotice(isRedact
        ? `Esportazione completata: ${activeBoxes.length} aree oscurate${asPdfa ? " e conversione PDF/A-2b" : ""}. Controlla il risultato prima di distribuirlo.`
        : "PDF/A-2b creato. Verificati metadati dichiarati e profilo colore; per la conformità ISO completa è necessaria una verifica indipendente con veraPDF.");
    } catch (err) {setNotice(""); setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false);}
  }

  return <div className="tool-page">
    <div className="tool-heading">
      <div>
        <div className="eyebrow">STRUMENTI PDF / {isRedact ? "PRIVACY · RIZZO PII" : "ARCHIVIAZIONE"}</div>
        <h1>{isRedact ? "Oscura dati sensibili" : "Converti in PDF/A"}</h1>
        <p>{isRedact ? "Carica un PDF, usa i suggerimenti automatici Rizzo PII (anche su scansioni OCR) oppure disegna/modifica manualmente i riquadri sull'anteprima." : "Scegli uno o più PDF, converti e scarica il risultato in pochi passaggi."}</p>
      </div>
      <button type="button" className="btn light" onClick={onBack}>{backLabel}</button>
    </div>

    <div className="tool-steps">
      <span className={hasSelection ? "completed" : "current"}><b>{hasSelection ? "✓" : "1"}</b> Scegli {isRedact ? "il PDF" : "i PDF"}</span><i/>
      <span className={hasSelection ? "current" : ""}><b>2</b> {isRedact ? "Oscura le aree" : "Converti"}</span><i/>
      <span className={reviewOpen ? "current" : ""}><b>3</b> Verifica e scarica</span>
    </div>

    <input ref={inputRef} type="file" accept=".pdf,application/pdf" multiple={!isRedact} className="tool-hidden"
      aria-label={isRedact ? "Carica un PDF" : "Carica uno o più PDF"}
      onChange={event => isRedact ? upload(event.target.files?.[0]) : addBatchFiles(Array.from(event.target.files || []))}/>

    {!hasSelection ? <div className="tool-upload" onDragOver={event => event.preventDefault()} onDrop={event => {event.preventDefault(); if (isRedact) upload(event.dataTransfer.files?.[0]); else addBatchFiles(Array.from(event.dataTransfer.files || []));}}>
      <div className="tool-upload-icon">{isRedact ? "▣" : "PDF/A"}</div>
      <h2>{isRedact ? "Trascina qui il tuo PDF" : "Trascina qui i tuoi PDF"}</h2>
      <p>{isRedact ? "Oppure scegli un documento dal computer, anche scansionato." : "Puoi selezionare più documenti insieme o aggiungerli in seguito."}</p>
      <button className="btn primary" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>{busy ? "Caricamento…" : isRedact ? "Seleziona PDF" : "Seleziona uno o più PDF"}</button>
      <small>{isRedact ? "Massimo 80 MB · Suggerimenti Rizzo PII in locale + modifica visiva manuale" : "Fino a 30 PDF · 80 MB ciascuno · 500 MB complessivi"} · Solo elaborazione locale · Nessun cloud</small>
    </div> : isRedact && file ? <>
      <div className="tool-filebar">
        <div className="tool-filemark">PDF</div>
        <div className="tool-filename"><strong title={file.filename}>{file.filename}</strong><span>{file.pages} {file.pages === 1 ? "pagina" : "pagine"} · Documento originale conservato</span></div>
        <button className="btn small light" type="button" disabled={busy || detecting} onClick={() => inputRef.current?.click()}>Cambia PDF</button>
      </div>

      <section className="piiBar" aria-label="Suggerimento automatico Rizzo PII">
        <div className="piiBarTop">
          <div className="piiBarTitle">
            <strong>✨ Suggerimenti automatici Rizzo PII</strong>
            <span className="piiStatusPill">
              {piiSummary ? piiSummary.engineLabel : "Rete Regex/Checksum + Modello AI / OCR locali"}
            </span>
            {autoBoxes.length > 0 && (
              <span className="piiStatusPill muted">
                {autoBoxes.filter(isEnabled).length} / {autoBoxes.length} suggerimenti attivi
              </span>
            )}
          </div>
          <div className="piiBarActions">
            <select
              className="piiOcrSelect"
              aria-label="Modalità OCR scansioni"
              value={ocrMode}
              onChange={e => setOcrMode(e.target.value as "auto" | "force" | "off")}
              disabled={detecting || busy}
            >
              <option value="auto">OCR: Auto (scansioni)</option>
              <option value="force">OCR: Tutte le pagine</option>
              <option value="off">OCR: Disattivo</option>
            </select>
            <button
              type="button"
              className="btn primary small"
              disabled={detecting || busy}
              onClick={runRizzoDetect}
            >
              {detecting ? "Analisi Rizzo PII…" : autoBoxes.length ? "↻ Riesegui Rizzo PII" : "✨ Suggerisci oscuramenti"}
            </button>
            <button
              type="button"
              className="btn small light"
              onClick={() => {
                const next = !piiPanelOpen;
                setPiiPanelOpen(next);
                if (next && !piiStatus) refreshPiiStatus();
              }}
            >
              ⚙ Modelli AI / OCR
            </button>
          </div>
        </div>

        {piiSummary?.ocrMissingForScanned && !piiStatus?.ocrAvailable && (
          <div className="piiDlNote">
            <span>
              Rilevate {piiSummary.scannedPages.length} pagine scansionate senza testo selezionabile.
              {isOnline
                ? " Scarica i modelli OCR locali (~65 MB) per rilevare dati anche sulle scansioni."
                : " Download OCR disabilitato perché non c'è connessione a internet."}
            </span>
            {piiStatus?.downloads?.ocr?.status === "downloading" ? (
              <button type="button" className="btn small modelDlBtn downloading" disabled aria-busy="true">
                Downloading {Math.round(piiStatus.downloads.ocr.progress || 0)}%
              </button>
            ) : (
              <button type="button" className="btn small primary" disabled={!isOnline} onClick={() => triggerModelDownload("ocr")}>
                Scarica OCR locale
              </button>
            )}
          </div>
        )}

        {piiPanelOpen && (
          <div className="piiDlPanel">
            {!isOnline && (
              <div className="offlineAlert" role="alert">
                <span>
                  <strong>Download modelli disabilitato:</strong> non c'è connessione a internet. I modelli già installati restano utilizzabili offline.
                </span>
              </div>
            )}
            {(["ner", "ocr"] as const).map(kind => {
              const isNer = kind === "ner";
              const title = isNer
                ? "Modello AI Rizzo PII (nomi, indirizzi, società)"
                : "OCR scansioni (PaddleOCR ONNX)";
              const installed = Boolean(isNer ? piiStatus?.nerAvailable : piiStatus?.ocrAvailable);
              const dl = piiStatus?.downloads?.[kind];
              const isDownloading = dl?.status === "downloading";
              const isCompleted = dl?.status === "completed";
              const isError = dl?.status === "error";
              const pct = Math.max(0, Math.min(100, Math.round(dl?.progress || 0)));
              const repoUrl = isNer
                ? (piiStatus?.nerRepoUrl || "https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B")
                : (piiStatus?.ocrRepoUrl || "https://huggingface.co/rizzoaiacademy/rizzo-ocr");
              return (
                <div key={kind} className={`piiDlRow ${isDownloading ? "downloading" : installed ? "installed" : isError ? "error" : ""}`}>
                  <div className="piiDlRowHead">
                    <div>
                      <strong>{title}</strong>{" "}
                      <span>
                        {isDownloading
                          ? (dl?.message || `Download in corso (${pct}%)…`)
                          : installed
                            ? "✓ Installato in locale"
                            : isError
                              ? (dl?.error || dl?.message || "Download non riuscito")
                              : (isNer ? "Non installato (attiva solo rete regex/checksum)" : "Non installato")}
                      </span>
                    </div>
                    <div className="piiDlRowActions">
                      {isDownloading ? (
                        <button type="button" className="btn small modelDlBtn downloading" disabled aria-busy="true">
                          Downloading {pct}%
                        </button>
                      ) : installed ? (
                        <>
                          <span className="modelInstalledTag">✓ {isCompleted ? "OK · Installato" : "Installato"}</span>
                          <button
                            type="button"
                            className="btn small danger"
                            disabled={(isNer ? piiStatus?.nerCanUninstall === false : piiStatus?.ocrCanUninstall === false) || uninstallingModel === kind}
                            onClick={() => triggerModelUninstall(kind)}
                          >
                            {uninstallingModel === kind ? "Disinstallazione…" : "Disinstalla"}
                          </button>
                        </>
                      ) : (
                        <button type="button" className="btn small light" disabled={!isOnline} onClick={() => triggerModelDownload(kind)}>
                          {isError ? "Riprova download" : isNer ? "Scarica modello AI (~1,2 GB)" : "Scarica OCR (~65 MB)"}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn small plain modelRepoBtn"
                        onClick={() => openExternalRepo(repoUrl)}
                        title={`Apri repository: ${repoUrl}`}
                      >
                        Vedi repo ↗
                      </button>
                    </div>
                  </div>
                  {isDownloading && (
                    <div className="modelProgressBarRow">
                      <progress className="modelProgressBar" max={100} value={pct}/>
                      <span className="modelProgressPct">{pct}%</span>
                    </div>
                  )}
                  {(isDownloading || isCompleted || isError) && dl?.steps && dl.steps.length > 0 && (
                    <ul className="modelStepList compact">
                      {dl.steps.map(step => (
                        <li key={step.id} className={`modelStep ${step.status}`}>
                          <span className="modelStepIcon" aria-hidden="true">
                            {step.status === "done" ? "✓" : step.status === "active" ? "↻" : step.status === "error" ? "!" : "○"}
                          </span>
                          <span className="modelStepLabel">{step.label}</span>
                          {step.detail && <span className="modelStepDetail">{step.detail}</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                  {isCompleted && (
                    <div className="modelOkBanner" role="status">
                      <span><strong>OK</strong> — {dl?.message || "Modello installato e pronto all'uso."}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {tagStats.length > 0 && (
          <div className="piiTagStrip" role="group" aria-label="Filtri per categoria di tag rilevati">
            <button type="button" className="piiPresetBtn" onClick={() => applyTagPreset("pa")}>
              Solo privacy PA
            </button>
            <button type="button" className="piiPresetBtn" onClick={() => applyTagPreset("all")}>
              Tutti
            </button>
            <button type="button" className="piiPresetBtn" onClick={() => applyTagPreset("none")}>
              Escludi tutti
            </button>
            {tagStats.map(([tag, info]) => (
              <button
                key={tag}
                type="button"
                className={`piiTagBtn ${info.active === 0 ? "off" : ""}`}
                title={`${info.labelIt}: clicca per attivare o disattivare tutti i tag ${tag}`}
                onClick={() => toggleTagGroup(tag)}
              >
                {tag} <b>{info.active}/{info.total}</b>
              </button>
            ))}
            <label className="piiPresetBtn" style={{cursor: "pointer"}}>
              <input
                type="checkbox"
                checked={showDisabled}
                onChange={e => setShowDisabled(e.target.checked)}
                style={{marginRight: 5}}
              />
              Mostra esclusi
            </label>
          </div>
        )}
      </section>

      {file.signatureFlag > 0 && <div className="tool-warning" role="alert">Questo PDF contiene campi firma: conversione e oscuramento possono invalidare le firme digitali. Conserva l'originale e verifica il risultato.</div>}

      <div className="tool-redaction-workspace">
        {expanded && <div className="tool-editor-backdrop" onClick={() => {cancelDrawing(); stopPanning(); setExpanded(false);}} aria-hidden="true"/>}
        <section className={`tool-preview ${expanded ? "expanded" : ""}`} role={expanded ? "dialog" : undefined} aria-modal={expanded ? true : undefined} aria-label={expanded ? "Editor PDF ingrandito" : undefined}>
          <div className="tool-panel-head"><div><h2>Seleziona cosa oscurare</h2><p>{expanded ? "Editor ingrandito: usa il mouse per selezionare, clicca sui badge dei tag per toglierli/riattivarli o usa la mano per spostare." : "Disegna un riquadro manuale oppure clicca sui tag suggeriti per attivarli/escluderli, spostarli o ridimensionarli."}</p></div>
            <button type="button" className="btn small light tool-expand-button" onClick={() => expanded ? (cancelDrawing(), stopPanning(), setExpanded(false)) : openLargeEditor()}>{expanded ? "✕ Chiudi vista grande" : "⛶ Apri editor grande"}</button></div>
          <div className="tool-editor-toolbar">
            <div className="tool-editor-actions">
              <button type="button" className={editorMode === "select" ? "tool-mode-active" : "tool-mode-button"} aria-pressed={editorMode === "select"} onClick={() => changeEditorMode("select")}>▣ Seleziona area</button>
              {autoBoxes.length > 0 && (
                <button type="button" className={editorMode === "toggle" ? "tool-mode-active" : "tool-mode-button"} aria-pressed={editorMode === "toggle"} onClick={() => changeEditorMode("toggle")}>🏷 Clicca tag on/off</button>
              )}
              <button type="button" className={editorMode === "pan" ? "tool-mode-active" : "tool-mode-button"} aria-pressed={editorMode === "pan"} onClick={() => changeEditorMode("pan")}>✋ Sposta pagina</button>
              <button type="button" className="btn small light" onClick={undo} disabled={busy || undoStack.length === 0} title="Annulla (Ctrl+Z)">↶ Annulla</button>
              <button type="button" className="btn small light" onClick={redo} disabled={busy || redoStack.length === 0} title="Ripristina (Ctrl+Y)">↷ Ripristina</button>
            </div>
            <div className="tool-zoom"><button type="button" aria-label="Riduci zoom" onClick={() => changeZoom(-0.2)} disabled={!fitPage && zoom <= 0.5}>−</button><span className="tool-zoom-value">{zoomDisplay}</span><button type="button" aria-label="Aumenta zoom" onClick={() => changeZoom(0.2)} disabled={!fitPage && zoom >= 3}>+</button><button type="button" className="tool-zoom-fit" onClick={() => {cancelDrawing();setFitPage(true);}} title="Mostra l'intera pagina">Adatta pagina</button><button type="button" className="tool-zoom-fit" onClick={() => {cancelDrawing();setZoom(1);setFitPage(false);}} title="Adatta alla larghezza">Larghezza</button></div>
          </div>
          <div className="tool-pagenav"><button className="btn small light" disabled={page <= 1} onClick={() => {setPage(p => p - 1);setSelectedBox(null);cancelDrawing();}}>← Precedente</button><strong>Pagina {page} di {file.pages}</strong><button className="btn small light" disabled={page >= file.pages} onClick={() => {setPage(p => p + 1);setSelectedBox(null);cancelDrawing();}}>Successiva →</button></div>
          <div className="tool-preview-body">
            <nav className="tool-thumbnails" aria-label="Miniature delle pagine">
              <span className="tool-thumbnails-label">PAGINE <small>Clicca per cambiare</small></span>
              {Array.from({length: file.pages}, (_, index) => index + 1).map(number => <button type="button" key={number} className={`tool-thumbnail ${page === number ? "active" : ""}`} aria-current={page === number ? "page" : undefined}
                title={`Vai alla pagina ${number}`} onClick={() => {cancelDrawing(); stopPanning(); setPage(number); setSelectedBox(null);}}>
                <img loading="lazy" src={`/api/page/${number}?thumb=1&rev=${revision}`} alt={`Miniatura pagina ${number}`}/>
                <span>Pagina {number}</span>{pageCounts.has(number) && <b title={`${pageCounts.get(number)} aree oscurate`}>{pageCounts.get(number)}</b>}
              </button>)}
            </nav>
          <div ref={viewportRef} className={`tool-canvas-scroll ${editorMode === "pan" ? "pan-mode" : ""}`} onPointerDown={startPanning} onPointerMove={movePanning} onPointerUp={stopPanning} onPointerCancel={stopPanning} onPointerLeave={stopPanning}><div className="tool-image-wrap" style={{width: imageWidth}}>
            <img draggable={false} src={`/api/page/${page}?${expanded ? "hd=1&" : ""}rev=${revision}`} alt={`Pagina ${page} da oscurare`} onLoad={event => {const img = event.currentTarget; if (img.naturalWidth && img.naturalHeight) setPageAspect(img.naturalWidth / img.naturalHeight);}}/>
            <div ref={layerRef} className={`tool-draw-layer ${editorMode === "pan" ? "pan-mode" : ""}`} onPointerDown={startDrawing} onPointerMove={moveDrawing}
              onPointerUp={stopDrawing} onPointerLeave={stopDrawing}
              onPointerCancel={cancelDrawing}
              onDoubleClick={() => {if (!expanded) openLargeEditor();}}
              aria-label="Disegna le aree da oscurare">
              {pageBoxes.map(({box, index}) => {
                const active = isEnabled(box);
                const isAuto = box.kind === "auto";
                return <div
                  className={`tool-redact-area editable ${isAuto ? "suggested" : ""} ${!active ? "disabled" : ""} ${selectedBox === index ? "selected" : ""}`}
                  key={box.id || index}
                  onPointerDown={event => startEditing(event, index, "move")}
                  title={isAuto
                    ? `${box.label || "PII"} (${box.text || ""}): ${active ? "attivo — clicca × sul tag per escluderlo, trascina per spostarlo" : "escluso — clicca per riattivarlo"}`
                    : `Oscuramento ${index + 1}: trascina per spostare, usa gli angoli per ridimensionare`}
                  style={{left: `${box.x0 * 100}%`, top: `${box.y0 * 100}%`,
                    width: `${(box.x1 - box.x0) * 100}%`, height: `${(box.y1 - box.y0) * 100}%`}}>
                  {isAuto && (
                    <span
                      className="tool-redact-badge"
                      onPointerDown={event => event.stopPropagation()}
                    >
                      <span>{box.label}</span>
                      <button
                        type="button"
                        className="tool-redact-toggle"
                        aria-label={active ? `Escludi suggerimento ${box.label}` : `Riattiva suggerimento ${box.label}`}
                        title={active ? "Togli oscuramento" : "Riattiva oscuramento"}
                        onClick={event => {
                          event.stopPropagation();
                          toggleBoxEnabled(index);
                        }}
                      >
                        {active ? "×" : "+"}
                      </button>
                    </span>
                  )}
                  {active && (["nw", "ne", "sw", "se"] as Corner[]).map(corner => <span key={corner} className={`tool-resize-handle ${corner}`} title={`Ridimensiona ${corner}`}
                    onPointerDown={event => startEditing(event, index, "resize", corner)}/>)}
                </div>;
              })}
              <div ref={previewRef} className="tool-redact-area drawing" style={{display:"none"}}/>
            </div>
          </div></div>
          </div>
          <div className="tool-preview-caption">Clicca «×» / «+» sui tag suggeriti (o usa «Clicca tag on/off») per escludere o riattivare singoli dati · Trascina su un'area libera per aggiungere oscuramenti manuali · Doppio clic: editor grande · Ctrl+Z: annulla.</div>
        </section>

        <aside className="tool-options">
          <div className="tool-panel-head"><div><h2>Aree selezionate</h2><p>{activeBoxes.length} {activeBoxes.length === 1 ? "oscuramento attivo" : "oscuramenti attivi"}{boxes.length > activeBoxes.length ? ` (${boxes.length - activeBoxes.length} esclusi)` : ""}</p></div></div>
          <div className="tool-mark-list">{boxes.length === 0 ? <div className="tool-empty-mark"><strong>Come iniziare</strong><p>1. Premi «✨ Suggerisci oscuramenti» per il rilevamento automatico Rizzo PII.</p><p>2. Oppure trascina il mouse sull'anteprima per oscurare manualmente.</p><p>3. Premi «Verifica e scarica».</p></div>
            : boxes.map((box, index) => {
              const active = isEnabled(box);
              const isAuto = box.kind === "auto";
              return <div className={`tool-mark ${isAuto ? "suggested" : ""} ${!active ? "disabled" : ""} ${selectedBox === index ? "selected" : ""}`} key={box.id || index}>
                <button className="tool-mark-goto" type="button" onClick={() => {setPage(box.page);setSelectedBox(index);cancelDrawing();}}>
                  <strong>
                    {isAuto && box.label && <span className="tool-mark-tag">{box.label}</span>}
                    {isAuto ? (box.labelIt || box.label) : `Oscuramento ${index + 1}`}
                  </strong>
                  <span>Pagina {box.page}{box.validated ? " · ✓ verificato" : ""}</span>
                  {box.text && <span className="tool-mark-snippet" title={box.text}>{box.text}</span>}
                </button>
                <div className="tool-mark-btns">
                  {isAuto && (
                    <button
                      type="button"
                      className="tool-mark-toggle"
                      title={active ? "Escludi questo suggerimento" : "Riattiva questo suggerimento"}
                      onClick={() => toggleBoxEnabled(index)}
                    >
                      {active ? "Escludi" : "Attiva"}
                    </button>
                  )}
                  <button type="button" title={`Rimuovi oscuramento ${index + 1}`} onClick={() => removeBox(index)}>Rimuovi</button>
                </div>
              </div>;
            })}
          </div>
          <div className="tool-selection-summary">{pageCounts.size} {pageCounts.size === 1 ? "pagina con oscuramenti" : "pagine con oscuramenti"} su {file.pages}</div>
          <details className="tool-more"><summary>Prima di scaricare: cosa verificare</summary><p>Controlla tutte le pagine, comprese data e luogo di nascita, codice fiscale, IBAN e firme. Puoi combinare i suggerimenti automatici Rizzo PII con riquadri disegnati manualmente.</p></details>
          <label className="tool-check"><input type="checkbox" checked={asPdfa} onChange={event => setAsPdfa(event.target.checked)}/> <span>Converti anche in PDF/A-2b</span></label>
          <button className="btn primary tool-export" disabled={busy || activeBoxes.length === 0} type="button" onClick={() => {setReviewConfirmed(false);setReviewOpen(true);}}>{busy ? "Elaborazione…" : "Verifica e scarica PDF"}</button>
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
    {isRedact && file && reviewOpen && <div className="tool-review-overlay" onMouseDown={event => {if (event.target === event.currentTarget && !busy) setReviewOpen(false);}}>
      <section className="tool-review-dialog" role="dialog" aria-modal="true" aria-labelledby="tool-review-title">
        <div className="tool-review-head"><div><div className="eyebrow">ULTIMO CONTROLLO</div><h2 id="tool-review-title">Verifica gli oscuramenti</h2></div><button className="tool-review-close" type="button" disabled={busy} onClick={() => setReviewOpen(false)} aria-label="Chiudi verifica">×</button></div>
        <p>Stai per creare un nuovo PDF con i dati selezionati eliminati definitivamente. Il documento originale non verrà modificato.</p>
        <div className="tool-review-stats"><div><strong>{activeBoxes.length}</strong><span>aree da eliminare</span></div><div><strong>{pageCounts.size} / {file.pages}</strong><span>pagine con oscuramenti</span></div></div>
        <div className="tool-review-pages" aria-label="Pagine con aree da oscurare">
          {[...pageCounts.entries()].sort((a,b) => a[0] - b[0]).map(([number,count]) => <button type="button" key={number} onClick={() => {setPage(number);setSelectedBox(null);setReviewOpen(false);}}>
            <span>Pagina {number}</span><strong>{count} {count === 1 ? "area" : "aree"}</strong><span>Controlla →</span>
          </button>)}
        </div>
        {file.signatureFlag > 0 && <div className="tool-warning">Il documento contiene firme digitali: la modifica potrebbe invalidarle. Conserva l'originale.</div>}
        <label className="tool-review-confirm"><input type="checkbox" checked={reviewConfirmed} onChange={event => setReviewConfirmed(event.target.checked)}/><span>Ho controllato tutte le pagine e confermo che le aree selezionate devono essere eliminate definitivamente.</span></label>
        <div className="tool-review-actions"><button className="btn light" type="button" disabled={busy} onClick={() => setReviewOpen(false)}>Torna a modificare</button><button className="btn primary" type="button" disabled={busy || !reviewConfirmed} onClick={exportFile}>{busy ? "Elaborazione…" : asPdfa ? "Conferma e scarica PDF/A" : "Conferma e scarica PDF"}</button></div>
      </section>
    </div>}
  </div>;
}
