// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {PDFSuiteApp} from "../src/App";
import {PDFTools} from "../src/PDFTools";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("ruoli ufficio e barra laterale a 2 sezioni", () => {
  it("mostra 2 sezioni (Ruoli e Strumenti) nella barra laterale e permette di navigare tra tutti i 5 ruoli", () => {
    render(<PDFSuiteApp/>);
    const rail = screen.getByLabelText("Barra degli strumenti laterale");
    const rolesSection = screen.getByRole("region", {name: "Sezione Ruoli"});
    const toolsSection = screen.getByRole("region", {name: "Sezione Strumenti"});

    expect(rail.textContent).not.toContain("CONVERTI E PROTEGGI");
    expect(rail.textContent).not.toContain("DIVIDI DOCUMENTI");
    expect(rail.textContent).not.toContain("Tutti i ruoli");

    expect(rolesSection.textContent).toContain("Trasparenza");
    expect(rolesSection.textContent).toContain("Affidamenti < 5k");
    expect(rolesSection.textContent).toContain("Gestione spazi");
    expect(rolesSection.textContent).toContain("Gestione palestre");
    expect(rolesSection.textContent).toContain("Manifestazioni");

    expect(toolsSection.textContent).toContain("Converti in PDF/A");
    expect(toolsSection.textContent).toContain("Oscura dati");
    expect(toolsSection.textContent).toContain("Dividi moduli");
    expect(toolsSection.textContent).toContain("Separa pagoPA");
    expect(toolsSection.textContent).toContain("Dividi per pagine");
    expect(toolsSection.textContent).toContain("QR Code Generator");
    expect(rolesSection.textContent).not.toContain("QR Code Generator");

    // Entra nei ruoli in sviluppo (tutti tranne Trasparenza): mostra il banner di blocco al posto degli strumenti associati
    fireEvent.click(screen.getByRole("button", {name: /Affidamenti diretti < 5k.*In sviluppo/i}));
    expect(screen.getByRole("heading", {level: 1, name: /Affidamenti diretti < 5k/i})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Affidamenti diretti < 5k in sviluppo e attualmente bloccato/i})).not.toBeNull();
    expect(screen.getByText(/Funzione in sviluppo — ruolo attualmente bloccato/i)).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);
    expect(rail.textContent).toContain("FUNZIONE ATTIVA");
    expect(rail.textContent).not.toContain("Tutti i ruoli");

    // Passaggio diretto agli altri ruoli in sviluppo dalla sezione RUOLI della barra laterale
    fireEvent.click(screen.getByTitle("Gestione spazi"));
    expect(screen.getByRole("heading", {level: 1, name: "Gestione spazi"})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Gestione spazi in sviluppo e attualmente bloccato/i})).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);

    fireEvent.click(screen.getByTitle("Gestione palestre"));
    expect(screen.getByRole("heading", {level: 1, name: "Gestione palestre"})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Gestione palestre in sviluppo e attualmente bloccato/i})).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);

    fireEvent.click(screen.getByTitle("Manifestazioni"));
    expect(screen.getByRole("heading", {level: 1, name: "Manifestazioni"})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Manifestazioni in sviluppo e attualmente bloccato/i})).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);

    // Passaggio diretto a Trasparenza dalla barra laterale (unico ruolo attivo)
    fireEvent.click(screen.getByTitle("Trasparenza"));
    expect(screen.getByRole("heading", {name: "Assistente Trasparenza PA"})).not.toBeNull();
  });

  it("in Trasparenza verifica PDF/A e PII in locale senza chiamate AI automatiche, consente chat diretta e analisi AI su richiesta", async () => {
    let analyzeCalls = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/config/ai") {
        return {
          ok: true,
          json: async () => ({
            hasApiKey: true,
            apiKeySource: "config",
            apiKeyMasked: "AIza…1234",
            geminiModels: ["gemini-4-hydrogen"],
            ocrMode: "auto",
            ocrPreset: "balanced",
            ocrRedactSeals: false,
            piiExcludedTags: [],
          }),
        };
      }
      if (url === "/api/trasparenza/instructions") {
        return {
          ok: true,
          json: async () => ({
            content: "# Base Normativa Operativa\nD.Lgs. 33/2013",
            customized: false,
          }),
        };
      }
      if (url === "/api/upload") {
        return {ok: true, json: async () => ({filename: "determina.pdf", pages: 2, signatureFlag: 0})};
      }
      if (url === "/api/trasparenza/inspect") {
        return {
          ok: true,
          json: async () => ({
            filename: "determina.pdf",
            pages: 2,
            signatureFlag: 0,
            pdfa: {
              isPdfa: false,
              declaredPdfa: false,
              part: null,
              conformance: null,
              label: "PDF standard (non PDF/A)",
              hasOutputIntent: false,
              hasSignatures: false,
              signatureFlag: 0,
              pages: 2,
              scannedPages: [],
              isScanned: false,
              needsConversion: true,
              summary: "Il documento non è in formato PDF/A.",
            },
            pii: {
              suggestions: [
                {
                  id: "pii-1",
                  page: 1,
                  x0: 0.1,
                  y0: 0.2,
                  x1: 0.4,
                  y1: 0.25,
                  label: "CF",
                  labelIt: "Codice Fiscale",
                  text: "RSSMRA85H12F205Y",
                  score: 1.0,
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
                pages: 2,
                scannedPages: [],
                ocrUsedPages: [],
                ocrAvailable: false,
                ocrMissingForScanned: false,
                modelUsed: false,
                modelAvailable: false,
                engineLabel: "Rizzo PII Rete Regex/Checksum",
              },
              tags: [],
            },
          }),
        };
      }
      if (url === "/api/trasparenza/analyze") {
        analyzeCalls += 1;
        return {
          ok: true,
          json: async () => ({
            analysis: "## 1. Procedimento\nContributo soggetto a pubblicazione ex art. 26 D.Lgs. 33/2013.",
            model: "gemini-4-hydrogen",
            truncated: false,
            multimodal: [],
            warnings: [],
          }),
        };
      }
      if (url === "/api/trasparenza/chat") {
        return {
          ok: true,
          json: async () => ({
            reply: "Sì, occorre oscurare il codice fiscale prima della pubblicazione.",
            model: "gemini-4-hydrogen",
          }),
        };
      }
      throw new Error(`Endpoint inatteso: ${url}`);
    }));

    render(<PDFSuiteApp/>);
    fireEvent.click(screen.getByRole("button", {name: /Trasparenza.*Apri funzione/i}));
    const file = new File(["%PDF-1.7 determina"], "determina.pdf", {type: "application/pdf"});
    Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7 determina").buffer});
    fireEvent.change(screen.getByLabelText("Carica PDF atto per Trasparenza"), {target: {files: [file]}});

    await waitFor(() => expect(screen.getByText(/NON PDF\/A/i)).not.toBeNull());
    expect(screen.getByText(/1 DATI RILEVATI/i)).not.toBeNull();
    // Nessuna chiamata AI automatica al caricamento del PDF
    expect(analyzeCalls).toBe(0);

    // Chat guidata utilizzabile subito sul documento anche SENZA analisi normativa preventiva
    fireEvent.change(screen.getByLabelText("Domanda per l'assistente Trasparenza"), {
      target: {value: "Devo oscurare il CF?"},
    });
    fireEvent.click(screen.getByRole("button", {name: "Invia"}));
    await waitFor(() => expect(screen.getByText(/occorre oscurare il codice fiscale/i)).not.toBeNull());
    expect(analyzeCalls).toBe(0);

    // Avvio manuale dell'analisi normativa AI
    fireEvent.click(screen.getByRole("button", {name: "Avvia analisi AI"}));
    await waitFor(() => expect(screen.getByText(/Contributo soggetto a pubblicazione/i)).not.toBeNull());
    expect(analyzeCalls).toBe(1);

    // Passaggio diretto a Oscura dati con i suggerimenti già caricati
    fireEvent.click(screen.getByRole("button", {name: /Apri in Oscura dati \(1 suggerimenti\)/i}));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Oscura dati sensibili"})).not.toBeNull());
    expect(screen.getByText("RSSMRA85H12F205Y")).not.toBeNull();
  });
});

