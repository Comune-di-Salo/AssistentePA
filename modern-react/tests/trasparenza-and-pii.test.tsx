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

describe("funzioni ufficio e barra laterale a 2 sezioni", () => {
  it("mostra 2 sezioni (Funzioni e Strumenti) nella barra laterale e permette di navigare tra le 5 funzioni e gli strumenti", () => {
    render(<PDFSuiteApp/>);
    const rail = screen.getByLabelText("Barra degli strumenti laterale");
    const functionsSection = screen.getByRole("region", {name: "Sezione Funzioni"});
    const toolsSection = screen.getByRole("region", {name: "Sezione Strumenti"});

    expect(rail.textContent).not.toContain("CONVERTI E PROTEGGI");
    expect(rail.textContent).not.toContain("DIVIDI DOCUMENTI");
    expect(rail.textContent).not.toContain("Tutti i ruoli");
    expect(functionsSection.textContent).toContain("FUNZIONI");

    expect(functionsSection.textContent).toContain("Trasparenza");
    expect(functionsSection.textContent).toContain("Affidamenti < 5k");
    expect(functionsSection.textContent).toContain("Gestione spazi");
    expect(functionsSection.textContent).toContain("Gestione palestre");
    expect(functionsSection.textContent).toContain("Manifestazioni");

    expect(toolsSection.textContent).toContain("Converti in PDF/A");
    expect(toolsSection.textContent).toContain("Oscura dati");
    expect(toolsSection.textContent).toContain("Edit PDF");
    expect(toolsSection.textContent).not.toContain("Dividi moduli");
    expect(toolsSection.textContent).not.toContain("Separa pagoPA");
    expect(toolsSection.textContent).not.toContain("Dividi per pagine");
    expect(toolsSection.textContent).toContain("QR Code Generator");
    expect(toolsSection.textContent).toContain("Calendario");
    expect(functionsSection.textContent).not.toContain("QR Code Generator");
    expect(functionsSection.textContent).not.toContain("Calendario");

    // Entra nelle funzioni in sviluppo: mostra il banner di blocco al posto degli strumenti associati
    fireEvent.click(screen.getByTitle("Affidamenti diretti < 5k"));
    expect(screen.getByRole("heading", {level: 1, name: /Affidamenti diretti < 5k/i})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Funzione Affidamenti diretti < 5k in sviluppo e attualmente bloccata/i})).not.toBeNull();
    expect(screen.getByText(/Funzione in sviluppo — attualmente bloccata/i)).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);
    expect(rail.textContent).toContain("FUNZIONE ATTIVA");
    expect(rail.textContent).not.toContain("Tutti i ruoli");

    // Passaggio diretto alle altre funzioni in sviluppo dalla sezione FUNZIONI della barra laterale
    fireEvent.click(screen.getByTitle("Gestione spazi"));
    expect(screen.getByRole("heading", {level: 1, name: "Gestione spazi"})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Funzione Gestione spazi in sviluppo e attualmente bloccata/i})).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);

    fireEvent.click(screen.getByTitle("Gestione palestre"));
    expect(screen.getByRole("heading", {level: 1, name: "Gestione palestre"})).not.toBeNull();
    expect(screen.getByRole("status", {name: /Funzione Gestione palestre in sviluppo e attualmente bloccata/i})).not.toBeNull();
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);

    // Passaggio a Manifestazioni (attiva): mostra avvisi eventi + 3 card strumenti (Calendario e Statistiche attivi, 1 bloccata)
    fireEvent.click(screen.getByTitle("Manifestazioni"));
    expect(screen.getByRole("heading", {level: 1, name: "Manifestazioni"})).not.toBeNull();
    expect(screen.getByRole("heading", {level: 2, name: "Avvisi e notifiche eventi"})).not.toBeNull();
    expect(screen.queryByRole("status", {name: /Funzione Manifestazioni in sviluppo e attualmente bloccata/i})).toBeNull();
    expect((screen.getByRole("button", {name: /Calendario.*Apri Calendario/i}) as HTMLButtonElement).disabled).toBe(false);
    expect((screen.getByRole("button", {name: /Statistiche.*Apri Statistiche/i}) as HTMLButtonElement).disabled).toBe(false);
    expect((screen.getByRole("button", {name: /Organizza e gestisci un evento/i}) as HTMLButtonElement).disabled).toBe(true);
    expect(document.querySelectorAll(".roleWorkspace .homeToolCard")).toHaveLength(0);

    // Apertura dello strumento Calendario dalla sezione STRUMENTI
    fireEvent.click(screen.getByTitle("Calendario"));
    expect(screen.getByRole("heading", {level: 1, name: "Calendario"})).not.toBeNull();

    // Passaggio diretto a Trasparenza dalla barra laterale (funzione attiva)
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
    fireEvent.click(screen.getByTitle("Trasparenza"));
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

