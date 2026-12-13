// @vitest-environment jsdom
import * as React from "react";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {
  EditPdfTool,
  parseClientPageRange,
  reorderWorkspacePages,
} from "../src/EditPdfTool";
import type {EditPdfWorkspacePage} from "../src/types";

function syntheticFile(name: string, type = "application/pdf", body = "%PDF-1.7 synthetic") {
  const file = new File([body], name, {type});
  Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode(body).buffer});
  return file;
}

describe("EditPdfTool", () => {
  beforeEach(() => {
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:editpdf-test"),
      revokeObjectURL: vi.fn(),
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("riordina le miniature con selezione singola e multipla e valida gli intervalli", () => {
    const pages: EditPdfWorkspacePage[] = [1, 2, 3, 4].map(n => ({
      uid: `p${n}`,
      docId: "d1",
      docName: "atto.pdf",
      originalFilename: "atto.pdf",
      extractedFromP7m: false,
      hasSignatures: false,
      sourcePage: n,
      width: 595,
      height: 842,
      colorIndex: 0,
      annotations: [],
    }));

    const moved = reorderWorkspacePages(pages, new Set(["p1", "p3"]), "p4", "after");
    expect(moved.map(p => p.uid)).toEqual(["p2", "p4", "p1", "p3"]);

    expect(parseClientPageRange("1-2, 4", 4)).toEqual({pages: [1, 2, 4], error: ""});
    expect(parseClientPageRange("2-6", 4).error).toContain("fuori limiti");
  });

  it("supporta upload multiplo .pdf + .pdf.p7m, annotazione testo con anteprima, eliminazione e export PDF/A", async () => {
    const exportBodies: Array<Record<string, unknown>> = [];
    let uploadSeq = 0;

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/edit-pdf/upload") {
        uploadSeq += 1;
        if (uploadSeq === 1) {
          return {
            ok: true,
            json: async () => ({
              docId: "doc_native",
              filename: "Relazione.pdf",
              originalFilename: "Relazione.pdf",
              pages: 2,
              signatureFlag: 0,
              hasSignatures: false,
              extractedFromP7m: false,
              p7mLayers: 0,
              pageSizes: [
                {page: 1, width: 595, height: 842, rotation: 0},
                {page: 2, width: 595, height: 842, rotation: 0},
              ],
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            docId: "doc_p7m",
            filename: "Delibera.pdf",
            originalFilename: "Delibera.pdf.p7m",
            pages: 1,
            signatureFlag: 1,
            hasSignatures: true,
            extractedFromP7m: true,
            p7mLayers: 1,
            pageSizes: [{page: 1, width: 595, height: 842, rotation: 0}],
          }),
        };
      }
      if (url === "/api/edit-pdf/export") {
        const body = JSON.parse(String(init?.body || "{}"));
        exportBodies.push(body);
        return {
          ok: true,
          headers: new Headers({"Content-Disposition": 'attachment; filename="Relazione_PDF-A-2b.pdf"'}),
          blob: async () => new Blob(["%PDF-1.4"], {type: "application/pdf"}),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const view = render(<EditPdfTool onBack={() => {}} />);
    const input = view.container.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, {
      target: {
        files: [
          syntheticFile("Relazione.pdf"),
          syntheticFile("Delibera.pdf.p7m", "application/pkcs7-mime", "p7m"),
        ],
      },
    });

    await waitFor(() => expect(view.container.querySelectorAll(".editpdf-thumb-card")).toHaveLength(3));
    expect(screen.getByText(".p7m sbustato")).not.toBeNull();

    // Inserisce un testo sulla pagina e verifica l'anteprima live immediata
    fireEvent.click(screen.getByRole("button", {name: "+ Inserisci testo"}));
    const textarea = screen.getByLabelText("Contenuto annotazione selezionata") as HTMLTextAreaElement;
    fireEvent.change(textarea, {target: {value: "Visto ufficio protocollo"}});
    expect(view.container.querySelector(".editpdf-ann-box")?.textContent).toContain("Visto ufficio protocollo");

    // Elimina la seconda pagina tramite selezione multipla
    fireEvent.click(screen.getByLabelText("Seleziona pagina 2"));
    fireEvent.click(screen.getByRole("button", {name: /Elimina pagina 2/i}));
    await waitFor(() => expect(view.container.querySelectorAll(".editpdf-thumb-card")).toHaveLength(2));

    // Abilita PDF/A-2b ed esporta
    fireEvent.click(screen.getByLabelText("Converti anche in PDF/A-2b"));
    fireEvent.click(screen.getByRole("button", {name: "Scarica PDF/A-2b"}));

    await waitFor(() => expect(exportBodies).toHaveLength(1));
    expect(exportBodies[0].pdfa).toBe(true);
    expect(exportBodies[0].mode).toBe("single");
    expect((exportBodies[0].pages as Array<Record<string, unknown>>)).toHaveLength(2);
  });

  it("supporta upload .docx, rilevamento campi AcroForm ed export PDF editabile", async () => {
    const acroExportBodies: Array<Record<string, unknown>> = [];

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/edit-pdf/upload") {
        return {
          ok: true,
          json: async () => ({
            docId: "doc_docx",
            filename: "Domanda.pdf",
            originalFilename: "Domanda.docx",
            pages: 1,
            signatureFlag: 0,
            hasSignatures: false,
            extractedFromP7m: false,
            convertedFromDocx: true,
            docxEngine: "word_com",
            p7mLayers: 0,
            pageSizes: [{page: 1, width: 595, height: 842, rotation: 0}],
          }),
        };
      }
      if (url === "/api/edit-pdf/acroform/detect") {
        return {
          ok: true,
          json: async () => ({
            fields: [
              {
                fieldType: "text",
                page: 1,
                bbox: [0.15, 0.2, 0.55, 0.24],
                label: "Nome e Cognome",
                confidence: 0.92,
                normalized: true,
                source: "heuristic",
              },
              {
                fieldType: "signature",
                page: 1,
                bbox: [0.15, 0.72, 0.5, 0.78],
                label: "Firma richiedente",
                confidence: 0.89,
                normalized: true,
                source: "ai",
              },
            ],
            pages: [{page: 1, docId: "doc_docx", sourcePage: 1, ocrUsed: false, aiFallbackUsed: true, fieldCount: 2}],
            totalFields: 2,
            countsBySource: {native: 0, heuristic: 1, ai: 1},
            aiFallbackUsed: true,
            aiPages: [1],
            ocrPages: [],
            warnings: [],
          }),
        };
      }
      if (url === "/api/edit-pdf/acroform/export") {
        acroExportBodies.push(JSON.parse(String(init?.body || "{}")));
        return {
          ok: true,
          headers: new Headers({"Content-Disposition": 'attachment; filename="Domanda_Editabile.pdf"'}),
          blob: async () => new Blob(["%PDF-1.4"], {type: "application/pdf"}),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const view = render(<EditPdfTool onBack={() => {}} />);
    const input = view.container.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, {
      target: {
        files: [
          syntheticFile(
            "Domanda.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "PK\x03\x04docx"
          ),
        ],
      },
    });

    await waitFor(() => expect(screen.getByText(".docx → PDF")).not.toBeNull());

    fireEvent.click(screen.getByRole("button", {name: "Rileva campi modulo"}));
    await waitFor(() => expect(view.container.querySelectorAll(".editpdf-field-box")).toHaveLength(2));

    const labelInput = screen.getByLabelText("Etichetta campo AcroForm") as HTMLInputElement;
    fireEvent.change(labelInput, {target: {value: "Richiedente"}});

    fireEvent.click(screen.getByRole("button", {name: "Esporta PDF Editabile (AcroForm)"}));
    await waitFor(() => expect(acroExportBodies).toHaveLength(1));
    const exportedPages = acroExportBodies[0].pages as Array<{formFields: Array<{label: string}>}>;
    expect(exportedPages[0].formFields).toHaveLength(2);
    expect(exportedPages[0].formFields[0].label).toBe("Richiedente");
  });

  it("rileva automaticamente gli avvisi PagoPA su .pdf.p7m e propone la suddivisione", async () => {
    const pagopaExportBodies: Array<Record<string, unknown>> = [];

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/edit-pdf/upload") {
        return {
          ok: true,
          json: async () => ({
            docId: "doc_pagopa",
            filename: "avvisi.pdf",
            originalFilename: "avvisi.pdf.p7m",
            pages: 2,
            signatureFlag: 1,
            hasSignatures: true,
            extractedFromP7m: true,
            p7mLayers: 1,
            pagopaHint: {
              detected: true,
              suspected: true,
              exactMatches: 2,
              markerMatches: 2,
              totalPages: 2,
            },
            pageSizes: [
              {page: 1, width: 595, height: 842, rotation: 0},
              {page: 2, width: 595, height: 842, rotation: 0},
            ],
          }),
        };
      }
      if (url === "/api/edit-pdf/pagopa/detect") {
        return {
          ok: true,
          json: async () => ({
            isPagopaDocument: true,
            totalPages: 2,
            recognizedCount: 2,
            reviewCount: 0,
            regexCount: 2,
            aiFallbackCount: 0,
            notices: [
              {
                page: 1,
                docId: "doc_pagopa",
                sourcePage: 1,
                destinatario: "Mario Rossi",
                nome: "Mario",
                cognome: "Rossi",
                codiceFiscale: "RSSMRA85H12F205Y",
                cfCheck: "match",
                filename: "Rossi.pdf",
                stem: "Rossi",
                recognized: true,
                needsReview: false,
                source: "regex",
                confidence: 1.0,
                aiFallbackUsed: false,
              },
              {
                page: 2,
                docId: "doc_pagopa",
                sourcePage: 2,
                destinatario: "Anna Bianchi",
                nome: "Anna",
                cognome: "Bianchi",
                codiceFiscale: "BNCNNA90A41H501X",
                cfCheck: "match",
                filename: "Bianchi.pdf",
                stem: "Bianchi",
                recognized: true,
                needsReview: false,
                source: "regex",
                confidence: 1.0,
                aiFallbackUsed: false,
              },
            ],
            suggestedRanges: [
              {name: "Rossi", spec: "1"},
              {name: "Bianchi", spec: "2"},
            ],
          }),
        };
      }
      if (url === "/api/edit-pdf/pagopa/export") {
        pagopaExportBodies.push(JSON.parse(String(init?.body || "{}")));
        return {
          ok: true,
          headers: new Headers({"Content-Disposition": 'attachment; filename="avvisi_PagoPA.zip"'}),
          blob: async () => new Blob(["PK\x03\x04zip"], {type: "application/zip"}),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const view = render(<EditPdfTool onBack={() => {}} />);
    const input = view.container.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, {
      target: {
        files: [syntheticFile("avvisi.pdf.p7m", "application/pkcs7-mime", "p7m")],
      },
    });

    await waitFor(() => expect(screen.getByText("Avvisi PagoPA rilevati")).not.toBeNull());
    expect(view.container.querySelectorAll(".editpdf-pagopa-row")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", {name: "Applica suddivisione"}));
    await waitFor(() => expect(screen.getByLabelText("Nome file intervallo 1")).not.toBeNull());
    expect((screen.getByLabelText("Nome file intervallo 1") as HTMLInputElement).value).toBe("Rossi");

    fireEvent.click(screen.getByRole("button", {name: "Esporta ZIP PagoPA"}));
    await waitFor(() => expect(pagopaExportBodies).toHaveLength(1));
    expect((pagopaExportBodies[0].notices as Array<Record<string, unknown>>)).toHaveLength(2);
  });
});
