// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import {saveBlobWithFeedback} from "../src/fileSave";
import {PDFTools} from "../src/PDFTools";
import {EditPdfTool} from "../src/EditPdfTool";
import {QRCodeTool} from "../src/QRCodeTool";
import {CalendarTool} from "../src/CalendarTool";
import {TrasparenzaWorkspace} from "../src/TrasparenzaWorkspace";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete (window as any).pdfSuiteDesktop;
  delete (window as any).showSaveFilePicker;
});

function installDesktopMock(dir = "C:\\Salvataggi") {
  const saveFile = vi.fn(async (opts: {defaultPath: string; base64Data?: string}) => ({
    cancelled: false,
    path: `${dir}\\${opts.defaultPath}`,
  }));
  const openFolder = vi.fn(async () => true);
  (window as any).pdfSuiteDesktop = {saveFile, openFolder};
  return {saveFile, openFolder};
}

describe("notifica percorso download globale", () => {
  it("saveBlobWithFeedback gestisce ponte desktop (base64Data), annullamento, showSaveFilePicker e fallback browser", async () => {
    const blob = new Blob(["test-bytes"], {type: "application/pdf"});
    const {saveFile} = installDesktopMock("C:\\Ufficio");

    const desktopRes = await saveBlobWithFeedback(blob, "Atto.pdf", {title: "Salva atto"});
    expect(desktopRes).toEqual({
      status: "saved",
      path: "C:\\Ufficio\\Atto.pdf",
      notice: "File salvato in: C:\\Ufficio\\Atto.pdf",
      via: "desktop",
    });
    expect(saveFile.mock.calls[0][0].base64Data).toBeTruthy();

    saveFile.mockResolvedValueOnce({cancelled: true, path: ""});
    const cancelRes = await saveBlobWithFeedback(blob, "Atto.pdf");
    expect(cancelRes.status).toBe("cancelled");
    expect(cancelRes.notice).toBe("Salvataggio annullato.");

    delete (window as any).pdfSuiteDesktop;
    const writable = {write: vi.fn(async () => {}), close: vi.fn(async () => {})};
    (window as any).showSaveFilePicker = vi.fn(async () => ({
      name: "Scelto.pdf",
      createWritable: async () => writable,
    }));
    const pickerRes = await saveBlobWithFeedback(blob, "Atto.pdf");
    expect(pickerRes).toEqual({
      status: "saved",
      path: "Scelto.pdf",
      notice: "File salvato: Scelto.pdf",
      via: "picker",
    });

    delete (window as any).showSaveFilePicker;
    const clicks: string[] = [];
    vi.stubGlobal("URL", {...URL, createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn()});
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicks.push(this.download);
    });
    const browserRes = await saveBlobWithFeedback(blob, "Atto.pdf");
    expect(clicks).toEqual(["Atto.pdf"]);
    expect(browserRes).toEqual({
      status: "saved",
      path: "",
      notice: "Esportazione completata: Atto.pdf",
      via: "browser",
    });
  });

  it("mostra il percorso esatto di salvataggio in Oscura dati (PDFTools redact)", async () => {
    const {saveFile, openFolder} = installDesktopMock("C:\\Privacy");
    const futureDate = new Date(Date.now() + 10 * 86400_000).toISOString().slice(0, 10);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/redact") {
        return {
          ok: true,
          headers: {get: (n: string) => (n === "Content-Type" ? "application/pdf" : null)},
          blob: async () => new Blob(["%PDF-redacted"], {type: "application/pdf"}),
        };
      }
      return {ok: true, json: async () => ({ocrAvailable: true, downloads: {ner: {status: "idle"}, ocr: {status: "idle"}}})};
    }));

    render(
      <PDFTools
        tool="redact"
        onBack={() => {}}
        initialFile={{filename: "Determina.pdf", pages: 1, signatureFlag: 0}}
        initialPii={{
          suggestions: [
            {
              id: "s1",
              page: 1,
              x0: 0.1,
              y0: 0.1,
              x1: 0.3,
              y1: 0.2,
              label: "CF",
              labelIt: "Codice Fiscale",
              text: "RSSMRA80A01H501U",
              score: 0.99,
              validated: true,
              source: "regex",
              enabled: true,
            },
          ],
          summary: {
            total: 1,
            enabled: 1,
            highRiskCount: 1,
            needsAnonymization: true,
            byTag: {CF: 1},
            pages: 1,
            scannedPages: [],
            ocrUsedPages: [],
            ocrAvailable: true,
            ocrMissingForScanned: false,
            modelUsed: false,
            modelAvailable: true,
            engineLabel: "Regex",
          },
          tags: [],
        }}
      />
    );

    fireEvent.click(screen.getByRole("button", {name: /Verifica e scarica PDF/i}));
    fireEvent.click(screen.getByRole("checkbox", {name: /Ho controllato tutte le pagine/i}));
    fireEvent.click(screen.getByRole("button", {name: /Conferma e scarica PDF/i}));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0][0].defaultPath).toBe("Determina_OSCURATO.pdf");
    expect(screen.getByText("C:\\Privacy\\Determina_OSCURATO.pdf")).not.toBeNull();
    expect(screen.getByText(/File salvato in: C:\\Privacy\\Determina_OSCURATO\.pdf/)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Apri cartella"}));
    expect(openFolder).toHaveBeenCalledWith("C:\\Privacy");
  });

  it("mostra il percorso esatto di salvataggio in Edit PDF", async () => {
    const {saveFile, openFolder} = installDesktopMock("C:\\EditPDF");
    const futureDate = new Date(Date.now() + 10 * 86400_000).toISOString().slice(0, 10);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/edit-pdf/upload") {
        return {
          ok: true,
          json: async () => ({
            docId: "d1",
            filename: "Verbale.pdf",
            originalFilename: "Verbale.pdf",
            pages: 1,
            signatureFlag: 0,
            hasSignatures: false,
            extractedFromP7m: false,
            convertedFromDocx: false,
            p7mLayers: 0,
            pageSizes: [{page: 1, width: 595, height: 842, rotation: 0}],
          }),
        };
      }
      if (url === "/api/edit-pdf/export") {
        return {
          ok: true,
          headers: new Headers({"Content-Disposition": 'attachment; filename="Verbale_Edit.pdf"'}),
          blob: async () => new Blob(["%PDF-edit"], {type: "application/pdf"}),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const view = render(<EditPdfTool onBack={() => {}}/>);
    const input = view.container.querySelector('input[type="file"]') as HTMLInputElement;
    const f = new File(["%PDF-1.7"], "Verbale.pdf", {type: "application/pdf"});
    Object.defineProperty(f, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7").buffer});
    fireEvent.change(input, {target: {files: [f]}});

    await waitFor(() => expect(screen.getByRole("button", {name: "Scarica PDF"})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: "Scarica PDF"}));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0][0].base64Data).toBeTruthy();
    expect(screen.getByText("C:\\EditPDF\\Verbale_Edit.pdf")).not.toBeNull();
    expect(screen.getByText(/File salvato in: C:\\EditPDF\\Verbale_Edit\.pdf/)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Apri cartella"}));
    expect(openFolder).toHaveBeenCalledWith("C:\\EditPDF");
  });

  it("mostra il percorso esatto di salvataggio in QR Code Generator", async () => {
    const {saveFile, openFolder} = installDesktopMock("C:\\QR");
    vi.stubGlobal("URL", {...URL, createObjectURL: vi.fn(() => "blob:qr-preview"), revokeObjectURL: vi.fn()});
    const futureDate = new Date(Date.now() + 10 * 86400_000).toISOString().slice(0, 10);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/qr/status") return {ok: true, json: async () => ({preloadedLogoAvailable: false})};
      if (url === "/api/qr/generate") return {ok: true, blob: async () => new Blob(["PNG"], {type: "image/png"})};
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<QRCodeTool onBack={() => {}}/>);
    fireEvent.change(screen.getByLabelText("Inserisci il link"), {target: {value: "https://www.comune.salo.bs.it"}});
    fireEvent.click(screen.getByRole("button", {name: "Genera QR Code"}));

    await waitFor(() => expect((screen.getByRole("button", {name: /Salva QRCode/i}) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", {name: /Salva QRCode/i}));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0][0].defaultPath).toBe("QR_500px.png");
    expect(screen.getByText("C:\\QR\\QR_500px.png")).not.toBeNull();
    expect(screen.getByText(/File salvato in: C:\\QR\\QR_500px\.png/)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Apri cartella"}));
    expect(openFolder).toHaveBeenCalledWith("C:\\QR");
  });

  it("mostra il percorso esatto di salvataggio nell'export di Calendario", async () => {
    const {saveFile, openFolder} = installDesktopMock("C:\\CalendarioExport");
    const futureDate = new Date(Date.now() + 10 * 86400_000).toISOString().slice(0, 10);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            versionBlocked: false,
            config: {rootDir: "C:\\SP\\Cal", filePrefix: "Calendario_Eventi", autoExport: true},
            dataDir: "C:\\SP\\Cal\\_dati_calendario",
            events: [
              {
                id: "evt_1",
                title: "Consiglio Comunale",
                description: "",
                startDate: futureDate,
                endDate: futureDate,
                startTime: "18:00",
                endTime: "20:00",
                openingTime: "",
                extended: false,
                space: "Sala Consiglio",
                spaceColor: "#147b73",
                backupSpace: "",
                category: "incontro",
                nature: "istituzionale",
                visibility: "pubblico",
                tags: [],
                domain: "istituzionale",
                status: "confermato",
                organizer: "Segreteria",
                ancRequested: false,
                ancNotes: "",
                ancNotified: false,
                ancNotifiedAt: "",
                missingFields: [],
                serviceNote: "",
                internalNotes: "",
                updatedAt: "",
              },
            ],
            spaces: [
              {id: "sala_1", name: "Sala Consiglio", color: "#147b73", textColor: "#fff", domain: "istituzionale", checkConflicts: true},
            ],
            meta: {entityName: "Città di Salò", title: "CALENDARIO", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            duplicateCount: 0,
            exportFiles: [],
            trash: [],
          }),
        };
      }
      if (url === "/api/calendar/events/export-selected") {
        return {ok: true, blob: async () => new Blob(["DOCX"], {type: "application/octet-stream"})};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const view = render(<CalendarTool onBack={() => {}}/>);
    const listTab = await waitFor(() => screen.getByRole("tab", {name: /Elenco \(1\)/i}));
    fireEvent.click(listTab);
    fireEvent.click(screen.getByLabelText("Seleziona tutto"));
    fireEvent.click(screen.getByRole("button", {name: /↓ Esporta selezionati/i}));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0][0].defaultPath).toBe("Calendario_Eventi_selezione.docx");

    // Un solo banner verde unificato, nessun SavedPathBanner duplicato
    const greenBanners = view.container.querySelectorAll(".calBanner.ok");
    expect(greenBanners).toHaveLength(1);
    expect(view.container.querySelector(".ocr-saved-path")).toBeNull();
    const banner = greenBanners[0] as HTMLElement;
    expect(within(banner).getByText("Esportati 1 evento")).not.toBeNull();
    expect(within(banner).getByText("Calendario_Eventi_selezione.docx")).not.toBeNull();
    expect(within(banner).getByText("C:\\CalendarioExport")).not.toBeNull();

    // Fallback a openFolder se showItemInFolder non è disponibile
    fireEvent.click(within(banner).getByRole("button", {name: "Mostra nella cartella"}));
    expect(openFolder).toHaveBeenCalledWith("C:\\CalendarioExport");

    // Con showItemInFolder disponibile, evidenzia esattamente il file
    const showItemInFolder = vi.fn(async () => true);
    (window as any).pdfSuiteDesktop.showItemInFolder = showItemInFolder;
    fireEvent.click(within(banner).getByRole("button", {name: "Mostra nella cartella"}));
    expect(showItemInFolder).toHaveBeenCalledWith("C:\\CalendarioExport\\Calendario_Eventi_selezione.docx");

    // Chiudi rimuove l'intero banner unificato
    fireEvent.click(within(banner).getByRole("button", {name: "Chiudi"}));
    expect(view.container.querySelector(".calBanner.ok")).toBeNull();
  });

  it("mostra il percorso esatto di salvataggio in Trasparenza PA (conversione PDF/A)", async () => {
    const {saveFile, openFolder} = installDesktopMock("C:\\Trasparenza");
    const futureDate = new Date(Date.now() + 10 * 86400_000).toISOString().slice(0, 10);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/trasparenza/config") {
        return {
          ok: true,
          json: async () => ({
            hasApiKey: false,
            apiKeySource: "none",
            apiKeyMasked: "",
            geminiModels: [],
            ocrMode: "auto",
            ocrPreset: "balanced",
            ocrRedactSeals: false,
            piiExcludedTags: [],
          }),
        };
      }
      if (url === "/api/trasparenza/instructions") {
        return {ok: true, json: async () => ({content: "# Normativa", customized: false})};
      }
      if (url === "/api/pdfa") {
        return {ok: true, blob: async () => new Blob(["%PDF-pdfa"], {type: "application/pdf"})};
      }
      return {ok: true, json: async () => ({})};
    }));

    render(
      <TrasparenzaWorkspace
        onSessionChange={() => {}}
        onOpenRedactWithSuggestions={() => {}}
        onOpenPdfaTool={() => {}}
        onBackHome={() => {}}
        session={{
          file: {filename: "Delibera_10.pdf", pages: 2, signatureFlag: 0},
          pdfa: {
            isPdfa: false,
            declaredPdfa: false,
            part: null,
            conformance: null,
            label: "PDF",
            hasOutputIntent: false,
            hasSignatures: false,
            signatureFlag: 0,
            pages: 2,
            scannedPages: [],
            isScanned: false,
            needsConversion: true,
            summary: "Non è PDF/A-2b",
          },
          pii: null,
          analysis: "",
          modelUsed: "",
          warnings: [],
          truncated: false,
          multimodal: [],
          chat: [],
        }}
      />
    );

    fireEvent.click(screen.getByRole("button", {name: /Converti subito in PDF\/A-2b/i}));
    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0][0].defaultPath).toBe("Delibera_10_PDF-A-2b.pdf");
    expect(screen.getByText("C:\\Trasparenza\\Delibera_10_PDF-A-2b.pdf")).not.toBeNull();
    expect(screen.getByText(/File salvato in: C:\\Trasparenza\\Delibera_10_PDF-A-2b\.pdf/)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Apri cartella"}));
    expect(openFolder).toHaveBeenCalledWith("C:\\Trasparenza");
  });
});
