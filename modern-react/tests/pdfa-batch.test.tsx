// @vitest-environment jsdom
import * as React from "react";
import JSZip from "jszip";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {PDFTools} from "../src/PDFTools";

function syntheticFile(name: string, type = "application/pdf", body = "%PDF-1.7 synthetic") {
  const file = new File([body], name, {type});
  Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode(body).buffer});
  return file;
}

function pdfResponse(contents: string, headersMap: Record<string, string> = {}) {
  const allHeaders: Record<string, string> = {
    "Content-Type": "application/pdf",
    ...headersMap,
  };
  return {
    ok: true,
    headers: {get: (name: string) => allHeaders[name] ?? null},
    blob: async () => new Blob([contents], {type: "application/pdf"}),
  };
}

function bytes(blob: Blob): Promise<ArrayBuffer> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(blob);
  });
}

let downloads: Blob[];
let names: string[];

beforeEach(() => {
  downloads = [];
  names = [];
  vi.stubGlobal("URL", {
    ...URL,
    createObjectURL: vi.fn((blob: Blob) => {downloads.push(blob); return "blob:synthetic";}),
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    names.push(this.download);
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete (window as any).pdfSuiteDesktop;
});

describe("flusso lineare Converti in PDF/A con download manuale per file", () => {
  it("prepara e valida un PDF senza scaricarlo automaticamente, poi lo salva su clic Download mostrando il percorso esatto", async () => {
    const calls: string[] = [];
    const saveFileMock = vi.fn(async (opts: {defaultPath: string}) => ({
      cancelled: false,
      path: `C:\\Documenti\\PDF_A\\${opts.defaultPath}`,
    }));
    const openFolderMock = vi.fn(async () => true);
    (window as any).pdfSuiteDesktop = {
      saveFile: saveFileMock,
      openFolder: openFolderMock,
    };

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      if (url === "/api/upload") {
        return {ok: true, json: async () => ({filename: "Uno.pdf", pages: 2, signatureFlag: 0})};
      }
      return pdfResponse("converted", {"X-Pdfa-Validated": "true", "X-Pdfa-Validator": "verapdf"});
    }));

    const view = render(<PDFTools tool="pdfa" onBack={() => {}}/>);
    expect(view.container.querySelector(".tool-batch-panel")).toBeNull();
    expect(screen.queryByText("In attesa")).toBeNull();

    const picker = screen.getByLabelText("Carica uno o più file PDF, .p7m o DOCX") as HTMLInputElement;
    fireEvent.change(picker, {target: {files: [syntheticFile("Uno.pdf")]}});

    await waitFor(() => expect(screen.getByText("✓ Validato ISO VeraPDF")).not.toBeNull());
    // Nessun download automatico dopo il caricamento
    expect(saveFileMock).not.toHaveBeenCalled();
    expect(names).toEqual([]);
    expect(downloads).toEqual([]);
    expect(calls).toEqual(["/api/upload", "/api/pdfa"]);
    expect(screen.getByText("Uno.pdf")).not.toBeNull();
    expect(screen.getByText("→ Uno_PDF-A-2b.pdf")).not.toBeNull();
    expect(screen.getByAltText("Anteprima pagina 1 di Uno.pdf")).not.toBeNull();

    const downloadBtn = screen.getByRole("button", {name: "Download"});
    fireEvent.click(downloadBtn);

    await waitFor(() => expect(saveFileMock).toHaveBeenCalledTimes(1));
    expect(saveFileMock.mock.calls[0][0].defaultPath).toBe("Uno_PDF-A-2b.pdf");
    expect(screen.getByText("C:\\Documenti\\PDF_A\\Uno_PDF-A-2b.pdf")).not.toBeNull();
    expect(screen.getByText(/File salvato in: C:\\Documenti\\PDF_A\\Uno_PDF-A-2b\.pdf/)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Apri cartella"}));
    expect(openFolderMock).toHaveBeenCalledWith("C:\\Documenti\\PDF_A");
  });

  it("supporta drag-and-drop di file .p7m e .docx senza avvio automatico del download e scarica su clic", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string, options?: {headers?: Record<string, string>}) => {
      if (url === "/api/upload") {
        const rawName = decodeURIComponent(options?.headers?.["X-Pdf-Name"] || "");
        if (rawName.endsWith(".p7m")) {
          return {
            ok: true,
            json: async () => ({
              filename: "Atto.pdf",
              originalFilename: rawName,
              pages: 1,
              signatureFlag: 1,
              hasSignatures: true,
              extractedFromP7m: true,
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            filename: "Relazione.pdf",
            originalFilename: rawName,
            pages: 3,
            signatureFlag: 0,
            convertedFromDocx: true,
            docxEngine: "word_com",
          }),
        };
      }
      return pdfResponse("pdfa-bytes", {"X-Pdfa-Validated": "false", "X-Pdfa-Validator": "preflight"});
    }));

    const view = render(<PDFTools tool="pdfa" onBack={() => {}}/>);
    const dropZone = view.container.querySelector(".tool-upload") as HTMLElement;

    const p7mFile = syntheticFile("Atto.pdf.p7m", "application/pkcs7-mime", "p7m-bytes");
    fireEvent.drop(dropZone, {dataTransfer: {files: [p7mFile]}});
    await waitFor(() => expect(screen.getByText("Sbustato da .p7m")).not.toBeNull());
    expect(names).toEqual([]);
    expect(screen.getByText("✓ Pre-verifica PDF/A-2b superata")).not.toBeNull();
    expect(screen.getByAltText("Anteprima pagina 1 di Atto.pdf")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Download"}));
    await waitFor(() => expect(names).toEqual(["Atto_PDF-A-2b.pdf"]));
    expect(downloads[0].type).toBe("application/pdf");

    const linearArea = view.container.querySelector(".tool-pdfa-linear") as HTMLElement;
    const docxFile = syntheticFile(
      "Relazione.docx",
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "PK\u0003\u0004"
    );
    fireEvent.drop(linearArea, {dataTransfer: {files: [docxFile]}});
    await waitFor(() => expect(screen.getByText("Convertito da Word (COM)")).not.toBeNull());
    expect(names).toEqual(["Atto_PDF-A-2b.pdf"]);
    expect(screen.getByAltText("Anteprima pagina 1 di Relazione.pdf")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Download"}));
    await waitFor(() => expect(names).toEqual(["Atto_PDF-A-2b.pdf", "Relazione_PDF-A-2b.pdf"]));
  });

  it("mostra l'elenco dei file caricati con Download dedicato su ciascun file riuscito e gestisce errori parziali", async () => {
    let counter = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/upload") {
        counter++;
        if (counter === 1) {
          return {ok: false, json: async () => ({error: "PDF non leggibile"})};
        }
        return {ok: true, json: async () => ({filename: `Valido_${counter}.pdf`, pages: 1, signatureFlag: 0})};
      }
      return pdfResponse(`converted-valid-${counter}`);
    }));

    render(<PDFTools tool="pdfa" onBack={() => {}}/>);
    fireEvent.change(screen.getByLabelText("Carica uno o più file PDF, .p7m o DOCX"), {
      target: {files: [syntheticFile("Corrotto.pdf"), syntheticFile("ValidoA.pdf"), syntheticFile("ValidoB.pdf")]},
    });

    await waitFor(() => expect(screen.getByText("PDF non leggibile")).not.toBeNull());
    expect(names).toEqual([]);
    expect(screen.getByText(/1 documento non è stato convertito/)).not.toBeNull();

    // Solo i 2 file riusciti hanno il pulsante Download dedicato
    const downloadButtons = screen.getAllByRole("button", {name: "Download"});
    expect(downloadButtons).toHaveLength(2);

    fireEvent.click(downloadButtons[0]);
    await waitFor(() => expect(names).toEqual(["ValidoA_PDF-A-2b.pdf"]));

    fireEvent.click(downloadButtons[1]);
    await waitFor(() => expect(names).toEqual(["ValidoA_PDF-A-2b.pdf", "ValidoB_PDF-A-2b.pdf"]));

    // È disponibile anche lo ZIP riepilogativo su richiesta
    fireEvent.click(screen.getByRole("button", {name: /Scarica tutto \(\.zip\)/i}));
    await waitFor(() => expect(names).toEqual(["ValidoA_PDF-A-2b.pdf", "ValidoB_PDF-A-2b.pdf", "Assistente_PA_PDF-A-2b.zip"]));
    const zip = await JSZip.loadAsync(await bytes(downloads[2]));
    expect(Object.keys(zip.files).sort()).toEqual(["ValidoA_PDF-A-2b.pdf", "ValidoB_PDF-A-2b.pdf"]);
  });
});
