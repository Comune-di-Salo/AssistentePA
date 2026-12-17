import * as React from "react";
import JSZip from "jszip";
import "./tools.css";
import {SavedPathBanner, saveBlobWithFeedback} from "./fileSave";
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
type PdfaItemResult = {
  sourceName: string;
  outputName: string;
  status: "completed" | "failed";
  error?: string;
  pages?: number;
  extractedFromP7m?: boolean;
  convertedFromDocx?: boolean;
  docxEngine?: string;
  hasSignatures?: boolean;
  validated?: boolean;
  validator?: string;
  blob?: Blob | null;
  savedPath?: string;
  downloaded?: boolean;
};
type PdfaRunState = {
  phase: "idle" | "converting" | "done";
  total: number;
  current: number;
  currentName: string;
  results: PdfaItemResult[];
  downloadBlob: Blob | null;
  downloadName: string;
  previewFile: Upload | null;
  previewPage: number;
  previewRev: number;
};
const INITIAL_PDFA_RUN: PdfaRunState = {
  phase: "idle",
  total: 0,
  current: 0,
  currentName: "",
  results: [],
  downloadBlob: null,
  downloadName: "",
  previewFile: null,
  previewPage: 1,
  previewRev: 0,
};
const MAX_PDF_SIZE = 80 * 1024 * 1024;
const MAX_BATCH_FILES = 30;
const MAX_BATCH_SIZE = 500 * 1024 * 1024;
const PA_ADMIN_TAGS = new Set(["AMOUNT", "DATE", "TIME", "DOCID", "ORG"]);

function basename(name: string) {
  return name.replace(/(\.p7m)+$/i, "").replace(/\.(pdf|docx)$/i, "").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").slice(0, 90) || "Documento";
}

