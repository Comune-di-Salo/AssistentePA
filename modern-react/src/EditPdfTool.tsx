import * as React from "react";
import "./tools.css";
import "./edit-pdf.css";
import type {
  AcroFormField,
  AcroFormFieldType,
  EditPdfAcroFormDetectResponse,
  EditPdfAnnotation,
  EditPdfDocMeta,
  EditPdfExportMode,
  EditPdfPagopaDetectResponse,
  EditPdfPagopaNotice,
  EditPdfSplitRange,
  EditPdfWorkspacePage,
} from "./types";

const MAX_PDF_SIZE = 80 * 1024 * 1024;
const DOC_COLORS = ["#147b73", "#2563eb", "#b45309", "#7c3aed", "#be123c", "#047857"];
const ANNOTATION_COLORS = [
  {hex: "#111827", label: "Nero"},
  {hex: "#1d4ed8", label: "Blu"},
  {hex: "#b91c1c", label: "Rosso"},
  {hex: "#047857", label: "Verde"},
];
const ACROFORM_TYPE_LABELS: Array<{value: AcroFormFieldType; label: string}> = [
  {value: "text", label: "Testo"},
  {value: "multiline", label: "Testo multi-riga"},
  {value: "checkbox", label: "Casella (Checkbox)"},
  {value: "date", label: "Data"},
  {value: "signature", label: "Firma"},
  {value: "dropdown", label: "Elenco"},
  {value: "radio", label: "Radio"},
];

function makeId(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

function sanitizeStem(name: string): string {
  return (
    name
      .replace(/(\.p7m)+$/i, "")
      .replace(/\.(pdf|docx)$/i, "")
      .replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_")
      .trim()
      .slice(0, 90) || "Documento_Modificato"
  );
}

function uploadContentType(name: string): string {
  if (/\.p7m$/i.test(name)) return "application/pkcs7-mime";
  if (/\.docx$/i.test(name)) {
    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  }
  return "application/pdf";
}

function clamp(v: number, min = 0, max = 1): number {
  return Math.max(min, Math.min(max, v));
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      const commaIdx = dataUrl.indexOf(",");
      resolve(commaIdx >= 0 ? dataUrl.slice(commaIdx + 1) : dataUrl);
    };
    reader.onerror = () => reject(new Error("Impossibile leggere il file esportato."));
    reader.readAsDataURL(blob);
  });
}

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const m = /filename="([^"]+)"/i.exec(header);
  return m?.[1] || fallback;
}

export function reorderWorkspacePages(
  pages: EditPdfWorkspacePage[],
  movingIds: ReadonlySet<string>,
  targetId: string,
  position: "before" | "after"
): EditPdfWorkspacePage[] {
  if (movingIds.size === 0 || movingIds.has(targetId)) return pages;
  const moving = pages.filter(p => movingIds.has(p.uid));
  if (moving.length === 0) return pages;
  const remaining = pages.filter(p => !movingIds.has(p.uid));
  const targetIdx = remaining.findIndex(p => p.uid === targetId);
  if (targetIdx === -1) return pages;
  const insertAt = position === "after" ? targetIdx + 1 : targetIdx;
  return [
    ...remaining.slice(0, insertAt),
    ...moving,
    ...remaining.slice(insertAt),
  ];
}

export function parseClientPageRange(
  spec: string,
  totalPages: number
): {pages: number[]; error: string} {
  if (totalPages < 1) {
    return {pages: [], error: "Nessuna pagina disponibile."};
  }
  const raw = String(spec || "").trim();
  if (!raw) {
    return {pages: [], error: "Inserisci pagine (es. 1-3, 5)."};
  }
  const tokens = raw.split(/[,;]+/).map(t => t.trim()).filter(Boolean);
  if (tokens.length === 0) {
    return {pages: [], error: "Intervallo vuoto."};
  }
  const pages: number[] = [];
  for (const tok of tokens) {
    const normalized = tok.replace(/[\u2013\u2014]/g, "-");
    if (normalized.includes("-")) {
      const parts = normalized.split("-").map(s => s.trim());
      if (parts.length !== 2 || !/^\d+$/.test(parts[0]) || !/^\d+$/.test(parts[1])) {
        return {pages: [], error: `Intervallo non valido: «${tok}»`};
      }
      const start = Number(parts[0]);
      const end = Number(parts[1]);
      if (start < 1 || end > totalPages || start > end) {
        return {pages: [], error: `Intervallo fuori limiti (1–${totalPages}): «${tok}»`};
      }
      for (let i = start; i <= end; i += 1) pages.push(i);
    } else {
      if (!/^\d+$/.test(normalized)) {
        return {pages: [], error: `Pagina non valida: «${tok}»`};
      }
      const n = Number(normalized);
      if (n < 1 || n > totalPages) {
        return {pages: [], error: `Pagina ${n} fuori limiti (1–${totalPages})`};
      }
      pages.push(n);
    }
  }
  return {pages, error: ""};
}

function buildPagesForDoc(meta: EditPdfDocMeta, colorIndex: number): EditPdfWorkspacePage[] {
  const sizes = meta.pageSizes || [];
  return Array.from({length: meta.pages}, (_, idx) => {
    const pNo = idx + 1;
    const sz = sizes.find(s => s.page === pNo);
    return {
      uid: makeId("pg"),
      docId: meta.docId,
      docName: meta.filename,
      originalFilename: meta.originalFilename || meta.filename,
      extractedFromP7m: Boolean(meta.extractedFromP7m),
      hasSignatures: Boolean(meta.hasSignatures || meta.extractedFromP7m),
      sourcePage: pNo,
      width: sz?.width || 595,
      height: sz?.height || 842,
      colorIndex,
      annotations: [],
      formFields: undefined,
    };
  });
}