describe("download modelli AI e OCR nelle Impostazioni", () => {
  it("trasforma il bottone in Downloading %, mostra le fasi, conferma OK e mantiene entrambi i modelli visibili con link repo", async () => {
    const openedUrls: string[] = [];
    vi.stubGlobal("open", vi.fn((url: string) => {
      openedUrls.push(url);
      return null;
    }));
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let uninstalledNer = false;

    let statusCall = 0;
    const baseStatus = {
      regexAvailable: true,
      nerRuntimeOk: true,
      nerAvailable: false,
      nerLoaded: false,
      nerModelDir: "C:\\Users\\test\\AppData\\Roaming\\Assistente PA\\models\\rizzo-pii-0.3B-v1.5.0",
      nerModelName: "rizzo-pii-0.3B-v1.5.0",
      nerRepoUrl: "https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B",
      ocrAvailable: false,
      ocrRuntimeOk: true,
      ocrPresets: [],
      ocrModelsDir: "C:\\Users\\test\\AppData\\Roaming\\Assistente PA\\models\\ocr",
      ocrRepoUrl: "https://huggingface.co/rizzoaiacademy/rizzo-ocr",
      downloads: {
        ner: {status: "idle", phase: "idle", progress: 0, message: "", error: "", steps: []},
        ocr: {status: "idle", phase: "idle", progress: 0, message: "", error: "", steps: []},
      },
      tags: [],
    };

    const nerDownloadingSteps = [
      {id: "prepare", label: "Preparazione cartella locale e connessione a Hugging Face", status: "done", detail: "Cartella locale pronta"},
      {id: "config", label: "Scaricamento configurazione e tokenizer", status: "done", detail: "4/4 file scaricati"},
      {id: "graph", label: "Scaricamento architettura modello ONNX", status: "done", detail: "model.onnx pronto"},
      {id: "weights", label: "Scaricamento pesi neurali (~1,2 GB)", status: "active", detail: "540 / 1210 MB"},
      {id: "verify", label: "Verifica integrità file e attivazione runtime ONNX", status: "pending", detail: ""},
    ];

    const nerCompletedSteps = nerDownloadingSteps.map(s => ({...s, status: "done"}));

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/config/ai") {
        return {
          ok: true,
          json: async () => ({
            hasApiKey: false,
            apiKeySource: "none",
            apiKeyMasked: "",
            geminiModels: ["gemini-4-hydrogen"],
            ocrMode: "auto",
            ocrPreset: "balanced",
            ocrRedactSeals: false,
            piiExcludedTags: [],
          }),
        };
      }
      if (url === "/api/pii/download-model") {
        return {
          ok: true,
          json: async () => ({
            status: "downloading",
            phase: "downloading",
            progress: 48,
            message: "Scaricamento pesi Rizzo PII: 540 / 1210 MB (48%)",
            error: "",
            steps: nerDownloadingSteps,
          }),
        };
      }
      if (url === "/api/pii/uninstall-model") {
        uninstalledNer = true;
        return {
          ok: true,
          json: async () => ({
            removed: true,
            message: "Modello AI Rizzo PII disinstallato dal computer.",
            status: {
              ...baseStatus,
              nerAvailable: false,
              nerCanUninstall: false,
              ocrAvailable: true,
              ocrCanUninstall: true,
              ocrPresets: ["balanced"],
            },
          }),
        };
      }
      if (url === "/api/pii/status") {
        statusCall += 1;
        if (statusCall === 1) {
          return {ok: true, json: async () => baseStatus};
        }
        if (statusCall === 2) {
          return {
            ok: true,
            json: async () => ({
              ...baseStatus,
              downloads: {
                ...baseStatus.downloads,
                ner: {
                  status: "downloading",
                  phase: "downloading",
                  progress: 48,
                  message: "Scaricamento pesi Rizzo PII: 540 / 1210 MB (48%)",
                  error: "",
                  steps: nerDownloadingSteps,
                },
              },
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            ...baseStatus,
            nerAvailable: true,
            ocrAvailable: true,
            ocrPresets: ["balanced"],
            downloads: {
              ner: {
                status: "completed",
                phase: "completed",
                progress: 100,
                message: "OK — Modello AI Rizzo PII installato e pronto all'uso.",
                error: "",
                steps: nerCompletedSteps,
              },
              ocr: {status: "idle", phase: "idle", progress: 0, message: "", error: "", steps: []},
            },
          }),
        };
      }
      throw new Error(`Endpoint inatteso: ${url}`);
    }));

    render(<PDFSuiteApp/>);
    fireEvent.click(screen.getByTitle("Impostazioni"));

    const dlBtn = await screen.findByRole("button", {name: /Scarica modello AI/i});
    fireEvent.click(dlBtn);

    // Il pulsante diventa subito "Downloading 48%" disabilitato e mostra le fasi
    const downloadingBtn = await screen.findByRole("button", {name: /Downloading 48%/i}) as HTMLButtonElement;
    expect(downloadingBtn.disabled).toBe(true);
    expect(screen.getByText(/Scaricamento pesi neurali \(~1,2 GB\)/i)).not.toBeNull();
    expect(screen.getByText("540 / 1210 MB")).not.toBeNull();

    // Al poll successivo completa: mostra OK e lascia entrambi i modelli visibili con stato Installato e link repo
    await waitFor(
      () => expect(screen.getAllByText(/Modello AI Rizzo PII installato e pronto all'uso\./i).length).toBeGreaterThanOrEqual(1),
      {timeout: 3000}
    );

    expect(screen.getByText("Modello neurale Rizzo PII 0.3B (ONNX CPU)")).not.toBeNull();
    expect(screen.getByText("Motore OCR scansioni (PaddleOCR PP-OCRv6 ONNX)")).not.toBeNull();
    expect(screen.getAllByText(/Installato/i).length).toBeGreaterThanOrEqual(2);

    const repoButtons = screen.getAllByRole("button", {name: /Vedi repo/i});
    expect(repoButtons).toHaveLength(2);
    fireEvent.click(repoButtons[0]);
    fireEvent.click(repoButtons[1]);
    expect(openedUrls).toEqual([
      "https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B",
      "https://huggingface.co/rizzoaiacademy/rizzo-ocr",
    ]);

    // Pulsante Disinstalla presente per entrambi i modelli installati: disinstalla il modello AI
    const uninstallButtons = screen.getAllByRole("button", {name: /^Disinstalla$/i});
    expect(uninstallButtons).toHaveLength(2);
    fireEvent.click(uninstallButtons[0]);

    await waitFor(() => expect(uninstalledNer).toBe(true));
    expect(await screen.findByRole("button", {name: /Scarica modello AI/i})).not.toBeNull();
    expect(screen.getAllByRole("button", {name: /^Disinstalla$/i})).toHaveLength(1);
    expect(screen.getByText(/Modello AI Rizzo PII disinstallato dal computer\./i)).not.toBeNull();
  });
});

