// @vitest-environment jsdom
import * as React from "react";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {OcrTool} from "../src/OcrTool";

function syntheticFile(name: string, type = "application/pdf", body = "%PDF-1.7 synthetic") {
  const file = new File([body], name, {type});
  Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode(body).buffer});
  return file;
}

describe("strumento trasversale OCR", () => {
  beforeEach(() => {
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:ocr-synthetic"),
      revokeObjectURL: vi.fn(),
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    delete (window as any).pdfSuiteDesktop;
  });

  it("carica un .pdf.p7m via drag-and-drop, mostra anteprima, esegue OCR ibrido e salva PDF/DOCX su percorso a scelta", async () => {
    const fetchCalls: string[] = [];
    const saveFileMock = vi.fn(async (opts: {defaultPath: string}) => ({
      cancelled: false,
      path: `C:\\Documenti\\${opts.defaultPath}`,
    }));
    (window as any).pdfSuiteDesktop = {
      saveFile: saveFileMock,
      openFolder: vi.fn(async () => true),
    };

    vi.stubGlobal("fetch", vi.fn(async (url: string, options?: RequestInit) => {
      fetchCalls.push(url);
      if (url === "/api/ocr/status") {
        return {
          ok: true,
          json: async () => ({
            available: true,
            runtimeOk: true,
            presets: ["balanced"],
            loaded: [],
            modelsDir: "C:\\models\\ocr",
            engine: "PaddleOCR PP-OCRv6 + PP-DocLayout",
            aiConfigured: true,
          }),
        };
      }
      if (url === "/api/pii/status") {
        return {
          ok: true,
          json: async () => ({
            ocrAvailable: true,
            downloads: {ner: {status: "idle", progress: 0}, ocr: {status: "idle", progress: 0}},
          }),
        };
      }
      if (url === "/api/upload") {
        return {
          ok: true,
          json: async () => ({
            filename: "Delibera.pdf",
            originalFilename: "Delibera.pdf.p7m",
            pages: 2,
            signatureFlag: 1,
            hasSignatures: true,
            extractedFromP7m: true,
          }),
        };
      }
      if (url === "/api/ocr/run") {
        return {
          ok: true,
          json: async () => ({
            filename: "Delibera.pdf",
            originalFilename: "Delibera.pdf.p7m",
            extractedFromP7m: true,
            hasSignatures: true,
            sha256: "abc123",
            pages: 2,
            mode: "auto",
            preset: "balanced",
            ocrPages: [1, 2],
            aiFallbackPages: [2],
            aiFallbackTriggeredPages: [2],
            cacheHits: 1,
            avgConfidence: 0.89,
            pageResults: [
              {
                page: 1,
                text: "Pagina 1 nitida",
                avgConfidence: 0.96,
                aiFallbackUsed: false,
                engine: "onnx",
                triggers: [],
              },
              {
                page: 2,
                text: "| Voce | Importo |\n| --- | --- |\n| Servizio | 500 € |",
                avgConfidence: 0.82,
                aiFallbackUsed: true,
                engine: "onnx+ai",
                triggers: ["complex_tables"],
              },
            ],
            fullText: "Pagina 1 nitida\n\n---\n\n| Voce | Importo |",
          }),
        };
      }
      if (url === "/api/ocr/export") {
        const body = JSON.parse(String(options?.body || "{}"));
        const fmt = String(body.format || "pdf");
        const mimeMap: Record<string, string> = {
          pdf: "application/pdf",
          docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          txt: "text/plain; charset=utf-8",
          md: "text/markdown; charset=utf-8",
        };
        const contentMap: Record<string, string> = {
          pdf: "%PDF-ocr",
          docx: "PK-docx",
          txt: "Pagina 1 nitida",
          md: "# Delibera\n\n| Voce | Importo |",
        };
        const mime = mimeMap[fmt] || "application/pdf";
        return {
          ok: true,
          headers: {
            get: (name: string) => (name === "Content-Type" ? mime : null),
          },
          blob: async () => new Blob([contentMap[fmt] || ""], {type: mime}),
        };
      }
      return {ok: true, json: async () => ({})};
    }));

    const view = render(<OcrTool onBack={() => {}}/>);
    const dropZone = view.container.querySelector(".tool-upload") as HTMLElement;
    const p7mFile = syntheticFile("Delibera.pdf.p7m", "application/pkcs7-mime", "p7m-bytes");
    fireEvent.drop(dropZone, {dataTransfer: {files: [p7mFile]}});

    await waitFor(() => expect(screen.getByText("Delibera.pdf")).not.toBeNull());
    expect(screen.getByAltText("Anteprima pagina 1 di Delibera.pdf")).not.toBeNull();
    expect(screen.getByText(/Sbustato da Delibera.pdf.p7m/i)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: /Esegui anteprima OCR/i}));
    await waitFor(() => expect(screen.getAllByText(/Confidenza media 89%/i).length).toBeGreaterThanOrEqual(1));
    expect(screen.getByText(/AI: 1 pag\./i)).not.toBeNull();
    expect(screen.getAllByText(/Cache SHA-256: 1/i).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", {name: /Succ\./i}));
    expect(screen.getByText("Tabelle complesse")).not.toBeNull();

    fireEvent.click(screen.getByRole("radio", {name: /\.docx formattato/i}));
    fireEvent.click(screen.getByRole("button", {name: /Salva Word \(\.docx\)/i}));

    await waitFor(() => expect(saveFileMock).toHaveBeenCalledTimes(1));
    expect(saveFileMock.mock.calls[0][0].defaultPath).toBe("Delibera_OCR.docx");
    expect(screen.getAllByText(/C:\\Documenti\\Delibera_OCR\.docx/).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("radio", {name: /\.txt testo semplice/i}));
    fireEvent.click(screen.getByRole("button", {name: /Salva testo \(\.txt\)/i}));

    await waitFor(() => expect(saveFileMock).toHaveBeenCalledTimes(2));
    expect(saveFileMock.mock.calls[1][0].defaultPath).toBe("Delibera_OCR.txt");
    expect(saveFileMock.mock.calls[1][0].filters[0].extensions).toEqual(["txt"]);
    expect(screen.getAllByText(/C:\\Documenti\\Delibera_OCR\.txt/).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("radio", {name: /\.md Markdown/i}));
    fireEvent.click(screen.getByRole("button", {name: /Salva Markdown \(\.md\)/i}));

    await waitFor(() => expect(saveFileMock).toHaveBeenCalledTimes(3));
    expect(saveFileMock.mock.calls[2][0].defaultPath).toBe("Delibera_OCR.md");
    expect(saveFileMock.mock.calls[2][0].filters[0].extensions).toEqual(["md"]);
    expect(screen.getAllByText(/C:\\Documenti\\Delibera_OCR\.md/).length).toBeGreaterThanOrEqual(1);

    expect(fetchCalls).toContain("/api/upload");
    expect(fetchCalls).toContain("/api/ocr/run");
    expect(fetchCalls).toContain("/api/ocr/export");
  });
});