export function EditPdfTool({
  onBack,
  backLabel = "← Home",
}: {
  onBack: () => void;
  backLabel?: string;
}) {
  const [docs, setDocs] = React.useState<EditPdfDocMeta[]>([]);
  const [pages, setPages] = React.useState<EditPdfWorkspacePage[]>([]);
  const [undoStack, setUndoStack] = React.useState<EditPdfWorkspacePage[][]>([]);
  const [redoStack, setRedoStack] = React.useState<EditPdfWorkspacePage[][]>([]);
  const [activePageUid, setActivePageUid] = React.useState("");
  const [selectedUids, setSelectedUids] = React.useState<string[]>([]);
  const [anchorUid, setAnchorUid] = React.useState("");

  const [toolMode, setToolMode] = React.useState<"view" | "annotate">("view");
  const [selectedAnnId, setSelectedAnnId] = React.useState("");
  const [editingAnnId, setEditingAnnId] = React.useState("");
  const [zoom, setZoom] = React.useState(1);
  const [fitPage, setFitPage] = React.useState(true);
  const [viewportSize, setViewportSize] = React.useState({width: 0, height: 0});
  const [stageWidth, setStageWidth] = React.useState(595);

  const [exportMode, setExportMode] = React.useState<EditPdfExportMode>("single");
  const [outputName, setOutputName] = React.useState("Documento_Modificato");
  const [ranges, setRanges] = React.useState<EditPdfSplitRange[]>([
    {id: "rng_1", name: "Parte_01", spec: "1"},
  ]);
  const [asPdfa, setAsPdfa] = React.useState(false);

  const [fileDropActive, setFileDropActive] = React.useState(false);
  const [draggedPageUids, setDraggedPageUids] = React.useState<string[]>([]);
  const [dropTarget, setDropTarget] = React.useState<{uid: string; pos: "before" | "after"} | null>(null);

  const [uploading, setUploading] = React.useState(false);
  const [exporting, setExporting] = React.useState(false);
  const [notice, setNotice] = React.useState("");
  const [error, setError] = React.useState("");

  const [acroformDetecting, setAcroformDetecting] = React.useState(false);
  const [acroformAiFallback, setAcroformAiFallback] = React.useState(true);
  const [acroformStats, setAcroformStats] = React.useState<{
    totalFields: number;
    countsBySource: {native: number; heuristic: number; ai: number};
    ocrPages: number[];
    aiPages: number[];
  } | null>(null);
  const [selectedFieldIdx, setSelectedFieldIdx] = React.useState<number | null>(null);

  const [pagopaDetecting, setPagopaDetecting] = React.useState(false);
  const [pagopaAiFallback, setPagopaAiFallback] = React.useState(true);
  const [pagopaResult, setPagopaResult] = React.useState<EditPdfPagopaDetectResponse | null>(null);
  const [pagopaNotices, setPagopaNotices] = React.useState<EditPdfPagopaNotice[]>([]);
  const [pagopaBannerDismissed, setPagopaBannerDismissed] = React.useState(false);

  const inputRef = React.useRef<HTMLInputElement>(null);
  const viewportRef = React.useRef<HTMLDivElement>(null);
  const overlayRef = React.useRef<HTMLDivElement>(null);
  const annDragRef = React.useRef<{
    annId: string;
    startClientX: number;
    startClientY: number;
    origX: number;
    origY: number;
  } | null>(null);
  const fieldDragRef = React.useRef<{
    fieldIdx: number;
    startClientX: number;
    startClientY: number;
    origBbox: [number, number, number, number];
  } | null>(null);

  const docColorMap = React.useMemo(() => {
    const map = new Map<string, number>();
    docs.forEach((d, idx) => map.set(d.docId, idx % DOC_COLORS.length));
    return map;
  }, [docs]);

  const activeIndex = React.useMemo(
    () => Math.max(0, pages.findIndex(p => p.uid === activePageUid)),
    [pages, activePageUid]
  );
  const activePage = pages[activeIndex] || pages[0] || null;
  const selectedSet = React.useMemo(() => new Set(selectedUids), [selectedUids]);
  const activeAnn = React.useMemo(
    () => activePage?.annotations.find(a => a.id === selectedAnnId) || null,
    [activePage, selectedAnnId]
  );
  const activeFormFields = React.useMemo(
    () => activePage?.formFields || [],
    [activePage]
  );
  const activeFormField = React.useMemo(
    () => (selectedFieldIdx !== null ? activeFormFields[selectedFieldIdx] || null : null),
    [activeFormFields, selectedFieldIdx]
  );
  const totalAcroformFields = React.useMemo(
    () => pages.reduce((acc, p) => acc + (p.formFields?.length || 0), 0),
    [pages]
  );

  const anySignature = React.useMemo(
    () => docs.some(d => d.hasSignatures || d.extractedFromP7m || d.signatureFlag > 0),
    [docs]
  );

  const commitPages = React.useCallback(
    (nextPages: EditPdfWorkspacePage[], pushHistory = true) => {
      setPages(prev => {
        if (pushHistory) {
          setUndoStack(u => [...u.slice(-29), prev]);
          setRedoStack([]);
        }
        return nextPages;
      });
    },
    []
  );

  const handleUndo = React.useCallback(() => {
    if (undoStack.length === 0 || exporting || uploading) return;
    const prevSnapshot = undoStack[undoStack.length - 1];
    setRedoStack(r => [...r, pages]);
    setUndoStack(u => u.slice(0, -1));
    setPages(prevSnapshot);
    if (prevSnapshot.length > 0 && !prevSnapshot.some(p => p.uid === activePageUid)) {
      setActivePageUid(prevSnapshot[0].uid);
    }
    setSelectedUids(s => s.filter(id => prevSnapshot.some(p => p.uid === id)));
    setNotice("Ultima modifica annullata.");
  }, [undoStack, pages, activePageUid, exporting, uploading]);

  const handleRedo = React.useCallback(() => {
    if (redoStack.length === 0 || exporting || uploading) return;
    const nextSnapshot = redoStack[redoStack.length - 1];
    setUndoStack(u => [...u, pages]);
    setRedoStack(r => r.slice(0, -1));
    setPages(nextSnapshot);
    if (nextSnapshot.length > 0 && !nextSnapshot.some(p => p.uid === activePageUid)) {
      setActivePageUid(nextSnapshot[0].uid);
    }
    setNotice("Modifica ripristinata.");
  }, [redoStack, pages, activePageUid, exporting, uploading]);

  React.useEffect(() => {
    const vp = viewportRef.current;
    if (!vp) return;
    const measure = () => {
      const style = window.getComputedStyle(vp);
      const px = parseFloat(style.paddingLeft || "0") + parseFloat(style.paddingRight || "0");
      const py = parseFloat(style.paddingTop || "0") + parseFloat(style.paddingBottom || "0");
      setViewportSize({
        width: Math.max(0, vp.clientWidth - px),
        height: Math.max(0, vp.clientHeight - py),
      });
    };
    measure();
    if (typeof ResizeObserver !== "undefined") {
      const obs = new ResizeObserver(measure);
      obs.observe(vp);
      return () => obs.disconnect();
    }
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [pages.length]);

  React.useEffect(() => {
    const el = overlayRef.current;
    if (!el) return;
    const updateWidth = () => {
      if (el.clientWidth > 0) setStageWidth(el.clientWidth);
    };
    updateWidth();
    if (typeof ResizeObserver !== "undefined") {
      const obs = new ResizeObserver(updateWidth);
      obs.observe(el);
      return () => obs.disconnect();
    }
    window.addEventListener("resize", updateWidth);
    return () => window.removeEventListener("resize", updateWidth);
  }, [activePage?.uid, zoom, fitPage, viewportSize.width]);

  const deletePagesByUids = React.useCallback(
    (uidsToDelete: ReadonlySet<string>) => {
      if (uidsToDelete.size === 0) return;
      const next = pages.filter(p => !uidsToDelete.has(p.uid));
      commitPages(next);
      setSelectedUids(prev => prev.filter(id => !uidsToDelete.has(id)));
      setSelectedAnnId("");
      setEditingAnnId("");
      if (!next.some(p => p.uid === activePageUid)) {
        setActivePageUid(next[0]?.uid || "");
      }
      setNotice(
        uidsToDelete.size === 1
          ? "1 pagina rimossa dall'area di lavoro."
          : `${uidsToDelete.size} pagine rimosse dall'area di lavoro.`
      );
    },
    [pages, activePageUid, commitPages]
  );

  React.useEffect(() => {
    if (pages.length === 0) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLElement &&
        e.target.closest("input,textarea,select,[contenteditable='true']")
      ) {
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        handleRedo();
      } else if ((e.key === "Delete" || e.key === "Backspace") && selectedUids.length > 0) {
        e.preventDefault();
        deletePagesByUids(new Set(selectedUids));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [pages.length, selectedUids, handleUndo, handleRedo, deletePagesByUids]);

  async function runPagopaDetect(targetPages: EditPdfWorkspacePage[], autoTriggered = false) {
    if (targetPages.length === 0 || pagopaDetecting) return;
    setPagopaDetecting(true);
    if (!autoTriggered) setError("");
    try {
      const resp = await fetch("/api/edit-pdf/pagopa/detect", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          pages: targetPages.map(p => ({docId: p.docId, sourcePage: p.sourcePage})),
          aiFallback: pagopaAiFallback,
          useOcr: true,
        }),
      });
      const payload = await resp.json().catch(() => ({error: "Riconoscimento PagoPA non riuscito"}));
      if (!resp.ok) {
        throw new Error(payload.error || "Riconoscimento PagoPA non riuscito");
      }
      const res = payload as EditPdfPagopaDetectResponse;
      setPagopaResult(res);
      setPagopaNotices(res.notices || []);
      setPagopaBannerDismissed(false);
      if (res.isPagopaDocument) {
        setNotice(
          `Rilevati ${res.recognizedCount} avvisi PagoPA su ${res.totalPages} pagine` +
            (res.aiFallbackCount > 0 ? ` (${res.aiFallbackCount} con fallback AI)` : " (regole Regex)") +
            ": puoi applicare subito la suddivisione."
        );
      } else if (!autoTriggered) {
        setNotice("Nessun avviso PagoPA standard rilevato nelle pagine correnti.");
      }
    } catch (err) {
      if (!autoTriggered) {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setPagopaDetecting(false);
    }
  }

  async function uploadFiles(candidates: File[], insertAtUid?: string, insertPos: "before" | "after" = "after") {
    if (uploading || exporting || candidates.length === 0) return;
    const accepted: File[] = [];
    const rejected: string[] = [];
    for (const file of candidates) {
      if (!/\.(pdf|p7m|docx)$/i.test(file.name)) {
        rejected.push(`${file.name}: usa file .pdf, .pdf.p7m, .p7m o .docx`);
        continue;
      }
      if (file.size > MAX_PDF_SIZE) {
        rejected.push(`${file.name}: supera 80 MB`);
        continue;
      }
      accepted.push(file);
    }

    if (accepted.length === 0) {
      if (rejected.length) setError(rejected.join(" · "));
      return;
    }

    setUploading(true);
    setError("");
    setNotice(`Caricamento di ${accepted.length} file in corso…`);

    const uploadedDocs: EditPdfDocMeta[] = [];
    const appendedPages: EditPdfWorkspacePage[] = [];
    let nextColorIdx = docs.length;

    try {
      for (const candidate of accepted) {
        const resp = await fetch("/api/edit-pdf/upload", {
          method: "POST",
          headers: {
            "Content-Type": uploadContentType(candidate.name),
            "X-Pdf-Name": encodeURIComponent(candidate.name),
          },
          body: await candidate.arrayBuffer(),
        });
        const payload = await resp.json().catch(() => ({error: "Caricamento non riuscito"}));
        if (!resp.ok) {
          throw new Error(`${candidate.name}: ${payload.error || "caricamento non riuscito"}`);
        }
        const meta = payload as EditPdfDocMeta;
        uploadedDocs.push(meta);
        const colorIdx = nextColorIdx % DOC_COLORS.length;
        nextColorIdx += 1;
        appendedPages.push(...buildPagesForDoc(meta, colorIdx));
      }

      if (uploadedDocs.length > 0) {
        const nextDocs = [...docs, ...uploadedDocs];
        setDocs(nextDocs);

        let nextPages: EditPdfWorkspacePage[];
        if (insertAtUid && pages.some(p => p.uid === insertAtUid)) {
          const targetIdx = pages.findIndex(p => p.uid === insertAtUid);
          const pos = insertPos === "after" ? targetIdx + 1 : targetIdx;
          nextPages = [...pages.slice(0, pos), ...appendedPages, ...pages.slice(pos)];
        } else {
          nextPages = [...pages, ...appendedPages];
        }
        commitPages(nextPages, pages.length > 0);

        if (!activePageUid && appendedPages[0]) {
          setActivePageUid(appendedPages[0].uid);
          setSelectedUids([appendedPages[0].uid]);
          setAnchorUid(appendedPages[0].uid);
        }
        if (docs.length === 0 && uploadedDocs[0]) {
          setOutputName(
            uploadedDocs.length === 1
              ? sanitizeStem(uploadedDocs[0].filename)
              : `${sanitizeStem(uploadedDocs[0].filename)}_unito`
          );
          if (appendedPages.length > 1) {
            const half = Math.ceil(appendedPages.length / 2);
            setRanges([
              {id: makeId("rng"), name: "Parte_01", spec: `1-${half}`},
              {id: makeId("rng"), name: "Parte_02", spec: `${half + 1}-${appendedPages.length}`},
            ]);
          } else {
            setRanges([{id: makeId("rng"), name: "Parte_01", spec: "1"}]);
          }
        }

        const p7mCount = uploadedDocs.filter(d => d.extractedFromP7m).length;
        const docxCount = uploadedDocs.filter(d => d.convertedFromDocx).length;
        setNotice(
          `Aggiunt${uploadedDocs.length === 1 ? "o" : "i"} ${uploadedDocs.length} file (${appendedPages.length} pagine)` +
            (p7mCount > 0 ? ` · ${p7mCount} bust${p7mCount === 1 ? "a" : "e"} .p7m sbustat${p7mCount === 1 ? "a" : "e"} automaticamente` : "") +
            (docxCount > 0 ? ` · ${docxCount} Word .docx convertit${docxCount === 1 ? "o" : "i"}` : "") +
            "."
        );

        const hasPagopaHint = uploadedDocs.some(d => Boolean(d.pagopaHint?.suspected || d.pagopaHint?.detected));
        if (hasPagopaHint) {
          void runPagopaDetect(nextPages, true);
        }
      }
      if (rejected.length) {
        setError(rejected.join(" · "));
      }
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function removeDocumentFromSession(docId: string) {
    if (uploading || exporting) return;
    try {
      await fetch("/api/edit-pdf/remove", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({docId}),
      });
    } catch {
      // ignora se offline in test
    }
    const nextDocs = docs.filter(d => d.docId !== docId);
    const nextPages = pages.filter(p => p.docId !== docId);
    setDocs(nextDocs);
    commitPages(nextPages);
    setSelectedUids(prev => prev.filter(id => nextPages.some(p => p.uid === id)));
    setSelectedFieldIdx(null);
    setPagopaResult(null);
    setPagopaNotices([]);
    if (!nextPages.some(p => p.uid === activePageUid)) {
      setActivePageUid(nextPages[0]?.uid || "");
    }
    setNotice("Documento rimosso dall'area di lavoro.");
  }

  async function resetWorkspace() {
    if (uploading || exporting) return;
    try {
      await fetch("/api/edit-pdf/remove", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({clearAll: true}),
      });
    } catch {
      // ignora in test
    }
    setDocs([]);
    setPages([]);
    setUndoStack([]);
    setRedoStack([]);
    setActivePageUid("");
    setSelectedUids([]);
    setAnchorUid("");
    setSelectedAnnId("");
    setEditingAnnId("");
    setSelectedFieldIdx(null);
    setAcroformStats(null);
    setPagopaResult(null);
    setPagopaNotices([]);
    setPagopaBannerDismissed(false);
    setError("");
    setNotice("");
  }

  function handleThumbClick(uid: string, event: React.MouseEvent) {
    setActivePageUid(uid);
    setSelectedAnnId("");
    setEditingAnnId("");
    setSelectedFieldIdx(null);
    if (event.shiftKey && anchorUid) {
      const aIdx = pages.findIndex(p => p.uid === anchorUid);
      const bIdx = pages.findIndex(p => p.uid === uid);
      if (aIdx !== -1 && bIdx !== -1) {
        const [from, to] = aIdx < bIdx ? [aIdx, bIdx] : [bIdx, aIdx];
        const sliceUids = pages.slice(from, to + 1).map(p => p.uid);
        setSelectedUids(sliceUids);
        return;
      }
    }
    if (event.ctrlKey || event.metaKey) {
      setSelectedUids(prev =>
        prev.includes(uid) ? prev.filter(x => x !== uid) : [...prev, uid]
      );
      setAnchorUid(uid);
      return;
    }
    setSelectedUids([uid]);
    setAnchorUid(uid);
  }

  function toggleThumbCheckbox(uid: string) {
    setSelectedUids(prev =>
      prev.includes(uid) ? prev.filter(x => x !== uid) : [...prev, uid]
    );
    setAnchorUid(uid);
  }

  function moveSelectedStep(direction: -1 | 1) {
    const moving = selectedUids.length > 0 ? new Set(selectedUids) : (activePage ? new Set([activePage.uid]) : new Set<string>());
    if (moving.size === 0) return;
    const indices = pages
      .map((p, idx) => (moving.has(p.uid) ? idx : -1))
      .filter(i => i !== -1);
    if (indices.length === 0) return;
    if (direction === -1) {
      const firstIdx = indices[0];
      if (firstIdx <= 0) return;
      const targetUid = pages[firstIdx - 1].uid;
      commitPages(reorderWorkspacePages(pages, moving, targetUid, "before"));
    } else {
      const lastIdx = indices[indices.length - 1];
      if (lastIdx >= pages.length - 1) return;
      const targetUid = pages[lastIdx + 1].uid;
      commitPages(reorderWorkspacePages(pages, moving, targetUid, "after"));
    }
  }

  function handleThumbDragStart(uid: string, event: React.DragEvent) {
    const group = selectedSet.has(uid) && selectedUids.length > 0 ? selectedUids : [uid];
    setDraggedPageUids(group);
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/x-editpdf-pages", JSON.stringify(group));
  }

  function handleThumbDragOver(uid: string, event: React.DragEvent) {
    event.preventDefault();
    if (event.dataTransfer.files && event.dataTransfer.files.length > 0) {
      event.dataTransfer.dropEffect = "copy";
    } else {
      event.dataTransfer.dropEffect = "move";
    }
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect();
    const pos: "before" | "after" = event.clientY < rect.top + rect.height / 2 ? "before" : "after";
    setDropTarget(prev => (prev?.uid === uid && prev?.pos === pos ? prev : {uid, pos}));
  }

  function handleThumbDrop(uid: string, event: React.DragEvent) {
    event.preventDefault();
    event.stopPropagation();
    const pos = dropTarget?.uid === uid ? dropTarget.pos : "after";
    setDropTarget(null);
    setFileDropActive(false);

    if (event.dataTransfer.files && event.dataTransfer.files.length > 0) {
      void uploadFiles(Array.from(event.dataTransfer.files), uid, pos);
      setDraggedPageUids([]);
      return;
    }

    let moving = draggedPageUids;
    if (moving.length === 0) {
      try {
        const raw = event.dataTransfer.getData("text/x-editpdf-pages");
        if (raw) moving = JSON.parse(raw);
      } catch {
        moving = [];
      }
    }
    setDraggedPageUids([]);
    if (moving.length === 0) return;
    const movingSet = new Set(moving);
    if (movingSet.has(uid)) return;
    const reordered = reorderWorkspacePages(pages, movingSet, uid, pos);
    commitPages(reordered);
    setNotice("Ordine delle pagine aggiornato.");
  }

  function updatePageAnnotations(pageUid: string, updater: (prev: EditPdfAnnotation[]) => EditPdfAnnotation[], pushHistory = true) {
    const next = pages.map(p =>
      p.uid === pageUid ? {...p, annotations: updater(p.annotations)} : p
    );
    commitPages(next, pushHistory);
  }

  function addAnnotationAt(x: number, y: number) {
    if (!activePage) return;
    const clampedX = clamp(x, 0.02, 0.84);
    const clampedY = clamp(y, 0.02, 0.9);
    const newAnn: EditPdfAnnotation = {
      id: makeId("ann"),
      text: "Nuovo testo",
      x: clampedX,
      y: clampedY,
      width: clamp(Math.min(0.38, 0.96 - clampedX), 0.14, 0.9),
      height: 0.08,
      fontSize: 13,
      color: "#111827",
      background: "none",
      bold: false,
    };
    updatePageAnnotations(activePage.uid, prev => [...prev, newAnn]);
    setSelectedAnnId(newAnn.id);
    setEditingAnnId(newAnn.id);
    setToolMode("view");
  }

  function handleOverlayClick(event: React.MouseEvent<HTMLDivElement>) {
    if (!activePage || toolMode !== "annotate" || !overlayRef.current) return;
    if (event.target !== overlayRef.current) return;
    const rect = overlayRef.current.getBoundingClientRect();
    const x = (event.clientX - rect.left) / Math.max(rect.width, 1);
    const y = (event.clientY - rect.top) / Math.max(rect.height, 1);
    addAnnotationAt(x, y);
  }

  function startAnnDrag(ann: EditPdfAnnotation, event: React.PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    if ((event.target as HTMLElement).closest("textarea,button")) return;
    event.stopPropagation();
    setSelectedAnnId(ann.id);
    annDragRef.current = {
      annId: ann.id,
      startClientX: event.clientX,
      startClientY: event.clientY,
      origX: ann.x,
      origY: ann.y,
    };
    (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
  }

  function moveAnnDrag(event: React.PointerEvent<HTMLDivElement>) {
    const drag = annDragRef.current;
    if (!drag || !activePage || !overlayRef.current) return;
    const rect = overlayRef.current.getBoundingClientRect();
    const dx = (event.clientX - drag.startClientX) / Math.max(rect.width, 1);
    const dy = (event.clientY - drag.startClientY) / Math.max(rect.height, 1);
    const nx = clamp(drag.origX + dx, 0, 0.95);
    const ny = clamp(drag.origY + dy, 0, 0.95);
    setPages(prev =>
      prev.map(p =>
        p.uid !== activePage.uid
          ? p
          : {
              ...p,
              annotations: p.annotations.map(a =>
                a.id === drag.annId ? {...a, x: nx, y: ny} : a
              ),
            }
      )
    );
  }

  function endAnnDrag() {
    annDragRef.current = null;
  }

  function updateSelectedAnn(patch: Partial<EditPdfAnnotation>) {
    if (!activePage || !selectedAnnId) return;
    updatePageAnnotations(
      activePage.uid,
      prev => prev.map(a => (a.id === selectedAnnId ? {...a, ...patch} : a)),
      false
    );
  }

  function removeAnnotation(annId: string) {
    if (!activePage) return;
    updatePageAnnotations(activePage.uid, prev => prev.filter(a => a.id !== annId));
    if (selectedAnnId === annId) setSelectedAnnId("");
    if (editingAnnId === annId) setEditingAnnId("");
  }

  function updatePageFormFields(
    pageUid: string,
    updater: (prev: AcroFormField[]) => AcroFormField[],
    pushHistory = true
  ) {
    const next = pages.map(p =>
      p.uid === pageUid ? {...p, formFields: updater(p.formFields || [])} : p
    );
    commitPages(next, pushHistory);
  }

  async function handleDetectAcroform() {
    if (pages.length === 0 || uploading || exporting || acroformDetecting) return;
    setAcroformDetecting(true);
    setError("");
    setNotice("Analisi campi compilabili AcroForm in corso…");
    try {
      const resp = await fetch("/api/edit-pdf/acroform/detect", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          pages: pages.map(p => ({docId: p.docId, sourcePage: p.sourcePage})),
          aiFallback: acroformAiFallback,
          useOcr: true,
        }),
      });
      const payload = await resp.json().catch(() => ({error: "Rilevamento AcroForm non riuscito"}));
      if (!resp.ok) {
        throw new Error(payload.error || "Rilevamento AcroForm non riuscito");
      }
      const res = payload as EditPdfAcroFormDetectResponse;
      const byPage = new Map<number, AcroFormField[]>();
      for (const field of res.fields || []) {
        const list = byPage.get(field.page) || [];
        list.push(field);
        byPage.set(field.page, list);
      }
      const nextPages = pages.map((pg, idx) => ({
        ...pg,
        formFields: byPage.get(idx + 1) || [],
      }));
      commitPages(nextPages);
      setAcroformStats({
        totalFields: res.totalFields || 0,
        countsBySource: res.countsBySource || {native: 0, heuristic: 0, ai: 0},
        ocrPages: res.ocrPages || [],
        aiPages: res.aiPages || [],
      });
      const activeCount = (byPage.get(activeIndex + 1) || []).length;
      setSelectedFieldIdx(activeCount > 0 ? 0 : null);
      setNotice(
        res.totalFields > 0
          ? `Rilevati ${res.totalFields} campi AcroForm (${res.countsBySource?.heuristic || 0} geometrici, ${res.countsBySource?.native || 0} nativi, ${res.countsBySource?.ai || 0} AI).`
          : "Nessun campo rilevato automaticamente: puoi aggiungerne uno manualmente."
      );
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setAcroformDetecting(false);
    }
  }

  function addManualAcroformField() {
    if (!activePage) return;
    const newField: AcroFormField = {
      fieldType: "text",
      page: activeIndex + 1,
      bbox: [0.14, 0.2, 0.54, 0.24],
      label: `Campo ${(activePage.formFields?.length || 0) + 1}`,
      confidence: 1.0,
      required: false,
      normalized: true,
      source: "heuristic",
    };
    const nextIdx = activePage.formFields?.length || 0;
    updatePageFormFields(activePage.uid, prev => [...prev, newField]);
    setSelectedFieldIdx(nextIdx);
  }

  function updateSelectedFormField(patch: Partial<AcroFormField>) {
    if (!activePage || selectedFieldIdx === null) return;
    updatePageFormFields(
      activePage.uid,
      prev => prev.map((f, i) => (i === selectedFieldIdx ? {...f, ...patch} : f)),
      false
    );
  }

  function removeFormField(idx: number) {
    if (!activePage) return;
    updatePageFormFields(activePage.uid, prev => prev.filter((_, i) => i !== idx));
    if (selectedFieldIdx === idx) setSelectedFieldIdx(null);
    else if (selectedFieldIdx !== null && selectedFieldIdx > idx) setSelectedFieldIdx(selectedFieldIdx - 1);
  }

  function startFieldDrag(fieldIdx: number, field: AcroFormField, event: React.PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    if ((event.target as HTMLElement).closest("button")) return;
    event.stopPropagation();
    setSelectedFieldIdx(fieldIdx);
    fieldDragRef.current = {
      fieldIdx,
      startClientX: event.clientX,
      startClientY: event.clientY,
      origBbox: field.bbox,
    };
    (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
  }

  function moveFieldDrag(event: React.PointerEvent<HTMLDivElement>) {
    const drag = fieldDragRef.current;
    if (!drag || !activePage || !overlayRef.current) return;
    const rect = overlayRef.current.getBoundingClientRect();
    const dx = (event.clientX - drag.startClientX) / Math.max(rect.width, 1);
    const dy = (event.clientY - drag.startClientY) / Math.max(rect.height, 1);
    const [ox0, oy0, ox1, oy1] = drag.origBbox;
    const w = ox1 - ox0;
    const h = oy1 - oy0;
    const nx0 = clamp(ox0 + dx, 0, Math.max(0, 1 - w));
    const ny0 = clamp(oy0 + dy, 0, Math.max(0, 1 - h));
    const nextBox: [number, number, number, number] = [nx0, ny0, clamp(nx0 + w, 0, 1), clamp(ny0 + h, 0, 1)];
    setPages(prev =>
      prev.map(p =>
        p.uid !== activePage.uid
          ? p
          : {
              ...p,
              formFields: (p.formFields || []).map((f, i) =>
                i === drag.fieldIdx ? {...f, bbox: nextBox} : f
              ),
            }
      )
    );
  }

  function endFieldDrag() {
    fieldDragRef.current = null;
  }

  async function saveDownloadedBlob(blob: Blob, outName: string) {
    const desktopBridge = (window as any).pdfSuiteDesktop;
    if (desktopBridge?.saveFile) {
      const base64 = await blobToBase64(blob);
      const res = await desktopBridge.saveFile({
        defaultPath: outName,
        dataBase64: base64,
      });
      if (!res?.cancelled) {
        setNotice(`File salvato: ${res?.path || outName}`);
      } else {
        setNotice("Salvataggio annullato.");
      }
    } else {
      downloadBlob(blob, outName);
      setNotice(`Esportazione completata: ${outName}`);
    }
  }

  async function handleExportAcroform() {
    if (pages.length === 0 || uploading || exporting) return;
    setExporting(true);
    setError("");
    setNotice("Generazione PDF editabile AcroForm in corso…");
    try {
      const payload = {
        pages: pages.map((p, idx) => ({
          docId: p.docId,
          sourcePage: p.sourcePage,
          annotations: p.annotations,
          formFields: (p.formFields || []).map(f => ({...f, page: idx + 1})),
        })),
        outputName: `${sanitizeStem(outputName)}_Editabile`,
      };
      const resp = await fetch("/api/edit-pdf/acroform/export", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({error: "Esportazione AcroForm non riuscita"}));
        throw new Error(errBody.error || "Esportazione AcroForm non riuscita");
      }
      const blob = await resp.blob();
      const outName = filenameFromDisposition(
        resp.headers.get("Content-Disposition"),
        `${sanitizeStem(outputName)}_Editabile.pdf`
      );
      await saveDownloadedBlob(blob, outName);
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  function applyPagopaRanges() {
    if (pagopaNotices.length === 0) return;
    const nextRanges: EditPdfSplitRange[] = pagopaNotices.map((n, idx) => ({
      id: makeId("rng"),
      name: sanitizeStem(n.stem || n.filename || n.cognome || `Avviso_${idx + 1}`),
      spec: String(n.page),
    }));
    setRanges(nextRanges);
    setExportMode("split_ranges");
    setNotice(`Applicata suddivisione PagoPA in ${nextRanges.length} avvisi negli intervalli di esportazione.`);
  }

  async function handlePagopaExport() {
    if (pages.length === 0 || pagopaNotices.length === 0 || uploading || exporting) return;
    setExporting(true);
    setError("");
    setNotice("Esportazione singoli avvisi PagoPA in corso…");
    try {
      const resp = await fetch("/api/edit-pdf/pagopa/export", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          pages: pages.map(p => ({
            docId: p.docId,
            sourcePage: p.sourcePage,
            annotations: p.annotations,
          })),
          notices: pagopaNotices,
          outputName: `${sanitizeStem(outputName)}_PagoPA`,
          pdfa: asPdfa,
          includeCsv: true,
        }),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({error: "Esportazione PagoPA non riuscita"}));
        throw new Error(errBody.error || "Esportazione PagoPA non riuscita");
      }
      const blob = await resp.blob();
      const outName = filenameFromDisposition(
        resp.headers.get("Content-Disposition"),
        `${sanitizeStem(outputName)}_PagoPA${asPdfa ? "_PDF-A-2b" : ""}.zip`
      );
      await saveDownloadedBlob(blob, outName);
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  function updatePagopaNotice(pageNo: number, patch: Partial<EditPdfPagopaNotice>) {
    setPagopaNotices(prev =>
      prev.map(item => (item.page === pageNo ? {...item, ...patch} : item))
    );
  }

  const rangeValidations = React.useMemo(
    () => ranges.map(r => ({...r, parsed: parseClientPageRange(r.spec, pages.length)})),
    [ranges, pages.length]
  );
  const allRangesValid =
    exportMode !== "split_ranges" ||
    (rangeValidations.length > 0 && rangeValidations.every(r => r.parsed.error === "" && r.name.trim().length > 0));

  function applySplitByDocumentPreset() {
    if (pages.length === 0) return;
    const nextRanges: EditPdfSplitRange[] = [];
    let idx = 0;
    let partNo = 1;
    while (idx < pages.length) {
      const currentDocId = pages[idx].docId;
      const start = idx + 1;
      while (idx + 1 < pages.length && pages[idx + 1].docId === currentDocId) {
        idx += 1;
      }
      const end = idx + 1;
      nextRanges.push({
        id: makeId("rng"),
        name: sanitizeStem(pages[idx].docName) || `Documento_${partNo}`,
        spec: start === end ? String(start) : `${start}-${end}`,
      });
      partNo += 1;
      idx += 1;
    }
    setRanges(nextRanges);
    setExportMode("split_ranges");
  }

  async function handleExport() {
    if (pages.length === 0 || uploading || exporting) return;
    if (exportMode === "split_ranges" && !allRangesValid) {
      setError("Controlla gli intervalli di pagine e i nomi file prima di esportare.");
      return;
    }
    setExporting(true);
    setError("");
    setNotice(asPdfa ? "Esportazione e conversione in PDF/A-2b in corso…" : "Generazione del file in corso…");
    try {
      const payload = {
        pages: pages.map(p => ({
          docId: p.docId,
          sourcePage: p.sourcePage,
          annotations: p.annotations,
        })),
        mode: exportMode,
        outputName: sanitizeStem(outputName),
        ranges:
          exportMode === "split_ranges"
            ? ranges.map(r => ({name: r.name, spec: r.spec}))
            : undefined,
        pdfa: asPdfa,
      };
      const resp = await fetch("/api/edit-pdf/export", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({error: "Esportazione non riuscita"}));
        throw new Error(errBody.error || "Esportazione non riuscita");
      }
      const blob = await resp.blob();
      const defaultName =
        exportMode === "split_pages" || (exportMode === "split_ranges" && ranges.length > 1)
          ? `${sanitizeStem(outputName)}_pagine.zip`
          : `${sanitizeStem(outputName)}${asPdfa ? "_PDF-A-2b" : ""}.pdf`;
      const outName = filenameFromDisposition(resp.headers.get("Content-Disposition"), defaultName);
      const desktopBridge = (window as any).pdfSuiteDesktop;
      if (desktopBridge?.saveFile) {
        const base64 = await blobToBase64(blob);
        const res = await desktopBridge.saveFile({
          defaultPath: outName,
          dataBase64: base64,
        });
        if (!res?.cancelled) {
          setNotice(`File salvato: ${res?.path || outName}`);
        } else {
          setNotice("Salvataggio annullato.");
        }
      } else {
        downloadBlob(blob, outName);
        setNotice(`Esportazione completata: ${outName}`);
      }
    } catch (err) {
      setNotice("");
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  const pageAspect = activePage ? activePage.width / Math.max(activePage.height, 1) : 595 / 842;
  const fittedWidth =
    viewportSize.width > 0 && viewportSize.height > 0
      ? Math.max(240, Math.floor(Math.min(viewportSize.width, viewportSize.height * pageAspect)))
      : 0;
  const canvasWidthCss = fitPage
    ? fittedWidth
      ? `${fittedWidth}px`
      : "100%"
    : `${Math.round(zoom * 100)}%`;

  return (
    <div className="editpdf-page">
      <div className="editpdf-head">
        <div>
          <div className="eyebrow">STRUMENTI PDF / EDITOR UNIFICATO</div>
          <h1>Edit PDF</h1>
          <p>
            Carica uno o più file PDF, <code>.p7m</code> o <code>.docx</code>, riordina o combina le pagine trascinando le miniature,
            trasforma moduli in PDF editabili AcroForm, suddividi automaticamente gli avvisi PagoPA ed esporta anche in PDF/A-2b.
          </p>
        </div>
        <div className="editpdf-head-actions">
          {pages.length > 0 && (
            <button
              type="button"
              className="btn light"
              disabled={uploading || exporting}
              onClick={() => inputRef.current?.click()}
            >
              + Aggiungi PDF / .p7m / .docx
            </button>
          )}
          <button type="button" className="btn light" onClick={onBack}>
            {backLabel}
          </button>
        </div>
      </div>

      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".pdf,.p7m,.docx,application/pdf,application/pkcs7-mime,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        className="tool-hidden"
        aria-label="Carica uno o più file PDF, .p7m o .docx"
        onChange={e => void uploadFiles(Array.from(e.target.files || []))}
      />

      {pages.length === 0 ? (
        <section
          className={`editpdf-dropzone ${fileDropActive ? "drag-active" : ""}`}
          onDragOver={e => {
            e.preventDefault();
            if (!fileDropActive) setFileDropActive(true);
          }}
          onDragLeave={() => setFileDropActive(false)}
          onDrop={e => {
            e.preventDefault();
            setFileDropActive(false);
            void uploadFiles(Array.from(e.dataTransfer.files || []));
          }}
        >
          <div className="editpdf-drop-badge">PDF</div>
          <h2>{uploading ? "Caricamento e sbustamento in corso…" : "Trascina qui PDF, .p7m o .docx"}</h2>
          <p>
            I file firmati <code>.pdf.p7m</code> / <code>.p7m</code> vengono sbustati in memoria e i file <code>.docx</code>
            vengono convertiti tramite Word per mostrare subito miniature, anteprime, moduli AcroForm e avvisi PagoPA.
          </p>
          <button
            type="button"
            className="btn primary"
            disabled={uploading}
            onClick={() => inputRef.current?.click()}
          >
            {uploading ? "Elaborazione…" : "Seleziona file PDF, .p7m o .docx"}
          </button>
          <small>Selezione multipla supportata · Max 80 MB per file · Elaborazione 100% locale</small>
        </section>
      ) : (
        <>
          <div className="editpdf-docbar">
            <div className="editpdf-doc-chips" aria-label="Documenti caricati">
              {docs.map(doc => {
                const colorIdx = docColorMap.get(doc.docId) ?? 0;
                return (
                  <div key={doc.docId} className="editpdf-doc-chip" title={doc.originalFilename || doc.filename}>
                    <span className="editpdf-doc-dot" style={{background: DOC_COLORS[colorIdx]}}/>
                    <strong>{doc.filename}</strong>
                    <span>({doc.pages} pag.)</span>
                    {doc.extractedFromP7m && <span className="editpdf-p7m-pill">.p7m sbustato</span>}
                    {doc.convertedFromDocx && <span className="editpdf-docx-pill">.docx → PDF</span>}
                    {doc.isScanned && <span className="editpdf-ocr-pill">OCR</span>}
                    <button
                      type="button"
                      className="editpdf-doc-remove"
                      title={`Rimuovi ${doc.filename}`}
                      aria-label={`Rimuovi documento ${doc.filename}`}
                      onClick={() => void removeDocumentFromSession(doc.docId)}
                    >
                      ×
                    </button>
                  </div>
                );
              })}
            </div>
            <div className="editpdf-docbar-actions">
              <button
                type="button"
                className="btn small light"
                disabled={undoStack.length === 0 || exporting}
                onClick={handleUndo}
              >
                ↶ Annulla
              </button>
              <button
                type="button"
                className="btn small light"
                disabled={redoStack.length === 0 || exporting}
                onClick={handleRedo}
              >
                ↷ Ripristina
              </button>
              <button
                type="button"
                className="btn small light"
                disabled={uploading || exporting}
                onClick={() => void resetWorkspace()}
              >
                Svuota tutto
              </button>
            </div>
          </div>

          {anySignature && (
            <div className="tool-warning" role="alert">
              Almeno un file caricato contiene firma digitale o busta <code>.p7m</code>: la modifica o suddivisione crea un nuovo PDF non firmato, mentre i file originali restano intatti.
            </div>
          )}

          {pagopaResult?.isPagopaDocument && !pagopaBannerDismissed && (
            <div className="editpdf-pagopa-banner" role="region" aria-label="Avvisi PagoPA rilevati">
              <div className="editpdf-pagopa-banner-text">
                <strong>Avvisi PagoPA rilevati</strong>
                <span>
                  {pagopaResult.recognizedCount} di {pagopaResult.totalPages} pagine riconosciute
                  {" · "}
                  {pagopaResult.regexCount} Regex
                  {pagopaResult.aiFallbackCount > 0 ? ` · ${pagopaResult.aiFallbackCount} Fallback AI` : ""}
                </span>
              </div>
              <div className="editpdf-pagopa-banner-actions">
                <button
                  type="button"
                  className="btn small primary"
                  disabled={exporting || pagopaNotices.length === 0}
                  onClick={applyPagopaRanges}
                >
                  Applica suddivisione
                </button>
                <button
                  type="button"
                  className="btn small light"
                  disabled={exporting || pagopaNotices.length === 0}
                  onClick={() => void handlePagopaExport()}
                >
                  Esporta ZIP PagoPA
                </button>
                <button
                  type="button"
                  className="editpdf-doc-remove"
                  aria-label="Chiudi avviso PagoPA"
                  onClick={() => setPagopaBannerDismissed(true)}
                >
                  ×
                </button>
              </div>
            </div>
          )}

          <div className="editpdf-workspace">
            <aside
              className={`editpdf-rail ${fileDropActive ? "file-drop-over" : ""}`}
              aria-label="Miniature pagine"
              onDragOver={e => {
                if (e.dataTransfer.types.includes("Files")) {
                  e.preventDefault();
                  if (!fileDropActive) setFileDropActive(true);
                }
              }}
              onDragLeave={() => setFileDropActive(false)}
              onDrop={e => {
                if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                  e.preventDefault();
                  setFileDropActive(false);
                  void uploadFiles(Array.from(e.dataTransfer.files));
                }
              }}
            >
              <div className="editpdf-rail-head">
                <div className="editpdf-rail-title">
                  <strong>Miniature ({pages.length})</strong>
                  <span>{selectedUids.length} selezionate</span>
                </div>
                <div className="editpdf-rail-tools">
                  <button
                    type="button"
                    className="editpdf-mini-btn"
                    onClick={() => setSelectedUids(pages.map(p => p.uid))}
                  >
                    Tutte
                  </button>
                  <button
                    type="button"
                    className="editpdf-mini-btn"
                    disabled={selectedUids.length === 0}
                    onClick={() => setSelectedUids([])}
                  >
                    Nessuna
                  </button>
                  <button
                    type="button"
                    className="editpdf-mini-btn"
                    disabled={pages.length < 2}
                    onClick={() => moveSelectedStep(-1)}
                    title="Sposta su"
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    className="editpdf-mini-btn"
                    disabled={pages.length < 2}
                    onClick={() => moveSelectedStep(1)}
                    title="Sposta giù"
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="editpdf-mini-btn danger"
                    disabled={selectedUids.length === 0}
                    onClick={() => deletePagesByUids(new Set(selectedUids))}
                    title="Elimina pagine selezionate"
                  >
                    Elimina ({selectedUids.length})
                  </button>
                </div>
              </div>

              <div className="editpdf-thumb-list">
                {pages.map((pg, idx) => {
                  const isActive = activePage?.uid === pg.uid;
                  const isSelected = selectedSet.has(pg.uid);
                  const dropCls =
                    dropTarget?.uid === pg.uid
                      ? dropTarget.pos === "before"
                        ? "drop-before"
                        : "drop-after"
                      : "";
                  const color = DOC_COLORS[pg.colorIndex % DOC_COLORS.length];
                  return (
                    <div
                      key={pg.uid}
                      draggable
                      className={`editpdf-thumb-card ${isActive ? "active" : ""} ${isSelected ? "selected" : ""} ${dropCls}`}
                      onClick={e => handleThumbClick(pg.uid, e)}
                      onDragStart={e => handleThumbDragStart(pg.uid, e)}
                      onDragOver={e => handleThumbDragOver(pg.uid, e)}
                      onDrop={e => handleThumbDrop(pg.uid, e)}
                      onDragEnd={() => {
                        setDraggedPageUids([]);
                        setDropTarget(null);
                      }}
                    >
                      <div className="editpdf-thumb-top">
                        <label
                          className="editpdf-thumb-check"
                          onClick={e => e.stopPropagation()}
                        >
                          <input
                            type="checkbox"
                            aria-label={`Seleziona pagina ${idx + 1}`}
                            checked={isSelected}
                            onChange={() => toggleThumbCheckbox(pg.uid)}
                          />
                          <span>Pag. {idx + 1}</span>
                        </label>
                        <button
                          type="button"
                          className="editpdf-thumb-del"
                          aria-label={`Elimina pagina ${idx + 1}`}
                          title="Elimina pagina"
                          onClick={e => {
                            e.stopPropagation();
                            deletePagesByUids(new Set([pg.uid]));
                          }}
                        >
                          ×
                        </button>
                      </div>
                      <div className="editpdf-thumb-frame" style={{borderLeftColor: color}}>
                        <img
                          loading="lazy"
                          src={`/api/edit-pdf/doc/${pg.docId}/page/${pg.sourcePage}?thumb=1`}
                          alt={`Miniatura pagina ${idx + 1}`}
                        />
                        {pg.annotations.length > 0 && (
                          <span className="editpdf-thumb-ann-badge" title="Annotazioni testo">
                            T {pg.annotations.length}
                          </span>
                        )}
                      </div>
                      <div className="editpdf-thumb-meta">
                        <span title={pg.docName}>{pg.docName}</span>
                        <b>#{pg.sourcePage}</b>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="editpdf-rail-foot">
                Trascina le miniature per riordinare o rilascia qui altri file PDF / .p7m.
              </div>
            </aside>

            <section className="editpdf-stage-card" aria-label="Anteprima e annotazioni">
              <div className="editpdf-stage-toolbar">
                <div className="editpdf-mode-group">
                  <button
                    type="button"
                    className={`editpdf-mode-btn ${toolMode === "view" ? "active" : ""}`}
                    onClick={() => setToolMode("view")}
                  >
                    Seleziona / Sposta
                  </button>
                  <button
                    type="button"
                    className={`editpdf-mode-btn ${toolMode === "annotate" ? "active" : ""}`}
                    onClick={() => setToolMode("annotate")}
                  >
                    ✎ Scrivi testo
                  </button>
                </div>

                <div className="editpdf-stage-nav">
                  <button
                    type="button"
                    className="btn small light"
                    disabled={activeIndex <= 0}
                    onClick={() => setActivePageUid(pages[activeIndex - 1].uid)}
                  >
                    ←
                  </button>
                  <span>
                    Pagina {activeIndex + 1} di {pages.length}
                  </span>
                  <button
                    type="button"
                    className="btn small light"
                    disabled={activeIndex >= pages.length - 1}
                    onClick={() => setActivePageUid(pages[activeIndex + 1].uid)}
                  >
                    →
                  </button>
                </div>

                <div className="tool-zoom">
                  <button
                    type="button"
                    aria-label="Riduci zoom"
                    onClick={() => {
                      setFitPage(false);
                      setZoom(z => Math.max(0.5, +(z - 0.2).toFixed(2)));
                    }}
                  >
                    −
                  </button>
                  <span className="tool-zoom-value">
                    {fitPage ? "Adatta" : `${Math.round(zoom * 100)}%`}
                  </span>
                  <button
                    type="button"
                    aria-label="Aumenta zoom"
                    onClick={() => {
                      setFitPage(false);
                      setZoom(z => Math.min(2.6, +(z + 0.2).toFixed(2)));
                    }}
                  >
                    +
                  </button>
                  <button
                    type="button"
                    className="tool-zoom-fit"
                    onClick={() => setFitPage(true)}
                  >
                    Adatta
                  </button>
                </div>
              </div>

              <div ref={viewportRef} className="editpdf-viewport">
                {activePage && (
                  <div className="editpdf-canvas-wrap" style={{width: canvasWidthCss}}>
                    <img
                      draggable={false}
                      src={`/api/edit-pdf/doc/${activePage.docId}/page/${activePage.sourcePage}`}
                      alt={`Anteprima pagina ${activeIndex + 1} (${activePage.docName})`}
                    />
                    <div
                      ref={overlayRef}
                      className={`editpdf-overlay ${toolMode === "annotate" ? "annotate-cursor" : ""}`}
                      aria-label="Area di annotazione pagina"
                      onClick={handleOverlayClick}
                    >
                      {activePage.annotations.map(ann => {
                        const isSel = selectedAnnId === ann.id;
                        const isEditing = editingAnnId === ann.id;
                        const pxFont = Math.max(
                          9,
                          (ann.fontSize * stageWidth) / Math.max(activePage.width, 1)
                        );
                        return (
                          <div
                            key={ann.id}
                            className={`editpdf-ann-box ${isSel ? "selected" : ""}`}
                            style={{
                              left: `${ann.x * 100}%`,
                              top: `${ann.y * 100}%`,
                              width: `${ann.width * 100}%`,
                              minHeight: `${ann.height * 100}%`,
                              fontSize: `${pxFont}px`,
                              color: ann.color,
                              fontWeight: ann.bold ? 700 : 400,
                              background: ann.background === "none" ? "rgba(255,255,255,0.22)" : ann.background,
                            }}
                            onPointerDown={e => startAnnDrag(ann, e)}
                            onPointerMove={moveAnnDrag}
                            onPointerUp={endAnnDrag}
                            onClick={e => {
                              e.stopPropagation();
                              setSelectedAnnId(ann.id);
                            }}
                            onDoubleClick={e => {
                              e.stopPropagation();
                              setSelectedAnnId(ann.id);
                              setEditingAnnId(ann.id);
                            }}
                          >
                            {isEditing ? (
                              <textarea
                                autoFocus
                                aria-label="Testo annotazione su pagina"
                                className="editpdf-ann-input"
                                value={ann.text}
                                onChange={e => updateSelectedAnn({text: e.target.value})}
                                onBlur={() => setEditingAnnId("")}
                              />
                            ) : (
                              <div className="editpdf-ann-text">{ann.text}</div>
                            )}
                            <button
                              type="button"
                              className="editpdf-ann-close"
                              aria-label="Rimuovi testo"
                              title="Rimuovi testo"
                              onClick={e => {
                                e.stopPropagation();
                                removeAnnotation(ann.id);
                              }}
                            >
                              ×
                            </button>
                          </div>
                        );
                      })}
                      {activeFormFields.map((fld, fIdx) => {
                        const [fx0, fy0, fx1, fy1] = fld.bbox;
                        const isSel = selectedFieldIdx === fIdx;
                        return (
                          <div
                            key={`fld_${fIdx}_${fld.label}`}
                            className={`editpdf-field-box ${isSel ? "selected" : ""} ${fld.source === "ai" ? "source-ai" : ""}`}
                            style={{
                              left: `${fx0 * 100}%`,
                              top: `${fy0 * 100}%`,
                              width: `${Math.max(2.5, (fx1 - fx0) * 100)}%`,
                              height: `${Math.max(2.0, (fy1 - fy0) * 100)}%`,
                            }}
                            title={`${fld.label} (${fld.fieldType})`}
                            onPointerDown={e => startFieldDrag(fIdx, fld, e)}
                            onPointerMove={moveFieldDrag}
                            onPointerUp={endFieldDrag}
                            onClick={e => {
                              e.stopPropagation();
                              setSelectedFieldIdx(fIdx);
                            }}
                          >
                            <span className="editpdf-field-tag">
                              {fld.fieldType === "checkbox" ? "☑" : fld.fieldType === "signature" ? "✍" : "▤"} {fld.label}
                            </span>
                            <button
                              type="button"
                              className="editpdf-ann-close"
                              aria-label={`Rimuovi campo ${fld.label}`}
                              title="Rimuovi campo"
                              onClick={e => {
                                e.stopPropagation();
                                removeFormField(fIdx);
                              }}
                            >
                              ×
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              <div className="editpdf-stage-caption">
                {toolMode === "annotate"
                  ? "Clicca in qualsiasi punto della pagina per inserire un riquadro di testo."
                  : "Trascina i riquadri di testo per spostarli · Doppio clic per modificare · Ctrl+Click / Shift+Click sulle miniature per selezione multipla."}
              </div>
            </section>

            <aside className="editpdf-sidebar" aria-label="Strumenti testo ed esportazione">
              <div className="editpdf-section">
                <div className="editpdf-section-head">
                  <h2>Testo su pagina {activeIndex + 1}</h2>
                  <button
                    type="button"
                    className="btn small light"
                    onClick={() => addAnnotationAt(0.12, 0.14)}
                  >
                    + Inserisci testo
                  </button>
                </div>

                {activePage && activePage.annotations.length > 0 && (
                  <div className="editpdf-ann-list">
                    {activePage.annotations.map((ann, i) => (
                      <div
                        key={ann.id}
                        className={`editpdf-ann-item ${selectedAnnId === ann.id ? "selected" : ""}`}
                        onClick={() => setSelectedAnnId(ann.id)}
                      >
                        <span>
                          {i + 1}. {ann.text.replace(/\s+/g, " ") || "(vuoto)"}
                        </span>
                        <button
                          type="button"
                          className="editpdf-thumb-del"
                          aria-label={`Elimina annotazione ${i + 1}`}
                          onClick={e => {
                            e.stopPropagation();
                            removeAnnotation(ann.id);
                          }}
                        >
                          ×
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {activeAnn ? (
                  <div className="editpdf-ann-editor">
                    <label>
                      Testo annotazione
                      <textarea
                        rows={2}
                        aria-label="Contenuto annotazione selezionata"
                        value={activeAnn.text}
                        onChange={e => updateSelectedAnn({text: e.target.value})}
                      />
                    </label>
                    <div className="editpdf-ann-controls">
                      <label style={{flexDirection: "row", alignItems: "center", gap: 6}}>
                        <span>Dimensione</span>
                        <input
                          type="number"
                          min={6}
                          max={72}
                          value={activeAnn.fontSize}
                          onChange={e =>
                            updateSelectedAnn({
                              fontSize: clamp(Number(e.target.value) || 12, 6, 72),
                            })
                          }
                          style={{width: 60}}
                        />
                        <span>pt</span>
                      </label>
                      <div className="editpdf-color-dots" aria-label="Colore testo">
                        {ANNOTATION_COLORS.map(c => (
                          <button
                            key={c.hex}
                            type="button"
                            className={`editpdf-color-dot ${activeAnn.color === c.hex ? "active" : ""}`}
                            style={{background: c.hex}}
                            title={c.label}
                            aria-label={`Colore ${c.label}`}
                            onClick={() => updateSelectedAnn({color: c.hex})}
                          />
                        ))}
                      </div>
                    </div>
                    <div className="editpdf-ann-controls">
                      <label style={{flexDirection: "row", alignItems: "center", gap: 6}}>
                        <input
                          type="checkbox"
                          checked={activeAnn.bold}
                          onChange={e => updateSelectedAnn({bold: e.target.checked})}
                        />
                        Grassetto
                      </label>
                      <label style={{flexDirection: "row", alignItems: "center", gap: 6}}>
                        <input
                          type="checkbox"
                          checked={activeAnn.background !== "none"}
                          onChange={e =>
                            updateSelectedAnn({
                              background: e.target.checked ? "#ffffff" : "none",
                            })
                          }
                        />
                        Sfondo bianco
                      </label>
                    </div>
                  </div>
                ) : (
                  <small style={{color: "#748b7e", fontSize: 11}}>
                    Usa «✎ Scrivi testo» o «+ Inserisci testo» per scrivere direttamente sulla pagina con anteprima immediata.
                  </small>
                )}
              </div>

              <div className="editpdf-section">
                <div className="editpdf-section-head">
                  <h2>Esportazione e Split</h2>
                </div>

                <div className="editpdf-export-tabs" role="radiogroup" aria-label="Modalità esportazione">
                  <button
                    type="button"
                    className={`editpdf-export-tab ${exportMode === "single" ? "active" : ""}`}
                    onClick={() => setExportMode("single")}
                  >
                    <strong>PDF unico (Unisci / Riordina)</strong>
                    <small>Esporta tutte le {pages.length} pagine in un solo documento</small>
                  </button>
                  <button
                    type="button"
                    className={`editpdf-export-tab ${exportMode === "split_pages" ? "active" : ""}`}
                    onClick={() => setExportMode("split_pages")}
                  >
                    <strong>Dividi: ogni pagina in file separati</strong>
                    <small>Genera un archivio ZIP con {pages.length} PDF singoli</small>
                  </button>
                  <button
                    type="button"
                    className={`editpdf-export-tab ${exportMode === "split_ranges" ? "active" : ""}`}
                    onClick={() => setExportMode("split_ranges")}
                  >
                    <strong>Dividi per intervalli personalizzati</strong>
                    <small>Estrai o suddividi in più file (es. 1-3, 4-7)</small>
                  </button>
                </div>

                {exportMode !== "split_ranges" ? (
                  <label className="editpdf-field">
                    {exportMode === "single" ? "Nome file PDF" : "Prefisso file nello ZIP"}
                    <input
                      type="text"
                      value={outputName}
                      onChange={e => setOutputName(e.target.value)}
                    />
                  </label>
                ) : (
                  <div className="editpdf-ranges">
                    <div className="editpdf-ann-controls">
                      <button
                        type="button"
                        className="editpdf-mini-btn"
                        onClick={() =>
                          setRanges(prev => [
                            ...prev,
                            {
                              id: makeId("rng"),
                              name: `Parte_${String(prev.length + 1).padStart(2, "0")}`,
                              spec: `1-${pages.length}`,
                            },
                          ])
                        }
                      >
                        + Aggiungi intervallo
                      </button>
                      {docs.length > 1 && (
                        <button
                          type="button"
                          className="editpdf-mini-btn"
                          onClick={applySplitByDocumentPreset}
                        >
                          1 file per documento
                        </button>
                      )}
                    </div>

                    {rangeValidations.map((rng, idx) => (
                      <div key={rng.id} className="editpdf-range-card">
                        <div className="editpdf-range-row">
                          <input
                            type="text"
                            aria-label={`Nome file intervallo ${idx + 1}`}
                            placeholder="Nome file"
                            value={rng.name}
                            onChange={e =>
                              setRanges(prev =>
                                prev.map(item =>
                                  item.id === rng.id ? {...item, name: e.target.value} : item
                                )
                              )
                            }
                          />
                          <input
                            type="text"
                            aria-label={`Pagine intervallo ${idx + 1}`}
                            placeholder="es. 1-3, 5"
                            value={rng.spec}
                            onChange={e =>
                              setRanges(prev =>
                                prev.map(item =>
                                  item.id === rng.id ? {...item, spec: e.target.value} : item
                                )
                              )
                            }
                          />
                          <button
                            type="button"
                            className="editpdf-thumb-del"
                            disabled={ranges.length <= 1}
                            aria-label={`Rimuovi intervallo ${idx + 1}`}
                            onClick={() =>
                              setRanges(prev => prev.filter(item => item.id !== rng.id))
                            }
                          >
                            ×
                          </button>
                        </div>
                        <span className={`editpdf-range-status ${rng.parsed.error ? "bad" : ""}`}>
                          {rng.parsed.error
                            ? rng.parsed.error
                            : `${rng.parsed.pages.length} ${rng.parsed.pages.length === 1 ? "pagina" : "pagine"} selezionate`}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <label className="tool-check" style={{paddingLeft: 0, paddingRight: 0}}>
                  <input
                    type="checkbox"
                    checked={asPdfa}
                    onChange={e => setAsPdfa(e.target.checked)}
                  />
                  <span>Converti anche in PDF/A-2b</span>
                </label>

                <button
                  type="button"
                  className="btn primary"
                  disabled={exporting || uploading || pages.length === 0 || !allRangesValid}
                  onClick={() => void handleExport()}
                >
                  {exporting
                    ? "Esportazione…"
                    : exportMode === "split_pages"
                      ? `Esporta ${pages.length} PDF in ZIP${asPdfa ? " (PDF/A)" : ""}`
                      : exportMode === "split_ranges"
                        ? ranges.length > 1
                          ? `Esporta ${ranges.length} file in ZIP${asPdfa ? " (PDF/A)" : ""}`
                          : `Esporta intervallo PDF${asPdfa ? "/A" : ""}`
                        : `Scarica PDF${asPdfa ? "/A-2b" : ""}`}
                </button>
              </div>

              <div className="editpdf-section" aria-label="PDF Editabile AcroForm">
                <div className="editpdf-section-head">
                  <h2>PDF Editabile (AcroForm)</h2>
                  <button
                    type="button"
                    className="btn small light"
                    disabled={uploading || exporting}
                    onClick={addManualAcroformField}
                  >
                    + Aggiungi campo
                  </button>
                </div>

                <div className="editpdf-ann-controls">
                  <button
                    type="button"
                    className="btn small light"
                    disabled={acroformDetecting || uploading || exporting || pages.length === 0}
                    onClick={() => void handleDetectAcroform()}
                  >
                    {acroformDetecting ? "Analisi…" : "Rileva campi modulo"}
                  </button>
                  <label style={{flexDirection: "row", alignItems: "center", gap: 6, fontSize: 11}}>
                    <input
                      type="checkbox"
                      checked={acroformAiFallback}
                      onChange={e => setAcroformAiFallback(e.target.checked)}
                    />
                    Fallback AI
                  </label>
                </div>

                {acroformStats && (
                  <div className="editpdf-stats-row">
                    <span className="editpdf-stat-pill">Totale: {totalAcroformFields}</span>
                    <span className="editpdf-stat-pill">Geometrici: {acroformStats.countsBySource.heuristic}</span>
                    {acroformStats.countsBySource.native > 0 && (
                      <span className="editpdf-stat-pill">Nativi: {acroformStats.countsBySource.native}</span>
                    )}
                    {acroformStats.countsBySource.ai > 0 && (
                      <span className="editpdf-stat-pill ai">AI: {acroformStats.countsBySource.ai}</span>
                    )}
                    {acroformStats.ocrPages.length > 0 && (
                      <span className="editpdf-stat-pill">OCR ONNX</span>
                    )}
                  </div>
                )}

                {activeFormFields.length > 0 && (
                  <div className="editpdf-ann-list">
                    {activeFormFields.map((fld, idx) => (
                      <div
                        key={`list_${idx}_${fld.label}`}
                        className={`editpdf-ann-item ${selectedFieldIdx === idx ? "selected" : ""}`}
                        onClick={() => setSelectedFieldIdx(idx)}
                      >
                        <span>
                          {fld.label} · <small>{fld.fieldType}</small>{" "}
                          {fld.source === "ai" && <em className="editpdf-src-badge ai">AI</em>}
                        </span>
                        <button
                          type="button"
                          className="editpdf-thumb-del"
                          aria-label={`Elimina campo ${fld.label}`}
                          onClick={e => {
                            e.stopPropagation();
                            removeFormField(idx);
                          }}
                        >
                          ×
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {activeFormField ? (
                  <div className="editpdf-ann-editor">
                    <label>
                      Etichetta campo AcroForm
                      <input
                        type="text"
                        aria-label="Etichetta campo AcroForm"
                        value={activeFormField.label}
                        onChange={e => updateSelectedFormField({label: e.target.value})}
                      />
                    </label>
                    <div className="editpdf-ann-controls">
                      <label style={{flex: 1}}>
                        Tipo campo
                        <select
                          aria-label="Tipo campo AcroForm"
                          value={activeFormField.fieldType}
                          onChange={e =>
                            updateSelectedFormField({fieldType: e.target.value as AcroFormFieldType})
                          }
                        >
                          {ACROFORM_TYPE_LABELS.map(opt => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label style={{flexDirection: "row", alignItems: "center", gap: 6, marginTop: 14}}>
                        <input
                          type="checkbox"
                          checked={Boolean(activeFormField.required)}
                          onChange={e => updateSelectedFormField({required: e.target.checked})}
                        />
                        Obbligatorio
                      </label>
                    </div>
                  </div>
                ) : (
                  <small style={{color: "#748b7e", fontSize: 11}}>
                    Rileva automaticamente caselle, <code>___</code>, checkbox <code>☐</code> e campi firma/data su PDF, <code>.p7m</code> o <code>.docx</code>.
                  </small>
                )}

                <button
                  type="button"
                  className="btn light"
                  disabled={exporting || uploading || totalAcroformFields === 0}
                  onClick={() => void handleExportAcroform()}
                >
                  Esporta PDF Editabile (AcroForm)
                </button>
              </div>

              <div className="editpdf-section" aria-label="Avvisi PagoPA">
                <div className="editpdf-section-head">
                  <h2>Avvisi PagoPA</h2>
                  <button
                    type="button"
                    className="btn small light"
                    disabled={pagopaDetecting || uploading || exporting || pages.length === 0}
                    onClick={() => void runPagopaDetect(pages, false)}
                  >
                    {pagopaDetecting ? "Scansione…" : "Rileva PagoPA"}
                  </button>
                </div>

                <label style={{display: "flex", alignItems: "center", gap: 6, fontSize: 11, color: "#415f51"}}>
                  <input
                    type="checkbox"
                    checked={pagopaAiFallback}
                    onChange={e => setPagopaAiFallback(e.target.checked)}
                  />
                  Fallback AI per layout non standard
                </label>

                {pagopaNotices.length > 0 ? (
                  <>
                    <div className="editpdf-pagopa-list">
                      {pagopaNotices.map(n => (
                        <div
                          key={`pagopa_${n.page}`}
                          className={`editpdf-pagopa-row ${activeIndex + 1 === n.page ? "active" : ""}`}
                          onClick={() => {
                            const pg = pages[n.page - 1];
                            if (pg) setActivePageUid(pg.uid);
                          }}
                        >
                          <div className="editpdf-pagopa-row-top">
                            <strong>Pag. {n.page}</strong>
                            <span className={`editpdf-src-badge ${n.source === "ai" ? "ai" : n.recognized ? "ok" : "warn"}`}>
                              {n.source === "ai"
                                ? "AI"
                                : n.source === "regex"
                                  ? "Regex"
                                  : n.source === "regex_relaxed"
                                    ? "Regex ~"
                                    : "Verifica"}
                            </span>
                            <span className={`editpdf-cf-pill ${n.cfCheck === "match" ? "ok" : "warn"}`}>
                              {n.cfCheck === "match" ? "CF OK" : "Verifica CF"}
                            </span>
                          </div>
                          <input
                            type="text"
                            aria-label={`Nome file avviso pagina ${n.page}`}
                            value={n.stem}
                            onClick={e => e.stopPropagation()}
                            onChange={e =>
                              updatePagopaNotice(n.page, {
                                stem: e.target.value,
                                filename: `${sanitizeStem(e.target.value)}.pdf`,
                              })
                            }
                          />
                          {n.destinatario && (
                            <small title={n.codiceFiscale}>{n.destinatario}</small>
                          )}
                        </div>
                      ))}
                    </div>
                    <div className="editpdf-ann-controls">
                      <button
                        type="button"
                        className="editpdf-mini-btn"
                        onClick={applyPagopaRanges}
                      >
                        Applica negli intervalli
                      </button>
                      <button
                        type="button"
                        className="btn small primary"
                        disabled={exporting || uploading}
                        onClick={() => void handlePagopaExport()}
                      >
                        Esporta avvisi PagoPA (ZIP + CSV)
                      </button>
                    </div>
                  </>
                ) : (
                  <small style={{color: "#748b7e", fontSize: 11}}>
                    Riconosce automaticamente gli avvisi PagoPA da PDF o <code>.p7m</code> e propone la suddivisione per destinatario.
                  </small>
                )}
              </div>
            </aside>
          </div>
        </>
      )}

      {(error || notice) && (
        <div
          className={`tool-message ${error ? "tool-error" : ""}`}
          role={error ? "alert" : "status"}
        >
          <span>{error || notice}</span>
          <button
            type="button"
            aria-label="Chiudi messaggio"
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