describe("chiavi API multi-provider, stato AI e blocco offline", () => {
  it("permette di aggiungere più chiavi di provider diversi con nome rilevato dalla chiave e ordine fallback automatico/manuale", async () => {
    let apiKeys: Array<{id: string; provider: string; providerLabel: string; masked: string; source: "config"}> = [];
    let aiModels: string[] = [];
    let customized = false;

    const makePublicCfg = () => ({
      hasApiKey: apiKeys.length > 0,
      apiKeySource: apiKeys.length > 0 ? "config" : "none",
      apiKeyMasked: apiKeys[0]?.masked || "",
      apiKeys: [...apiKeys],
      aiModels: [...aiModels],
      aiModelsCustomized: customized,
      geminiModels: [...aiModels],
      ocrMode: "auto",
      ocrPreset: "balanced",
      ocrRedactSeals: false,
      piiExcludedTags: [],
    });

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: {method?: string; body?: string}) => {
      if (url.startsWith("/api/network/status")) {
        return {ok: true, json: async () => ({online: true})};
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
              ner: {status: "idle", progress: 0, message: "", error: "", steps: []},
              ocr: {status: "idle", progress: 0, message: "", error: "", steps: []},
            },
            tags: [],
          }),
        };
      }
      if (url === "/api/config/ai") {
        if (init?.method === "POST") {
          const body = JSON.parse(init.body || "{}");
          if (body.addApiKey) {
            const raw: string = body.addApiKey;
            if (raw.startsWith("AQ.")) {
              apiKeys.push({id: "k-gem", provider: "gemini", providerLabel: "Google Gemini", masked: "AQ.A…_fQQ", source: "config"});
              if (!customized) aiModels = [...aiModels, "gemini-4-hydrogen", "gemini-3.8-flash"];
            } else if (raw.startsWith("sk-ant-")) {
              apiKeys.push({id: "k-ant", provider: "anthropic", providerLabel: "Anthropic Claude", masked: "sk-a…7777", source: "config"});
              if (!customized) aiModels = [...aiModels, "claude-sonnet-4-5"];
            }
          }
          if (typeof body.aiModels === "string") {
            aiModels = body.aiModels.split(",").map((s: string) => s.trim()).filter(Boolean);
            customized = true;
          }
        }
        return {ok: true, json: async () => makePublicCfg()};
      }
      throw new Error(`Endpoint inatteso: ${url}`);
    }));

    render(<PDFSuiteApp/>);
    fireEvent.click(screen.getByTitle("Impostazioni"));

    // Nessun riferimento rigido a Gemini nel campo chiave
    const keyInput = await screen.findByLabelText("Nuova chiave API");
    expect((keyInput as HTMLInputElement).placeholder).toBe("Incolla una chiave API…");

    // 1a chiave: Google Gemini (AQ.…)
    fireEvent.change(keyInput, {target: {value: "AQ.Ab8RN6xyz_fQQ"}});
    expect(screen.getByText(/Provider rilevato automaticamente: Google Gemini/i)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: /Aggiungi chiave/i}));
    await waitFor(() => expect(screen.getByText("Chiave API Google Gemini (configurata: AQ.A…_fQQ)")).not.toBeNull());

    // 2a chiave: Anthropic Claude (sk-ant-…)
    fireEvent.change(screen.getByLabelText("Nuova chiave API"), {target: {value: "sk-ant-api03-999988887777"}});
    expect(screen.getByText(/Provider rilevato automaticamente: Anthropic Claude/i)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: /Aggiungi chiave/i}));
    await waitFor(() => expect(screen.getByText("Chiave API Anthropic Claude (configurata: sk-a…7777)")).not.toBeNull());

    // Ordine di fallback compilato automaticamente partendo dal primo inserito
    const fallbackInput = screen.getByLabelText("Ordine di fallback modelli AI") as HTMLInputElement;
    expect(fallbackInput.value).toBe("gemini-4-hydrogen, gemini-3.8-flash, claude-sonnet-4-5");

    // Modifica manuale dell'ordine di fallback
    fireEvent.change(fallbackInput, {target: {value: "claude-sonnet-4-5, gemini-4-hydrogen"}});
    fireEvent.click(screen.getByRole("button", {name: /Salva configurazione AI/i}));
    await waitFor(() => expect((screen.getByLabelText("Ordine di fallback modelli AI") as HTMLInputElement).value).toBe("claude-sonnet-4-5, gemini-4-hydrogen"));
  });

  it("blocca le funzioni che richiedono internet e mostra alert espliciti quando il PC è offline", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.startsWith("/api/network/status")) {
        return {ok: true, json: async () => ({online: false})};
      }
      if (url === "/api/config/ai") {
        return {
          ok: true,
          json: async () => ({
            hasApiKey: true,
            apiKeySource: "config",
            apiKeyMasked: "AQ.A…_fQQ",
            apiKeys: [{id: "k1", provider: "gemini", providerLabel: "Google Gemini", masked: "AQ.A…_fQQ", source: "config"}],
            aiModels: ["gemini-4-hydrogen"],
            aiModelsCustomized: false,
            geminiModels: ["gemini-4-hydrogen"],
            ocrMode: "auto",
            ocrPreset: "balanced",
            ocrRedactSeals: false,
            piiExcludedTags: [],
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
              ner: {status: "idle", progress: 0, message: "", error: "", steps: []},
              ocr: {status: "idle", progress: 0, message: "", error: "", steps: []},
            },
            tags: [],
          }),
        };
      }
      if (url === "/api/trasparenza/instructions") {
        return {ok: true, json: async () => ({content: "# Normativa", customized: false})};
      }
      if (url === "/api/upload") {
        return {ok: true, json: async () => ({filename: "atto.pdf", pages: 1, signatureFlag: 0})};
      }
      if (url === "/api/trasparenza/inspect") {
        return {
          ok: true,
          json: async () => ({
            filename: "atto.pdf",
            pages: 1,
            signatureFlag: 0,
            pdfa: {isPdfa: true, declaredPdfa: true, part: "2", conformance: "B", label: "PDF/A-2b", hasOutputIntent: true, hasSignatures: false, signatureFlag: 0, pages: 1, scannedPages: [], isScanned: false, needsConversion: false, summary: "OK"},
            pii: {suggestions: [], summary: {total: 0, enabled: 0, highRiskCount: 0, needsAnonymization: false, byTag: {}, pages: 1, scannedPages: [], ocrUsedPages: [], ocrAvailable: false, ocrMissingForScanned: false, modelUsed: false, modelAvailable: false, engineLabel: "Regex"}, tags: []},
          }),
        };
      }
      throw new Error(`Endpoint inatteso: ${url}`);
    }));

    render(<PDFSuiteApp/>);

    // Badge offline nell'header
    await waitFor(() => expect(screen.getByText(/Offline · Funzioni online disabilitate/i)).not.toBeNull());

    // In Impostazioni: alert offline e pulsanti download/aggiornamenti disabilitati
    fireEvent.click(screen.getByTitle("Impostazioni"));
    await waitFor(() => expect(screen.getByText(/Download dei modelli AI\/OCR disabilitato perché non c'è connessione a internet/i)).not.toBeNull());
    expect((screen.getByRole("button", {name: /Scarica modello AI/i}) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", {name: /Scarica OCR locale/i}) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", {name: /Controlla aggiornamenti/i}) as HTMLButtonElement).disabled).toBe(true);

    // In Trasparenza: caricamento e controlli locali funzionano, ma Analisi AI e Chat sono disabilitate con alert
    fireEvent.click(screen.getByTitle("Trasparenza"));
    const file = new File(["%PDF-1.7 atto"], "atto.pdf", {type: "application/pdf"});
    Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7 atto").buffer});
    fireEvent.change(screen.getByLabelText("Carica PDF atto per Trasparenza"), {target: {files: [file]}});

    await waitFor(() => expect(screen.getByText(/Analisi AI disabilitata:/i)).not.toBeNull());
    expect(screen.getByText(/Chat AI disabilitata:/i)).not.toBeNull();
    expect((screen.getByRole("button", {name: /Avvia analisi AI/i}) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByLabelText("Domanda per l'assistente Trasparenza") as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByRole("button", {name: "Invia"}) as HTMLButtonElement).disabled).toBe(true);
  });
});
