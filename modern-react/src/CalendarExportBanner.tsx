import * as React from "react";
import {parentDirOf} from "./fileSave";

export type CalendarExportedFile = {
  id: string;
  filename: string;
  path: string;
  folderPath?: string;
  savedAt: number;
};

/** Abbrevia un percorso lungo mantenendo prefisso radice e segmenti finali. */
export function abbreviatePath(rawPath: string, maxLen = 58): string {
  const trimmed = String(rawPath || "").trim();
  if (!trimmed) return "";
  if (trimmed.length <= maxLen) return trimmed;

  const sep = trimmed.includes("\\") ? "\\" : "/";
  const parts = trimmed.split(/[\\/]+/).filter(Boolean);
  if (parts.length <= 2) return trimmed;

  const hasUncPrefix = trimmed.startsWith("\\\\");
  const hasUnixRoot = !hasUncPrefix && trimmed.startsWith("/");
  const prefix = hasUncPrefix
    ? `\\\\${parts[0]}`
    : hasUnixRoot
      ? `/${parts[0]}`
      : parts[0];

  const startIdx = 1;
  const tailParts = parts.slice(startIdx);
  if (tailParts.length >= 2) {
    const twoSegs = `${prefix}${sep}…${sep}${tailParts.slice(-2).join(sep)}`;
    if (twoSegs.length <= maxLen) return twoSegs;
  }
  return `${prefix}${sep}…${sep}${parts[parts.length - 1]}`;
}

export function CalendarExportBanner({
  summary,
  files,
  onClose,
}: {
  summary: string;
  files: CalendarExportedFile[];
  onClose: () => void;
}) {
  const [expanded, setExpanded] = React.useState(false);

  React.useEffect(() => {
    if (files.length <= 3) {
      setExpanded(false);
    }
  }, [files.length]);

  if (!summary && files.length === 0) return null;

  const visibleFiles = expanded ? files : files.slice(0, 3);
  const desktop = (window as any).pdfSuiteDesktop;

  return (
    <div
      className={`calBanner ok${files.length > 0 ? " calBannerUnified" : ""}`}
      role="status"
    >
      <div className="calBannerHeader">
        <span className="calBannerSummary">{summary}</span>
        <button type="button" className="btn plain small" onClick={onClose}>
          Chiudi
        </button>
      </div>

      {files.length > 0 && (
        <div className="calBannerFiles">
          {visibleFiles.map(file => {
            const fullPath = file.path || file.folderPath || "";
            const dirDisplay = file.path
              ? parentDirOf(file.path) || file.folderPath || ""
              : file.folderPath || "";
            const revealTarget = file.path || file.folderPath || "";
            const fallbackDir =
              file.folderPath || (file.path ? parentDirOf(file.path) : "");
            const canReveal = Boolean(
              (desktop?.showItemInFolder && revealTarget) ||
                (desktop?.openFolder && fallbackDir)
            );

            return (
              <div key={file.id} className="calBannerFileRow">
                <div className="calBannerFileMeta">
                  <strong className="calBannerFileName">{file.filename}</strong>
                  {dirDisplay && (
                    <code
                      className="calBannerFilePath"
                      title={fullPath || dirDisplay}
                    >
                      {abbreviatePath(dirDisplay)}
                    </code>
                  )}
                </div>
                {canReveal && (
                  <button
                    type="button"
                    className="btn light small calBannerRevealBtn"
                    onClick={() => {
                      if (desktop?.showItemInFolder && revealTarget) {
                        void desktop.showItemInFolder(revealTarget);
                      } else if (desktop?.openFolder && fallbackDir) {
                        void desktop.openFolder(fallbackDir);
                      }
                    }}
                  >
                    Mostra nella cartella
                  </button>
                )}
              </div>
            );
          })}

          {files.length > 3 && (
            <div className="calBannerToggleRow">
              <button
                type="button"
                className="btn plain small calBannerToggleBtn"
                onClick={() => setExpanded(prev => !prev)}
              >
                {expanded ? "Mostra meno" : `Mostra tutti (${files.length})`}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