describe("suggerimenti visivi Rizzo PII nell'editor di oscuramento", () => {
  it("permette di rilevare dati Rizzo PII, togliere/riattivare un tag cliccando sull'anteprima ed esportare solo quelli attivi", async () => {
    let exported: {boxes: Array<{page: number; x0: number; y0: number; x1: number; y1: number}>} | null = null;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: {body?: string}) => {
      if (url === "/api/upload") {
        return {ok: true, json: async () => ({filename: "atto.pdf", pages: 1, signatureFlag: 0})};
      }
      if (url === "/api/pii/suggest") {
        return {
          ok: true,
          json: async () => ({
            suggestions: [
              {
                id: "pii-1",
                page: 1,
                x0: 0.1,
                y0: 0.2,
                x1: 0.4,
                y1: 0.25,
                label: "CF",
                labelIt: "Codice Fiscale",
                text: "RSSMRA85H12F205Y",
                score: 1.0,
                validated: true,
                source: "regex",
                enabled: true,
              },
              {
                id: "pii-2",
                page: 1,
                x0: 0.1,
                y0: 0.35,
                x1: 0.35,
                y1: 0.4,
                label: "AMOUNT",
                labelIt: "Importo",
                text: "€ 1.500,00",
                score: 0.9,
                validated: false,
                source: "regex",
                enabled: true,
              },
            ],
            summary: {
              total: 2,
              enabled: 2,
              highRiskCount: 1,
              needsAnonymization: true,
              byTag: {CF: 1, AMOUNT: 1},
              pages: 1,
              scannedPages: [],
              ocrUsedPages: [],
              ocrAvailable: false,
              ocrMissingForScanned: false,
              modelUsed: false,
              modelAvailable: false,
              engineLabel: "Rizzo PII Rete Regex/Checksum",
            },
            tags: [],
          }),
        };
      }
      if (url === "/api/pii/status") {
        return {
          ok: true,
          json: async () => ({
            regexAvailable: true,
            nerRuntimeOk: true,
            nerAvailable: false,
            nerLoaded: false,
            nerModelDir: "",
            nerModelName: "rizzo-pii-0.3B-v1.5.0",
            ocrAvailable: false,
            ocrRuntimeOk: true,
            ocrPresets: [],
            ocrModelsDir: "",
            downloads: {
              ner: {status: "idle", progress: 0, message: "", error: ""},
              ocr: {status: "idle", progress: 0, message: "", error: ""},
            },
            tags: [],
          }),
        };
      }
      if (url === "/api/redact") {
        exported = JSON.parse(init?.body || "{}");
        return {
          ok: true,
          headers: {get: () => "application/pdf"},
          blob: async () => new Blob(["%PDF-1.7 redacted"], {type: "application/pdf"}),
        };
      }
      throw new Error(`Endpoint inatteso: ${url}`);
    }));
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:redacted"),
      revokeObjectURL: vi.fn(),
    });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(<PDFTools tool="redact" onBack={() => {}}/>);
    const file = {name: "atto.pdf", size: 500, arrayBuffer: async () => new ArrayBuffer(500)} as File;
    fireEvent.change(screen.getByLabelText("Carica un PDF"), {target: {files: [file]}});
    await waitFor(() => expect(screen.getByRole("button", {name: /Suggerisci oscuramenti/i})).not.toBeNull());

    fireEvent.click(screen.getByRole("button", {name: /Suggerisci oscuramenti/i}));
    await waitFor(() => expect(screen.getByText("RSSMRA85H12F205Y")).not.toBeNull());
    expect(screen.getByText("€ 1.500,00")).not.toBeNull();

    // Esclude il suggerimento AMOUNT cliccando direttamente sul badge × sull'anteprima
    fireEvent.click(screen.getByLabelText("Escludi suggerimento AMOUNT"));
    expect(screen.getByText(/1 oscuramento attivo \(1 esclusi\)/i)).not.toBeNull();

    // Verifica ed esporta: deve inviare solo il CF (1 box)
    fireEvent.click(screen.getByRole("button", {name: "Verifica e scarica PDF"}));
    fireEvent.click(screen.getByRole("checkbox", {name: /Ho controllato tutte le pagine/i}));
    fireEvent.click(screen.getByRole("button", {name: "Conferma e scarica PDF"}));
    await waitFor(() => expect(exported).not.toBeNull());
    expect(exported?.boxes).toHaveLength(1);
    expect(exported?.boxes[0].y0).toBeCloseTo(0.2);
  });
});

