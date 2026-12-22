import * as React from "react";
import {parentDirOf, saveBlobWithFeedback} from "./fileSave";
import type {CalendarDownloadableFile, CalendarExportsListResponse} from "./types";

export type CalendarDownloadCompletePayload = {
  summary: string;
  files: Array<{
    filename: string;
    path: string;
    folderPath?: string;
  }>;
};

function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${Math.max(1, Math.round(kb))} KB`;
  return `${(kb / 1024).toFixed(1)} MB`;
}

function formatIsoDateTimeIt(iso: string): string {
  if (!iso) return "—";
  const [dPart, tPart] = iso.split("T");
  const dParts = String(dPart || "").split("-");
  const d = dParts.length === 3 ? `${dParts[2]}/${dParts[1]}/${dParts[0]}` : dPart;
  const t = (tPart || "").slice(0, 5);
  return t ? `${d} ${t}` : d;
}

export function CalendarDownloadModal({
  open,
  onClose,
  onDownloadComplete,
}: {
  open: boolean;
  onClose: () => void;
  onDownloadComplete?: (payload: CalendarDownloadCompletePayload) => void;
}) {
  const [files, setFiles] = React.useState<CalendarDownloadableFile[]>([]);
  const [selectedIds, setSelectedIds] = React.useState<Record<string, boolean>>({});
  const [loading, setLoading] = React.useState(false);
  const [downloading, setDownloading] = React.useState(false);
  const [error, setError] = React.useState("");
  const [confirmation, setConfirmation] = React.useState("");
  const [expandedGroups, setExpandedGroups] = React.useState<Record<string, boolean>>({});
  const initializedExpansionRef = React.useRef(false);

  const loadFiles = React.useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/calendar/exports/list");
      const data = (await res.json().catch(() => ({}))) as CalendarExportsListResponse & {error?: string};
      if (!res.ok) {
        throw new Error(data.error || "Impossibile preparare l'elenco dei file esportabili.");
      }
      const nextFiles = Array.isArray(data.files) ? data.files : [];
      setFiles(nextFiles);
      setSelectedIds(prev => {
        const next: Record<string, boolean> = {};
        for (const f of nextFiles) {
          if (prev[f.id]) next[f.id] = true;
        }
        return next;
      });
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    if (!open) return;
    initializedExpansionRef.current = false;
    setExpandedGroups({});
    setSelectedIds({});
    setConfirmation("");
    setError("");
    void loadFiles();
  }, [open, loadFiles]);

  const groupedFiles = React.useMemo(() => {
    const groups = new Map<string, CalendarDownloadableFile[]>();
    for (const file of files) {
      const key = file.groupLabel || file.sourceLabel || "Export SharePoint";
      const list = groups.get(key) || [];
      list.push(file);
      groups.set(key, list);
    }
    return Array.from(groups.entries());
  }, [files]);

  React.useEffect(() => {
    if (!open || initializedExpansionRef.current || groupedFiles.length === 0) return;
    initializedExpansionRef.current = true;
    const defaultEntry =
      groupedFiles.find(([name]) => {
        const low = name.trim().toLowerCase();
        return low === "calendario generale (finestra 6 mesi)" || low.startsWith("calendario generale (finestra 6 mesi)");
      }) || groupedFiles[0];
    if (defaultEntry) {
      setExpandedGroups({[defaultEntry[0]]: true});
    }
  }, [open, groupedFiles]);

  const toggleGroupExpanded = React.useCallback((groupName: string) => {
    setExpandedGroups(prev => ({...prev, [groupName]: !prev[groupName]}));
  }, []);

  const toggleGroupSelection = React.useCallback((groupItems: CalendarDownloadableFile[], checked: boolean) => {
    setSelectedIds(prev => {
      const next = {...prev};
      for (const file of groupItems) {
        if (checked) {
          next[file.id] = true;
        } else {
          delete next[file.id];
        }
      }
      return next;
    });
  }, []);

  if (!open) return null;

  const selectedList = files.filter(f => Boolean(selectedIds[f.id]));
  const allSelected = files.length > 0 && selectedList.length === files.length;

  const toggleAll = (checked: boolean) => {
    const next: Record<string, boolean> = {};
    if (checked) {
      files.forEach(f => {
        next[f.id] = true;
      });
    }
    setSelectedIds(next);
  };

  const handleDownloadSelected = async () => {
    if (selectedList.length === 0 || downloading) return;
    setDownloading(true);
    setError("");
    setConfirmation("");
    try {
      const ids = selectedList.map(f => f.id);
      const desktopBridge = (window as any).pdfSuiteDesktop;

      if (desktopBridge?.selectFolder) {
        const picked = await desktopBridge.selectFolder({
          title: "Seleziona la cartella dove salvare i file del calendario",
        });
        if (picked?.cancelled || !picked?.path) {
          return;
        }
        const res = await fetch("/api/calendar/exports/save-to-folder", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({fileIds: ids, destinationDir: picked.path}),
        });
        const body = await res.json().catch(() => ({error: "Salvataggio non riuscito."}));
        if (!res.ok) {
          throw new Error(body.error || "Salvataggio non riuscito.");
        }
        const count = Number(body.savedCount || ids.length);
        const dest = String(body.destinationDir || picked.path);
        const savedEntries =
          Array.isArray(body.savedFiles) && body.savedFiles.length > 0
            ? body.savedFiles.map((f: any) => ({
                filename: String(f?.filename || ""),
                path: String(f?.path || ""),
                folderPath: dest,
              }))
            : selectedList.map(item => ({
                filename: item.filename,
                path: "",
                folderPath: dest,
              }));
        const msg =
          `Salvataggio completato: ${count} ${count === 1 ? "file salvato" : "file salvati"} in ${dest} ` +
          "(nessun file è stato aperto automaticamente).";
        setConfirmation(msg);
        onDownloadComplete?.({
          summary: `Download completato · ${count} file`,
          files: savedEntries,
        });
        return;
      }

      const showDirectoryPicker = (window as any).showDirectoryPicker;
      if (typeof showDirectoryPicker === "function") {
        try {
          const dirHandle = await showDirectoryPicker({mode: "readwrite"});
          const usedNames = new Set<string>();
          const savedEntries: Array<{filename: string; path: string; folderPath?: string}> = [];
          let savedCount = 0;
          for (const item of selectedList) {
            const res = await fetch(`/api/calendar/exports/file?id=${encodeURIComponent(item.id)}`);
            if (!res.ok) {
              const errBody = await res.json().catch(() => ({error: `Impossibile scaricare ${item.filename}`}));
              throw new Error(errBody.error || `Impossibile scaricare ${item.filename}`);
            }
            const blob = await res.blob();
            let targetName = item.filename;
            if (usedNames.has(targetName.toLowerCase())) {
              const dot = targetName.lastIndexOf(".");
              const stem = dot >= 0 ? targetName.slice(0, dot) : targetName;
              const ext = dot >= 0 ? targetName.slice(dot) : "";
              let idx = 2;
              while (usedNames.has(`${stem}_${idx}${ext}`.toLowerCase())) idx += 1;
              targetName = `${stem}_${idx}${ext}`;
            }
            usedNames.add(targetName.toLowerCase());
            const fileHandle = await dirHandle.getFileHandle(targetName, {create: true});
            const writable = await fileHandle.createWritable();
            await writable.write(blob);
            await writable.close();
            savedEntries.push({
              filename: targetName,
              path: "",
              folderPath: dirHandle.name || "",
            });
            savedCount += 1;
          }
          const msg =
            `Salvataggio completato: ${savedCount} ${savedCount === 1 ? "file salvato" : "file salvati"} nella cartella "${dirHandle.name || "scelta"}" ` +
            "(nessun file è stato aperto automaticamente).";
          setConfirmation(msg);
          onDownloadComplete?.({
            summary: `Download completato · ${savedCount} file`,
            files: savedEntries,
          });
          return;
        } catch (pickerErr: any) {
          if (pickerErr?.name === "AbortError") {
            return;
          }
        }
      }

      if (selectedList.length === 1) {
        const single = selectedList[0];
        const res = await fetch(`/api/calendar/exports/file?id=${encodeURIComponent(single.id)}`);
        if (!res.ok) {
          const errBody = await res.json().catch(() => ({error: "Download non riuscito."}));
          throw new Error(errBody.error || "Download non riuscito.");
        }
        const blob = await res.blob();
        const saveRes = await saveBlobWithFeedback(blob, single.filename, {
          title: "Salva file calendario",
        });
        if (saveRes.status === "cancelled") return;
        const msg = `${saveRes.notice} (nessun file è stato aperto automaticamente).`;
        setConfirmation(msg);
        onDownloadComplete?.({
          summary: "Download completato · 1 file",
          files: [
            {
              filename: single.filename,
              path: saveRes.path,
              folderPath: saveRes.path ? parentDirOf(saveRes.path) : "",
            },
          ],
        });
      } else {
        const res = await fetch("/api/calendar/exports/download-zip", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({fileIds: ids}),
        });
        if (!res.ok) {
          const errBody = await res.json().catch(() => ({error: "Download archivio non riuscito."}));
          throw new Error(errBody.error || "Download archivio non riuscito.");
        }
        const blob = await res.blob();
        const saveRes = await saveBlobWithFeedback(blob, "Calendari_SharePoint.zip", {
          title: "Salva archivio calendari",
        });
        if (saveRes.status === "cancelled") return;
        const msg = `${saveRes.notice} (${selectedList.length} file · nessun file è stato aperto automaticamente).`;
        setConfirmation(msg);
        onDownloadComplete?.({
          summary: `Download completato · ${selectedList.length} file`,
          files: [
            {
              filename: "Calendari_SharePoint.zip",
              path: saveRes.path,
              folderPath: saveRes.path ? parentDirOf(saveRes.path) : "",
            },
          ],
        });
      }
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="dialogBackdrop" onMouseDown={e => {if (e.target === e.currentTarget) onClose();}}>
      <div className="dialog calModal calDownloadModal" role="dialog" aria-modal="true" aria-labelledby="calDownloadDialogTitle">
        <div className="calDownloadHeader">
            <div className="dialogTop">
              <div>
                <div className="eyebrow">ESPORTAZIONI ON-DEMAND</div>
                <h2 id="calDownloadDialogTitle">Scarica calendario</h2>
              </div>
              <button type="button" className="squareBtn" onClick={onClose} aria-label="Chiudi finestra">✕</button>
            </div>

            <p className="calDownloadDesc">
              Seleziona uno o più file da generare al momento a partire dagli eventi aggiornati del calendario (calendario generale, report sale Centro Sociale / Sala Provveditori e sottocartelle annuali) e salvali in una cartella locale a tua scelta, senza scriverli su SharePoint. I file non verranno aperti automaticamente al termine del salvataggio.
            </p>

          {error && (
            <div className="calBanner error" role="alert">
              <span>{error}</span>
            </div>
          )}
          {confirmation && (
            <div className="calBanner ok" role="status">
              <span>✓ {confirmation}</span>
            </div>
          )}

          <div className="calDownloadTopBar">
            <label className="calSelectAllLabel">
              <input
                type="checkbox"
                checked={allSelected}
                disabled={loading || files.length === 0}
                aria-label="Seleziona tutto"
                onChange={e => toggleAll(e.target.checked)}
              />
              <span>Seleziona tutto</span>
            </label>
            <span className="calListSelCount">
              <strong>{selectedList.length}</strong> {selectedList.length === 1 ? "selezionato" : "selezionati"} su {files.length}
            </span>
            <button
              type="button"
              className="btn plain small"
              disabled={loading || downloading}
              onClick={() => void loadFiles()}
            >
              ↻ Aggiorna elenco
            </button>
          </div>
        </div>

        <div className="calDownloadBody">
          {loading && files.length === 0 ? (
            <div className="calEmptyList">
              <p>Preparazione dell&apos;elenco dei file esportabili…</p>
            </div>
          ) : files.length === 0 ? (
            <div className="calEmptyList">
              <strong>Nessun file di esportazione disponibile</strong>
              <p>Configura una cartella SharePoint valida e verifica che il calendario sia raggiungibile.</p>
            </div>
          ) : (
            groupedFiles.map(([groupName, groupItems]) => {
              const isExpanded = Boolean(expandedGroups[groupName]);
              const groupSelectedCount = groupItems.filter(f => Boolean(selectedIds[f.id])).length;
              const allGroupSelected = groupItems.length > 0 && groupSelectedCount === groupItems.length;
              const someGroupSelected = groupSelectedCount > 0 && !allGroupSelected;

              return (
                <section key={groupName} className="calDownloadGroupBox" aria-label={groupName}>
                  <div className={`calDownloadGroupTitle ${isExpanded ? "expanded" : "collapsed"}`}>
                    <label className="calDownloadGroupCheck" title={`Seleziona tutti i file in ${groupName}`}>
                      <input
                        type="checkbox"
                        checked={allGroupSelected}
                        ref={el => {
                          if (el) el.indeterminate = someGroupSelected;
                        }}
                        aria-label={`Seleziona gruppo ${groupName}`}
                        onChange={e => toggleGroupSelection(groupItems, e.target.checked)}
                      />
                    </label>
                    <button
                      type="button"
                      className="calDownloadGroupToggle"
                      aria-expanded={isExpanded}
                      onClick={() => toggleGroupExpanded(groupName)}
                    >
                      <span className="calDownloadChevron" aria-hidden="true">{isExpanded ? "▼" : "▶"}</span>
                      <span className="calDownloadGroupName">{groupName}</span>
                      <small className="calDownloadGroupCount">
                        {groupSelectedCount > 0 ? `${groupSelectedCount}/` : ""}
                        {groupItems.length} file
                      </small>
                    </button>
                  </div>
                  {isExpanded && (
                    <div className="calDownloadFileList">
                      {groupItems.map(file => {
                        const checked = Boolean(selectedIds[file.id]);
                        return (
                          <label key={file.id} className={`calDownloadRow ${checked ? "selected" : ""}`}>
                            <input
                              type="checkbox"
                              checked={checked}
                              aria-label={`Seleziona ${file.relativePath || file.filename}`}
                              onChange={e => {
                                const nextChecked = e.target.checked;
                                setSelectedIds(prev => ({...prev, [file.id]: nextChecked}));
                              }}
                            />
                            <span className={`calDownloadExt ext-${file.ext.toLowerCase()}`}>{file.ext.toUpperCase()}</span>
                            <div className="calDownloadFileInfo">
                              <strong>{file.filename}</strong>
                              <small>
                                {file.relativePath !== file.filename ? `${file.relativePath} · ` : ""}
                                {file.sourceLabel}
                              </small>
                            </div>
                            <span className="calDownloadMeta">
                              {file.size > 0
                                ? `${formatFileSize(file.size)} · ${formatIsoDateTimeIt(file.updatedAt)}`
                                : `Su richiesta · ${formatIsoDateTimeIt(file.updatedAt)}`}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                </section>
              );
            })
          )}
        </div>

        <div className="dialogActions calModalActions calDownloadFooter">
          <button type="button" className="btn light" onClick={onClose}>Chiudi</button>
          <button
            type="button"
            className="btn primary"
            disabled={downloading || loading || selectedList.length === 0}
            onClick={() => void handleDownloadSelected()}
          >
            {downloading
              ? "Generazione e salvataggio…"
              : `↓ Scarica selezionati (${selectedList.length})`}
          </button>
        </div>
      </div>
    </div>
  );
}
