import * as React from "react";
import "./tools.css";

export type FileSaveFilter = {
  name: string;
  extensions: string[];
};

export type FilePickerType = {
  description: string;
  accept: Record<string, string[]>;
};

export type SaveBlobOptions = {
  title?: string;
  filters?: FileSaveFilter[];
  pickerTypes?: FilePickerType[];
};

export type SaveBlobResult = {
  status: "saved" | "cancelled";
  path: string;
  notice: string;
  via: "desktop" | "picker" | "browser" | "none";
};

export function parentDirOf(filePath: string): string {
  const normalized = filePath.replace(/\\/g, "/");
  const idx = normalized.lastIndexOf("/");
  if (idx <= 0) return "";
  return filePath.slice(0, idx);
}

function inferFileTypes(filename: string): {
  filters: FileSaveFilter[];
  pickerTypes: FilePickerType[];
} {
  const match = /\.([a-z0-9]+)$/i.exec(filename.trim());
  const ext = (match?.[1] || "").toLowerCase();
  switch (ext) {
    case "pdf":
      return {
        filters: [{name: "Documento PDF (*.pdf)", extensions: ["pdf"]}],
        pickerTypes: [{description: "Documento PDF", accept: {"application/pdf": [".pdf"]}}],
      };
    case "docx":
      return {
        filters: [{name: "Documento Word (*.docx)", extensions: ["docx"]}],
        pickerTypes: [
          {
            description: "Documento Word (.docx)",
            accept: {"application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"]},
          },
        ],
      };
    case "zip":
      return {
        filters: [{name: "Archivio ZIP (*.zip)", extensions: ["zip"]}],
        pickerTypes: [{description: "Archivio ZIP", accept: {"application/zip": [".zip"]}}],
      };
    case "png":
      return {
        filters: [{name: "Immagine PNG (*.png)", extensions: ["png"]}],
        pickerTypes: [{description: "Immagine PNG", accept: {"image/png": [".png"]}}],
      };
    case "xlsx":
      return {
        filters: [{name: "Cartella di lavoro Excel (*.xlsx)", extensions: ["xlsx"]}],
        pickerTypes: [
          {
            description: "Foglio Excel (.xlsx)",
            accept: {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"]},
          },
        ],
      };
    case "ics":
    case "ical":
    case "vcs":
      return {
        filters: [{name: `Calendario (*.${ext})`, extensions: [ext]}],
        pickerTypes: [{description: "Calendario", accept: {"text/calendar": [`.${ext}`]}}],
      };
    case "csv":
      return {
        filters: [{name: "CSV (*.csv)", extensions: ["csv"]}],
        pickerTypes: [{description: "File CSV", accept: {"text/csv": [".csv"]}}],
      };
    case "json":
      return {
        filters: [{name: "JSON (*.json)", extensions: ["json"]}],
        pickerTypes: [{description: "File JSON", accept: {"application/json": [".json"]}}],
      };
    case "xml":
      return {
        filters: [{name: "XML (*.xml)", extensions: ["xml"]}],
        pickerTypes: [{description: "File XML", accept: {"application/xml": [".xml"]}}],
      };
    default:
      return {
        filters: [{name: "Tutti i file", extensions: ["*"]}],
        pickerTypes: [],
      };
  }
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

export async function saveBlobWithFeedback(
  blob: Blob,
  suggestedName: string,
  options?: SaveBlobOptions
): Promise<SaveBlobResult> {
  const inferred = inferFileTypes(suggestedName);
  const filters = options?.filters && options.filters.length > 0 ? options.filters : inferred.filters;
  const pickerTypes =
    options?.pickerTypes && options.pickerTypes.length > 0 ? options.pickerTypes : inferred.pickerTypes;

  const desktopBridge = (window as any).pdfSuiteDesktop;
  if (desktopBridge?.saveFile) {
    const base64Data = await blobToBase64(blob);
    const saveRes = await desktopBridge.saveFile({
      title: options?.title || "Salva file",
      defaultPath: suggestedName,
      filters,
      base64Data,
    });
    if (saveRes?.cancelled) {
      return {
        status: "cancelled",
        path: "",
        notice: "Salvataggio annullato.",
        via: "none",
      };
    }
    if (saveRes?.error) {
      throw new Error(saveRes.error);
    }
    const savedPath = String(saveRes?.path || suggestedName);
    return {
      status: "saved",
      path: savedPath,
      notice: `File salvato in: ${savedPath}`,
      via: "desktop",
    };
  }

  const showSaveFilePicker = (window as any).showSaveFilePicker;
  if (typeof showSaveFilePicker === "function") {
    try {
      const handle = await showSaveFilePicker({
        suggestedName,
        ...(pickerTypes.length > 0 ? {types: pickerTypes} : {}),
      });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      const chosenName = handle.name || suggestedName;
      return {
        status: "saved",
        path: chosenName,
        notice: `File salvato: ${chosenName}`,
        via: "picker",
      };
    } catch (pickerErr: any) {
      if (pickerErr?.name === "AbortError") {
        return {
          status: "cancelled",
          path: "",
          notice: "Salvataggio annullato.",
          via: "none",
        };
      }
      // Se il browser blocca showSaveFilePicker, prosegui con download standard
    }
  }

  triggerBrowserDownload(blob, suggestedName);
  return {
    status: "saved",
    path: "",
    notice: `Esportazione completata: ${suggestedName}`,
    via: "browser",
  };
}

export function SavedPathBanner({
  savedPath,
  className = "",
}: {
  savedPath: string;
  className?: string;
}) {
  if (!savedPath) return null;
  const dir = parentDirOf(savedPath);
  const openFolder = (window as any).pdfSuiteDesktop?.openFolder;
  return (
    <div className={`ocr-saved-path ${className}`.trim()}>
      <span>
        Salvato in: <code>{savedPath}</code>
      </span>
      {openFolder && dir && (
        <button
          type="button"
          className="btn small light"
          onClick={() => openFolder(dir)}
        >
          Apri cartella
        </button>
      )}
    </div>
  );
}