function uploadContentType(name: string): string {
  if (/\.docx$/i.test(name)) return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  if (/\.p7m$/i.test(name)) return "application/pkcs7-mime";
  return "application/pdf";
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

async function downloadPdfaResult(url: string, input: object) {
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
  const validated = response.headers.get("X-Pdfa-Validated") === "true";
  const validator = response.headers.get("X-Pdfa-Validator") || (validated ? "verapdf" : "preflight");
  return {blob: await response.blob(), validated, validator};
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
  onTerminateSession,
  initialFile = null,
  initialPii = null,
  isOnline = true,
  isActive = true,
  docSlot = "",
  onBusyChange,
}: {
  tool: PDFTool;
  onBack: () => void;
  backLabel?: string;
  onTerminateSession?: () => void;
  initialFile?: Upload | null;
  initialPii?: PiiSuggestResponse | null;
  isOnline?: boolean;
  isActive?: boolean;
  docSlot?: string;
  onBusyChange?: (busy: boolean, label: string) => void;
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
  const [savingFile, setSavingFile] = React.useState(false);
  const [savedPath, setSavedPath] = React.useState("");
  const [error, setError] = React.useState("");
  const [notice, setNotice] = React.useState(() =>
    initialFile && initialPii?.suggestions?.length
      ? `Caricato da Trasparenza con ${initialPii.suggestions.length} suggerimenti Rizzo PII: clicca sui tag o sull'anteprima per attivare, disattivare o aggiungere oscuramenti.`
      : ""
  );
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [pdfaRun, setPdfaRun] = React.useState<PdfaRunState>(INITIAL_PDFA_RUN);
  const [pdfaDragOver, setPdfaDragOver] = React.useState(false);
  const isRedact = tool === "redact";
  const hasSelection = isRedact ? Boolean(file) : pdfaRun.phase !== "idle";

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
    if (!downloading || !isActive) return;
    const timer = window.setInterval(() => {
      refreshPiiStatus();
    }, 700);
    return () => window.clearInterval(timer);
  }, [piiStatus, refreshPiiStatus, isActive]);

  React.useEffect(() => {
    const working = busy || detecting || savingFile;
    let label = "";
    if (detecting) label = "Rilevamento Rizzo PII in corso…";
    else if (savingFile) label = "Salvataggio documento…";
    else if (busy) label = isRedact ? "Elaborazione oscuramento PDF…" : "Conversione PDF/A-2b in corso…";
    onBusyChange?.(working, label);
  }, [busy, detecting, savingFile, isRedact, onBusyChange]);

  React.useEffect(() => {
    return () => {
      onBusyChange?.(false, "");
    };
  }, [onBusyChange]);

  async function runRizzoDetect() {
    if (!file || busy || detecting) return;
    setDetecting(true);
    setError("");
    setNotice("Rilevamento automatico dati sensibili (Rizzo PII) in corso…");
    try {
      const resp = await fetch("/api/pii/suggest", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(docSlot ? {ocrMode, slot: docSlot} : {ocrMode}),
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
    if (!/\.(pdf|p7m)$/i.test(candidate.name)) {setError("Seleziona un documento PDF o .p7m."); return;}
    if (candidate.size > MAX_PDF_SIZE) {setError("Il limite per documento è 80 MB."); return;}
    setBusy(true); setError(""); setNotice(""); setSavedPath("");
    try {
      const uploadHeaders: Record<string, string> = {
        "Content-Type": "application/pdf",
        "X-Pdf-Name": encodeURIComponent(candidate.name),
      };
      if (docSlot) uploadHeaders["X-Doc-Slot"] = docSlot;
      const response = await fetch("/api/upload", {
        method: "POST",
        headers: uploadHeaders,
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

  async function convertDirectFiles(candidates: File[]) {
    if (isRedact || busy || candidates.length === 0) return;
    if (inputRef.current) inputRef.current.value = "";
    setError(""); setNotice(""); setSavedPath("");
    const rejected: string[] = [];
    const accepted: File[] = [];
    const known = new Set<string>();
    let totalSize = 0;
    for (const source of candidates) {
      const identity = `${source.name}\u0000${source.size}\u0000${source.lastModified}`;
      if (!/\.(pdf|p7m|docx)$/i.test(source.name)) {
        rejected.push(`${source.name}: formato non supportato (usa PDF, .p7m o DOCX)`);
        continue;
      }
      if (source.size > MAX_PDF_SIZE) {
        rejected.push(`${source.name}: supera 80 MB`);
        continue;
      }
      if (known.has(identity)) continue;
      if (accepted.length >= MAX_BATCH_FILES || totalSize + source.size > MAX_BATCH_SIZE) {
        rejected.push(`${source.name}: raggiunto il limite di 30 file o 500 MB complessivi`);
        continue;
      }
      known.add(identity);
      totalSize += source.size;
      accepted.push(source);
    }

    if (accepted.length === 0) {
      if (rejected.length) {
        setError(rejected.slice(0, 4).join(" · ") + (rejected.length > 4 ? ` · e altri ${rejected.length - 4} file esclusi` : ""));
      }
      return;
    }

    setBusy(true);
    setPdfaRun({
      phase: "converting",
      total: accepted.length,
      current: 0,
      currentName: accepted[0].name,
      results: [],
      downloadBlob: null,
      downloadName: "",
      previewFile: null,
      previewPage: 1,
      previewRev: 0,
    });

    const archive = new JSZip();
    const usedNames = new Set<string>();
    const results: PdfaItemResult[] = [];
    let successes = 0;
    let signed = 0;
    let verapdfCount = 0;
    let lastUploaded: Upload | null = null;

    try {
      for (const [index, source] of accepted.entries()) {
        setPdfaRun(prev => ({...prev, current: index + 1, currentName: source.name}));
        setNotice(`Conversione ${index + 1} di ${accepted.length}: ${source.name}`);
        const stem = basename(source.name);
        let outName = `${stem}_PDF-A-2b.pdf`;
        let counter = 2;
        while (usedNames.has(outName.toLowerCase())) outName = `${stem}_${counter++}_PDF-A-2b.pdf`;
        usedNames.add(outName.toLowerCase());

        try {
          const uploadHeaders: Record<string, string> = {
            "Content-Type": uploadContentType(source.name),
            "X-Pdf-Name": encodeURIComponent(source.name),
          };
          if (docSlot) uploadHeaders["X-Doc-Slot"] = docSlot;
          const response = await fetch("/api/upload", {
            method: "POST",
            headers: uploadHeaders,
            body: await source.arrayBuffer(),
          });
          const meta = await response.json();
          if (!response.ok) throw new Error(meta.error || "Caricamento non riuscito");
          lastUploaded = meta as Upload;
          if (meta.signatureFlag > 0 || meta.hasSignatures) signed += 1;

          const {blob, validated, validator} = await downloadPdfaResult("/api/pdfa", docSlot ? {slot: docSlot} : {});
          if (validated) verapdfCount += 1;
          archive.file(outName, blob);
          successes += 1;
          results.push({
            sourceName: source.name,
            outputName: outName,
            status: "completed",
            pages: meta.pages,
            extractedFromP7m: Boolean(meta.extractedFromP7m),
            convertedFromDocx: Boolean(meta.convertedFromDocx),
            docxEngine: meta.docxEngine || "",
            hasSignatures: Boolean(meta.signatureFlag > 0 || meta.hasSignatures),
            validated,
            validator,
            blob,
            downloaded: false,
            savedPath: "",
          });
        } catch (err) {
          results.push({
            sourceName: source.name,
            outputName: outName,
            status: "failed",
            error: err instanceof Error ? err.message : String(err),
          });
        }
      }

      let downloadBlob: Blob | null = null;
      let downloadName = "";
      if (successes > 1) {
        setNotice(`Preparazione archivio: ${successes} PDF/A-2b convertiti…`);
        downloadBlob = await archive.generateAsync({type: "blob", compression: "STORE"});
        downloadName = "Assistente_PA_PDF-A-2b.zip";
      }

      setPdfaRun({
        phase: "done",
        total: accepted.length,
        current: accepted.length,
        currentName: "",
        results,
        downloadBlob,
        downloadName,
        previewFile: lastUploaded,
        previewPage: 1,
        previewRev: Date.now(),
      });

      const failures = accepted.length - successes;
      const errParts: string[] = [];
      if (rejected.length) {
        errParts.push(rejected.slice(0, 3).join(" · ") + (rejected.length > 3 ? ` · +${rejected.length - 3} esclusi` : ""));
      }
      if (failures) {
        errParts.push(`${failures} document${failures === 1 ? "o non è stato convertito" : "i non sono stati convertiti"}.${successes ? " I file riusciti sono pronti per il download." : ""}`);
      }
      if (errParts.length) setError(errParts.join(" — "));

      if (successes > 0) {
        const valNote = verapdfCount === successes
          ? "Validazione ISO VeraPDF superata."
          : "Pre-verifica PDF/A-2b superata.";
        const sigNote = signed ? ` Attenzione: ${signed} document${signed === 1 ? "o" : "i"} con firma digitale (la conversione può invalidarla).` : "";
        setNotice(`${successes} PDF/A-2b ${successes === 1 ? "pronto" : "pronti"} per il download. ${valNote}${sigNote}`);
      } else {
        setNotice("");
      }
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
      setPdfaRun(prev => ({...prev, phase: "done", results}));
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function handleDownloadPdfaItem(index: number) {
    const item = pdfaRun.results[index];
    if (!item || item.status !== "completed" || !item.blob || busy || savingFile) return;
    setSavingFile(true);
    setError("");
    try {
      const saveRes = await saveBlobWithFeedback(item.blob, item.outputName, {
        title: "Salva PDF/A-2b",
      });
      if (saveRes.status === "cancelled") {
        setNotice(saveRes.notice);
        return;
      }
      setSavedPath(saveRes.path);
      setNotice(saveRes.notice);
      setPdfaRun(prev => ({
        ...prev,
        results: prev.results.map((entry, idx) =>
          idx === index
            ? {...entry, downloaded: true, savedPath: saveRes.path}
            : entry
        ),
      }));
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingFile(false);
    }
  }

  async function handleDownloadPdfaZip() {
    if (!pdfaRun.downloadBlob || !pdfaRun.downloadName || busy || savingFile) return;
    setSavingFile(true);
    setError("");
    try {
      const saveRes = await saveBlobWithFeedback(pdfaRun.downloadBlob, pdfaRun.downloadName, {
        title: "Salva archivio PDF/A-2b (.zip)",
      });
      if (saveRes.status === "cancelled") {
        setNotice(saveRes.notice);
        return;
      }
      setSavedPath(saveRes.path);
      setNotice(saveRes.notice);
      setPdfaRun(prev => ({
        ...prev,
        results: prev.results.map(entry =>
          entry.status === "completed" ? {...entry, downloaded: true} : entry
        ),
      }));
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingFile(false);
    }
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
    if (!isActive || !isRedact || !file) return;
    const viewport = viewportRef.current;
    if (!viewport) return;
    const measure = () => {
      if (viewport.clientWidth === 0 || viewport.clientHeight === 0) return;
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
  }, [file, isRedact, expanded, isActive]);

  React.useEffect(() => {
    if (viewportRef.current) {
      viewportRef.current.scrollTop = 0;
      viewportRef.current.scrollLeft = 0;
    }
    panRef.current = null;
  }, [page, expanded]);

  React.useEffect(() => {
    if (!isActive || !expanded) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {document.body.style.overflow = previous;};
  }, [expanded, isActive]);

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
    if (!isActive || !isRedact || !file) return;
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
  }, [isActive, isRedact, file, boxes, undoStack, redoStack, selectedBox, busy, reviewOpen, expanded]);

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
    setBusy(true); setError(""); setSavedPath(""); setNotice(isRedact ? "Applicazione degli oscuramenti in corso…" : "Conversione PDF/A-2b in corso…");
    try {
      const payloadBoxes = activeBoxes.map(({page: p, x0, y0, x1, y1}) => ({page: p, x0, y0, x1, y1}));
      const redactPayload = docSlot
        ? {boxes: payloadBoxes, pdfa: asPdfa, slot: docSlot}
        : {boxes: payloadBoxes, pdfa: asPdfa};
      const pdfaPayload = docSlot ? {slot: docSlot} : {};
      const blob = await downloadResult(isRedact ? "/api/redact" : "/api/pdfa",
        isRedact ? redactPayload : pdfaPayload);
      const suffix = isRedact ? (asPdfa ? "_OSCURATO_PDF-A-2b" : "_OSCURATO") : "_PDF-A-2b";
      const suggestedName = basename(file.filename) + suffix + ".pdf";
      const saveRes = await saveBlobWithFeedback(blob, suggestedName, {
        title: isRedact
          ? (asPdfa ? "Salva PDF oscurato (PDF/A-2b)" : "Salva PDF oscurato")
          : "Salva PDF/A-2b",
      });
      if (saveRes.status === "cancelled") {
        setNotice(saveRes.notice);
        return;
      }
      setSavedPath(saveRes.path);
      if (isRedact) {
        const summary = `${activeBoxes.length} aree oscurate${asPdfa ? " e conversione PDF/A-2b" : ""}. Controlla il risultato prima di distribuirlo.`;
        setNotice(saveRes.path ? `${saveRes.notice} — ${summary}` : `Esportazione completata: ${summary}`);
      } else {
        const summary = "PDF/A-2b creato. Verificati metadati dichiarati e profilo colore; per la conformità ISO completa è necessaria una verifica indipendente con veraPDF.";
        setNotice(saveRes.path ? `${saveRes.notice} — ${summary}` : summary);
      }
    } catch (err) {setNotice(""); setError(err instanceof Error ? err.message : String(err));}
    finally {setBusy(false);}
  }

  const completedPdfaCount = pdfaRun.results.filter(r => r.status === "completed").length;
  const downloadedPdfaCount = pdfaRun.results.filter(r => r.downloaded).length;

  return <div className="tool-page">
    <div className="tool-heading">
      <div>
        <div className="eyebrow">STRUMENTI PDF / {isRedact ? "PRIVACY · RIZZO PII" : "ARCHIVIAZIONE"}</div>
        <h1>{isRedact ? "Oscura dati sensibili" : "Converti in PDF/A"}</h1>
        <p>{isRedact ? "Carica un PDF, usa i suggerimenti automatici Rizzo PII (anche su scansioni OCR) oppure disegna/modifica manualmente i riquadri sull'anteprima." : "Trascina o seleziona uno o più file PDF, .p7m o Word (.docx): verranno convertiti e validati localmente, poi potrai scaricare ogni file singolarmente."}</p>
      </div>
      <div className="roleHeaderActions">
        <button type="button" className="btn light small" onClick={onBack}>{backLabel}</button>
        {onTerminateSession && (
          <button type="button" className="btn danger small" onClick={onTerminateSession}>
            Termina e esci
          </button>
        )}
      </div>
    </div>

    {isRedact ? (
      <div className="tool-steps">
        <span className={hasSelection ? "completed" : "current"}><b>{hasSelection ? "✓" : "1"}</b> Scegli il PDF</span><i/>
        <span className={hasSelection ? "current" : ""}><b>2</b> Oscura le aree</span><i/>
        <span className={reviewOpen ? "current" : ""}><b>3</b> Verifica e scarica</span>
      </div>
    ) : (
      <div className="tool-steps">
        <span className={pdfaRun.phase !== "idle" ? "completed" : "current"}><b>{pdfaRun.phase !== "idle" ? "✓" : "1"}</b> Carica file</span><i/>
        <span className={pdfaRun.phase === "converting" ? "current" : pdfaRun.phase === "done" ? "completed" : ""}><b>{pdfaRun.phase === "done" ? "✓" : "2"}</b> Conversione e validazione</span><i/>
        <span className={downloadedPdfaCount > 0 ? "completed" : pdfaRun.phase === "done" && completedPdfaCount > 0 ? "current" : ""}><b>{downloadedPdfaCount > 0 ? "✓" : "3"}</b> Download PDF/A-2b</span>
      </div>
    )}

    <input
      ref={inputRef}
      type="file"
      accept={isRedact
        ? ".pdf,.p7m,application/pdf,application/pkcs7-mime"
        : ".pdf,.p7m,.docx,application/pdf,application/pkcs7-mime,application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
      multiple={!isRedact}
      className="tool-hidden"
      aria-label={isRedact ? "Carica un PDF" : "Carica uno o più file PDF, .p7m o DOCX"}
      onChange={event => isRedact ? upload(event.target.files?.[0]) : convertDirectFiles(Array.from(event.target.files || []))}
    />

    {!hasSelection ? <div
      className={`tool-upload ${!isRedact && pdfaDragOver ? "tool-pdfa-drop-active" : ""}`}
      onDragOver={event => {
        event.preventDefault();
        if (!isRedact && !pdfaDragOver) setPdfaDragOver(true);
      }}
      onDragLeave={() => {
        if (!isRedact) setPdfaDragOver(false);
      }}
      onDrop={event => {
        event.preventDefault();
        setPdfaDragOver(false);
        if (isRedact) upload(event.dataTransfer.files?.[0]);
        else convertDirectFiles(Array.from(event.dataTransfer.files || []));
      }}
    >
      <div className="tool-upload-icon">{isRedact ? "▣" : "PDF/A"}</div>
      <h2>{isRedact ? "Trascina qui il tuo PDF" : "Trascina qui il file da convertire"}</h2>
      <p>{isRedact ? "Oppure scegli un documento dal computer, anche scansionato." : "Supporta PDF, buste firmate .p7m e documenti Word (.docx). Dopo la conversione potrai scaricare ogni file dal pulsante dedicato."}</p>
      <button className="btn primary" type="button" disabled={busy} onClick={() => inputRef.current?.click()}>{busy ? "Elaborazione…" : isRedact ? "Seleziona PDF" : "Seleziona file (PDF, .p7m, DOCX)"}</button>
      <small>{isRedact ? "Massimo 80 MB · Suggerimenti Rizzo PII in locale + modifica visiva manuale" : "PDF, .p7m e .docx (Word COM / fallback) · Validazione interna PDF/A-2b"} · Solo elaborazione locale · Nessun cloud</small>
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
                <img loading="lazy" src={`/api/page/${number}?${docSlot ? `slot=${encodeURIComponent(docSlot)}&` : ""}thumb=1&rev=${revision}`} alt={`Miniatura pagina ${number}`}/>
                <span>Pagina {number}</span>{pageCounts.has(number) && <b title={`${pageCounts.get(number)} aree oscurate`}>{pageCounts.get(number)}</b>}
              </button>)}
            </nav>
          <div ref={viewportRef} className={`tool-canvas-scroll ${editorMode === "pan" ? "pan-mode" : ""}`} onPointerDown={startPanning} onPointerMove={movePanning} onPointerUp={stopPanning} onPointerCancel={stopPanning} onPointerLeave={stopPanning}><div className="tool-image-wrap" style={{width: imageWidth}}>
            <img draggable={false} src={`/api/page/${page}?${docSlot ? `slot=${encodeURIComponent(docSlot)}&` : ""}${expanded ? "hd=1&" : ""}rev=${revision}`} alt={`Pagina ${page} da oscurare`} onLoad={event => {const img = event.currentTarget; if (img.naturalWidth && img.naturalHeight) setPageAspect(img.naturalWidth / img.naturalHeight);}}/>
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
          <SavedPathBanner savedPath={savedPath} />
        </aside>
      </div>
    </> : (
      <section
        className={`tool-pdfa-linear ${pdfaDragOver ? "tool-pdfa-drop-active" : ""}`}
        aria-label="Conversione diretta in PDF/A-2b"
        onDragOver={event => {
          event.preventDefault();
          if (!busy && !pdfaDragOver) setPdfaDragOver(true);
        }}
        onDragLeave={() => setPdfaDragOver(false)}
        onDrop={event => {
          event.preventDefault();
          setPdfaDragOver(false);
          if (!busy) convertDirectFiles(Array.from(event.dataTransfer.files || []));
        }}
      >
        {pdfaRun.phase === "converting" ? (
          <div className="tool-pdfa-progress-card">
            <div className="tool-pdfa-icon">A</div>
            <div className="tool-pdfa-progress-body">
              <div className="eyebrow">CONVERSIONE IN CORSO</div>
              <h2>Elaborazione e validazione PDF/A-2b…</h2>
              <p>
                File {Math.max(1, pdfaRun.current)} di {pdfaRun.total}: <strong>{pdfaRun.currentName}</strong>
              </p>
              <progress
                className="tool-pdfa-progress"
                max={Math.max(1, pdfaRun.total)}
                value={pdfaRun.current}
                aria-label="Avanzamento conversione PDF/A"
              />
            </div>
          </div>
        ) : (
          <>
            <div className="tool-pdfa-status-bar">
              <div className="tool-pdfa-status-info">
                <div className="tool-pdfa-icon">A</div>
                <div>
                  <div className="eyebrow">FLUSSO DIRETTO PDF/A-2B</div>
                  <h2>
                    {pdfaRun.results.filter(r => r.status === "completed").length > 0
                      ? pdfaRun.results.length === 1
                        ? pdfaRun.results[0].outputName
                        : `${pdfaRun.results.filter(r => r.status === "completed").length} di ${pdfaRun.results.length} file convertiti in PDF/A-2b`
                      : "Conversione non completata"}
                  </h2>
                  <div className="tool-pdfa-badges">
                    {pdfaRun.results.some(r => r.status === "completed" && r.validated) && (
                      <span className="tool-pdfa-badge ok">✓ Validato ISO VeraPDF</span>
                    )}
                    {pdfaRun.results.some(r => r.status === "completed" && !r.validated) && (
                      <span className="tool-pdfa-badge preflight">✓ Pre-verifica PDF/A-2b superata</span>
                    )}
                    {pdfaRun.results.some(r => r.extractedFromP7m) && (
                      <span className="tool-pdfa-badge meta">Sbustato da .p7m</span>
                    )}
                    {pdfaRun.results.some(r => r.convertedFromDocx) && (
                      <span className="tool-pdfa-badge meta">
                        {pdfaRun.results.some(r => r.docxEngine === "libreoffice")
                          ? "Convertito da Word (LibreOffice)"
                          : "Convertito da Word (COM)"}
                      </span>
                    )}
                  </div>
                </div>
              </div>
              <div className="tool-pdfa-actions">
                {completedPdfaCount > 1 && pdfaRun.downloadBlob && pdfaRun.downloadName && (
                  <button
                    type="button"
                    className="btn light"
                    disabled={busy || savingFile}
                    onClick={() => void handleDownloadPdfaZip()}
                  >
                    Scarica tutto (.zip)
                  </button>
                )}
                <button
                  type="button"
                  className="btn light"
                  disabled={busy || savingFile}
                  onClick={() => inputRef.current?.click()}
                >
                  Converti altro file
                </button>
              </div>
            </div>

            {savedPath && !pdfaRun.results.some(r => r.savedPath === savedPath) && (
              <SavedPathBanner savedPath={savedPath} />
            )}

            {pdfaRun.results.some(r => r.hasSignatures) && (
              <div className="tool-warning" role="alert">
                Il documento originale contiene firme digitali o busta .p7m: la conversione in PDF/A-2b genera un nuovo file archiviabile che può invalidare la firma digitale. Conserva sempre l'originale.
              </div>
            )}

            {pdfaRun.results.length > 0 && (
              <ul className="tool-pdfa-results-compact" aria-label="File convertiti in PDF/A">
                {pdfaRun.results.map((item, idx) => (
                  <li key={`${item.sourceName}-${idx}`} className={`tool-pdfa-result-row ${item.status}`}>
                    <div className="tool-pdfa-result-main">
                      <div className="tool-pdfa-result-info">
                        <strong>{item.sourceName}</strong>
                        <span>
                          {item.status === "completed"
                            ? `→ ${item.outputName}`
                            : item.error || "Conversione non riuscita"}
                        </span>
                      </div>
                      <div className="tool-pdfa-result-actions">
                        <span className={`tool-batch-status ${item.status}`}>
                          {item.status === "completed"
                            ? item.downloaded
                              ? "✓ Scaricato"
                              : "✓ Pronto"
                            : "✕ Errore"}
                        </span>
                        {item.status === "completed" && item.blob && (
                          <button
                            type="button"
                            className="btn small primary"
                            disabled={busy || savingFile}
                            title={`Scarica ${item.outputName}`}
                            onClick={() => void handleDownloadPdfaItem(idx)}
                          >
                            Download
                          </button>
                        )}
                      </div>
                    </div>
                    {item.savedPath && <SavedPathBanner savedPath={item.savedPath} />}
                  </li>
                ))}
              </ul>
            )}

            {pdfaRun.previewFile && pdfaRun.previewFile.pages > 0 && (
              <div className="tool-pdfa-preview">
                <div className="tool-panel-head">
                  <div>
                    <h2>Anteprima documento</h2>
                    <p>{pdfaRun.previewFile.filename} · {pdfaRun.previewFile.pages} {pdfaRun.previewFile.pages === 1 ? "pagina" : "pagine"}</p>
                  </div>
                  {pdfaRun.previewFile.pages > 1 && (
                    <div className="tool-pdfa-pagenav">
                      <button
                        type="button"
                        className="btn small light"
                        disabled={pdfaRun.previewPage <= 1}
                        onClick={() => setPdfaRun(prev => ({...prev, previewPage: Math.max(1, prev.previewPage - 1)}))}
                      >
                        ← Precedente
                      </button>
                      <span>Pagina {pdfaRun.previewPage} di {pdfaRun.previewFile.pages}</span>
                      <button
                        type="button"
                        className="btn small light"
                        disabled={pdfaRun.previewPage >= (pdfaRun.previewFile?.pages || 1)}
                        onClick={() => setPdfaRun(prev => ({...prev, previewPage: Math.min(prev.previewFile?.pages || 1, prev.previewPage + 1)}))}
                      >
                        Successiva →
                      </button>
                    </div>
                  )}
                </div>
                <div className="tool-pdfa-preview-stage">
                  <img
                    src={`/api/page/${pdfaRun.previewPage}?${docSlot ? `slot=${encodeURIComponent(docSlot)}&` : ""}rev=${pdfaRun.previewRev}`}
                    alt={`Anteprima pagina ${pdfaRun.previewPage} di ${pdfaRun.previewFile.filename}`}
                  />
                </div>
              </div>
            )}

            <div className="tool-pdfa-redrop">Trascina qui altri file PDF, .p7m o .docx per prepararli alla conversione</div>
          </>
        )}
      </section>
    )}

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