describe("strumento QR Code Generator integrato", () => {
  it("si apre dalla sezione Strumenti, genera un QR Code con logo del Comune, rileva modifiche e abilita il download PNG", async () => {
    let lastPayload: any = null;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: {body?: string}) => {
      if (url === "/api/qr/status") {
        return {
          ok: true,
          json: async () => ({
            preloadedLogoAvailable: true,
            preloadedLogoName: "Logo del Comune di Salò",
            minQrSize: 300,
            maxQrSize: 1000,
            defaultQrSize: 500,
            minLogoSize: 30,
            maxLogoSize: 250,
            defaultLogoSize: 100,
          }),
        };
      }
      if (url === "/api/qr/generate") {
        lastPayload = JSON.parse(init?.body || "{}");
        return {
          ok: true,
          blob: async () => new Blob(["png-bytes"], {type: "image/png"}),
        };
      }
      throw new Error(`Endpoint inatteso: ${url}`);
    }));
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:qr-preview"),
      revokeObjectURL: vi.fn(),
    });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(<PDFSuiteApp/>);
    fireEvent.click(screen.getByTitle("QR Code Generator"));
    expect(screen.getByRole("heading", {level: 1, name: "QR Code Generator"})).not.toBeNull();

    // Seleziona il logo precaricato del Comune di Salò e inserisce un URL
    fireEvent.change(screen.getByLabelText("Inserisci il link"), {
      target: {value: "www.comune.salo.bs.it"},
    });
    fireEvent.click(screen.getByLabelText("Logo del Comune di Salò"));
    fireEvent.change(screen.getByLabelText("Dimensione QRCode"), {target: {value: "600"}});
    fireEvent.click(screen.getByRole("button", {name: "Genera QR Code"}));

    await waitFor(() => expect(screen.getByAltText("Anteprima QR Code generato")).not.toBeNull());
    expect(lastPayload).toMatchObject({
      url: "www.comune.salo.bs.it",
      qrSize: 600,
      logoSource: "preloaded",
      logoSize: 100,
    });
    expect(screen.getByRole("button", {name: "✓ QR Code generato"})).not.toBeNull();

    // Modifica un parametro dopo la generazione -> pulsante diventa "Riaggiorna anteprima"
    fireEvent.change(screen.getByLabelText("Dimensione Logo"), {target: {value: "130"}});
    expect(screen.getByRole("button", {name: "Riaggiorna anteprima"})).not.toBeNull();

    // Download PNG abilitato
    const saveBtn = screen.getByRole("button", {name: "Salva QRCode (.png)"}) as HTMLButtonElement;
    expect(saveBtn.disabled).toBe(false);
    fireEvent.click(saveBtn);
  });
});
