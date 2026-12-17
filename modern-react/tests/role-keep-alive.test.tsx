// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {PDFSuiteApp} from "../src/App";
import {RoleKeepAliveHost} from "../src/RoleKeepAliveHost";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function createTrasparenzaFetchMock(options?: {
  onAnalyze?: () => Promise<{
    ok: boolean;
    json: () => Promise<Record<string, unknown>>;
  }>;
}) {
  let configCalls = 0;
  let instructionsCalls = 0;
  let lastUploadSlot = "";
  let lastInspectSlot = "";
  let lastAnalyzeSlot = "";
  let lastRedactSlot = "";
  let calCalls = 0;

  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/network/status" || url.startsWith("/api/network/status?")) {
      return {ok: true, json: async () => ({online: true})};
    }
    if (url === "/api/config/operator") {
      return {
        ok: true,
        json: async () => ({
          first_name: "Mario",
          last_name: "Rossi",
          email: "mario.rossi@comune.salo.bs.it",
          full_name: "Mario Rossi",
          configured: true,
        }),
      };
    }
    if (url === "/api/startup/safety") {
      return {
        ok: true,
        json: async () => ({
          paths: {valid: true, checked: [], missing: [], suspendedSyncTargets: []},
          versionPolicy: {currentVersion: "0.15.7-beta.1", minRequiredVersion: "0.1.0", blocked: false, source: "local", reason: ""},
          migration: {ranNow: false, migratedToVersion: "0.15.7-beta.1", scannedCount: 0, migratedCount: 0, spacesNormalized: 0, auditFallbacksAdded: 0, errors: []},
          legacyResidues: {archiveFolderName: "_archivio_obsoleti", items: [], pending: [], count: 0, pendingCount: 0},
        }),
      };
    }
    if (url === "/api/config/ai") {
      configCalls += 1;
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
      instructionsCalls += 1;
      return {
        ok: true,
        json: async () => ({content: "# Base Normativa", customized: false}),
      };
    }
    if (url === "/api/upload") {
      const hdrs = init?.headers as Record<string, string> | undefined;
      lastUploadSlot = hdrs?.["X-Doc-Slot"] || "default";
      const pdfName = decodeURIComponent(hdrs?.["X-Pdf-Name"] || "documento.pdf");
      return {ok: true, json: async () => ({filename: pdfName, pages: 2, signatureFlag: 0})};
    }
    if (url === "/api/trasparenza/inspect") {
      const body = JSON.parse(String(init?.body || "{}"));
      lastInspectSlot = body.slot || "default";
      return {
        ok: true,
        json: async () => ({
          filename: "determina_trasparenza.pdf",
          pages: 2,
          signatureFlag: 0,
          pdfa: {
            isPdfa: false,
            declaredPdfa: false,
            part: null,
            conformance: null,
            label: "PDF standard",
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
      const body = JSON.parse(String(init?.body || "{}"));
      lastAnalyzeSlot = body.slot || "default";
      if (options?.onAnalyze) return options.onAnalyze();
      return {
        ok: true,
        json: async () => ({
          analysis: "## Esito\nPubblicazione obbligatoria ex art. 26.",
          model: "gemini-4-hydrogen",
          truncated: false,
          multimodal: [],
          warnings: [],
        }),
      };
    }
    if (url === "/api/ai/activity") {
      return {
        ok: true,
        json: async () => ({
          active: true,
          role: "trasparenza",
          action: "Analisi normativa",
          provider: "Google Gemini",
          model: "gemini-4-hydrogen",
          phase: "Analisi normativa in corso…",
          attempt: 1,
          totalPlanned: 1,
          steps: ["Lettura atto"],
        }),
      };
    }
    if (url === "/api/redact") {
      const body = JSON.parse(String(init?.body || "{}"));
      lastRedactSlot = body.slot || "default";
      return {
        ok: true,
        headers: {get: () => "application/pdf"},
        blob: async () => new Blob(["%PDF-1.7 redacted"], {type: "application/pdf"}),
      };
    }
    if (url === "/api/qr/status") {
      return {ok: true, json: async () => ({available: true, preloadedLogo: false})};
    }
    if (url === "/api/calendar/state") {
      calCalls += 1;
      return {
        ok: true,
        json: async () => ({
          configured: true,
          exists: true,
          writable: true,
          config: {rootDir: "C:\\Cal", filePrefix: "Cal_", autoExport: false, docTitle: "Cal", docSubtitle: "", docBanner: "", entityName: "Comune"},
          dataDir: "C:\\Cal\\_dati_calendario",
          events: [],
          spaces: [],
          meta: {entityName: "Comune", title: "Cal", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
          conflicts: [],
          exportFiles: [],
        }),
      };
    }
    return {ok: true, json: async () => ({})};
  });

  return {
    fetchMock,
    getStats: () => ({
      configCalls,
      instructionsCalls,
      lastUploadSlot,
      lastInspectSlot,
      lastAnalyzeSlot,
      lastRedactSlot,
      calCalls,
    }),
  };
}

describe("persistenza selettiva (keep-alive) per le Funzioni", () => {
  it("mantiene stato, bozza chat e sotto-strumento Oscura dati in Trasparenza senza double-fetch mentre gli strumenti standalone fanno unmount", async () => {
    const {fetchMock, getStats} = createTrasparenzaFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<PDFSuiteApp/>);

    // 1. Apri la Funzione Trasparenza e carica un PDF
    fireEvent.click(screen.getByTitle("Trasparenza"));
    const file = new File(["%PDF-1.7 determina"], "determina_trasparenza.pdf", {type: "application/pdf"});
    Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7 determina").buffer});
    fireEvent.change(screen.getByLabelText("Carica PDF atto per Trasparenza"), {target: {files: [file]}});
    await waitFor(() => expect(screen.getByText(/NON PDF\/A/i)).not.toBeNull());
    expect(getStats().lastUploadSlot).toBe("trasparenza");
    expect(getStats().lastInspectSlot).toBe("trasparenza");

    // Compila una bozza nella chat di Trasparenza
    const chatInput = screen.getByLabelText("Domanda per l'assistente Trasparenza") as HTMLInputElement;
    fireEvent.change(chatInput, {target: {value: "Bozza domanda non inviata"}});
    expect(chatInput.value).toBe("Bozza domanda non inviata");

    // Apri il sotto-strumento interno Oscura dati e disattiva il suggerimento CF
    fireEvent.click(screen.getByRole("button", {name: /Apri in Oscura dati \(1 suggerimenti\)/i}));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Oscura dati sensibili"})).not.toBeNull());
    expect(screen.getByText("RSSMRA85H12F205Y")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: "Escludi suggerimento CF"}));
    expect(screen.getByText(/0 oscuramenti attivi \(1 esclusi\)/i)).not.toBeNull();

    // 2. Passa allo Strumento standalone QR Code Generator (e poi Oscura dati standalone e Calendario)
    fireEvent.click(screen.getByTitle("QR Code Generator"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "QR Code Generator"})).not.toBeNull());
    // Verifica che Oscura dati nascosto dentro Trasparenza non intercetti scorciatoie da tastiera (Ctrl+Z)
    fireEvent.keyDown(window, {key: "z", ctrlKey: true});
    const qrInput = screen.getByPlaceholderText(/https:\/\/www\.comune/i) as HTMLInputElement;
    fireEvent.change(qrInput, {target: {value: "https://comune.salo.bs.it/prova"}});
    expect(qrInput.value).toBe("https://comune.salo.bs.it/prova");

    // Verifica che Oscura dati standalone nella sidebar si apra pulito (senza il documento di Trasparenza)
    fireEvent.click(screen.getByTitle("Oscura dati"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Oscura dati sensibili"})).not.toBeNull());
    const standaloneToolPage = document.querySelector("main.main > .tool-page");
    expect(standaloneToolPage).not.toBeNull();
    expect(standaloneToolPage?.textContent).not.toContain("RSSMRA85H12F205Y");
    expect(standaloneToolPage?.querySelector(".tool-upload")).not.toBeNull();

    // Torna al QR Code Generator standalone: essendo standalone (NON keep-alive) il campo e stato azzerato
    fireEvent.click(screen.getByTitle("QR Code Generator"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "QR Code Generator"})).not.toBeNull());
    expect((screen.getByPlaceholderText(/https:\/\/www\.comune/i) as HTMLInputElement).value).toBe("");

    // Apri e chiudi Calendario (standalone, smontato correttamente al cambio scheda)
    fireEvent.click(screen.getByTitle("Calendario"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Calendario"})).not.toBeNull());
    const calCallsFirst = getStats().calCalls;
    expect(calCallsFirst).toBeGreaterThanOrEqual(1);

    // 3. Torna a Trasparenza: deve ritrovare il sotto-strumento interno Oscura dati esattamente com'era (0 oscuramenti attivi)
    //    e tornando alla vista principale Trasparenza deve ritrovare bozza chat e nessun double-fetch!
    fireEvent.click(screen.getByTitle("Trasparenza"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Oscura dati sensibili"})).not.toBeNull());
    expect(screen.getByText("RSSMRA85H12F205Y")).not.toBeNull();
    expect(screen.getByText(/0 oscuramenti attivi \(1 esclusi\)/i)).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "← Torna a Trasparenza"}));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Assistente Trasparenza PA"})).not.toBeNull());
    expect((screen.getByLabelText("Domanda per l'assistente Trasparenza") as HTMLInputElement).value).toBe("Bozza domanda non inviata");

    // Nessun double-fetch di config/instructions al ritorno
    expect(getStats().configCalls).toBe(1);
    expect(getStats().instructionsCalls).toBe(1);
  });

  it("completa in background la chiamata AI avviata in Trasparenza e mostra l'indicatore di attivita nella barra laterale", async () => {
    let resolveAnalyze!: (value: {ok: boolean; json: () => Promise<Record<string, unknown>>}) => void;
    const analyzePromise = new Promise<{ok: boolean; json: () => Promise<Record<string, unknown>>}>(resolve => {
      resolveAnalyze = resolve;
    });

    const {fetchMock, getStats} = createTrasparenzaFetchMock({
      onAnalyze: () => analyzePromise,
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<PDFSuiteApp/>);
    fireEvent.click(screen.getByTitle("Trasparenza"));
    const file = new File(["%PDF-1.7 determina"], "determina_trasparenza.pdf", {type: "application/pdf"});
    Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7 determina").buffer});
    fireEvent.change(screen.getByLabelText("Carica PDF atto per Trasparenza"), {target: {files: [file]}});
    await waitFor(() => expect(screen.getByText(/NON PDF\/A/i)).not.toBeNull());

    // Avvia l'analisi AI (resta pendente)
    fireEvent.click(screen.getByRole("button", {name: "Avvia analisi AI"}));
    await waitFor(() => expect(screen.getByText(/AI in esecuzione/i)).not.toBeNull());
    expect(getStats().lastAnalyzeSlot).toBe("trasparenza");

    // Passa a uno strumento standalone mentre l'AI e in esecuzione: appare l'indicatore nella sidebar accanto a Trasparenza
    fireEvent.click(screen.getByTitle("QR Code Generator"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "QR Code Generator"})).not.toBeNull());
    expect(screen.getByRole("status", {name: /Attività in corso in Trasparenza/i})).not.toBeNull();

    // La chiamata AI termina mentre l'utente e altrove: l'indicatore sparisce
    resolveAnalyze({
      ok: true,
      json: async () => ({
        analysis: "## 1. Esito completato in background\nPubblicazione completata.",
        model: "gemini-4-hydrogen",
        truncated: false,
        multimodal: [],
        warnings: [],
      }),
    });
    await waitFor(() => expect(screen.queryByRole("status", {name: /Attività in corso in Trasparenza/i})).toBeNull());

    // Rientrando in Trasparenza il risultato dell'analisi AI e gia pronto
    fireEvent.click(screen.getByTitle("Trasparenza"));
    await waitFor(() => expect(screen.getByText(/Esito completato in background/i)).not.toBeNull());
  });

  it("estende automaticamente il keep-alive a tutte le Funzioni aperte lasciando montati i pane quando si passa ad altri ruoli o strumenti standalone", async () => {
    const {fetchMock} = createTrasparenzaFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<PDFSuiteApp/>);

    fireEvent.click(screen.getByTitle("Trasparenza"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Assistente Trasparenza PA"})).not.toBeNull());

    fireEvent.click(screen.getByTitle("Affidamenti diretti < 5k"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Affidamenti diretti < 5k"})).not.toBeNull());

    fireEvent.click(screen.getByTitle("Gestione spazi"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Gestione spazi"})).not.toBeNull());

    fireEvent.click(screen.getByTitle("QR Code Generator"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "QR Code Generator"})).not.toBeNull());

    const host = document.querySelector('[data-keep-alive-group="functions"]');
    expect(host).not.toBeNull();
    const traspPane = host?.querySelector('[data-role-pane="trasparenza"]') as HTMLElement | null;
    const affidPane = host?.querySelector('[data-role-pane="affidamenti5k"]') as HTMLElement | null;
    const spaziPane = host?.querySelector('[data-role-pane="spazi"]') as HTMLElement | null;
    expect(traspPane).not.toBeNull();
    expect(affidPane).not.toBeNull();
    expect(spaziPane).not.toBeNull();
    expect(traspPane?.hidden).toBe(true);
    expect(affidPane?.hidden).toBe(true);
    expect(spaziPane?.hidden).toBe(true);
    expect(traspPane?.style.display).toBe("none");
    expect(affidPane?.style.display).toBe("none");
    expect(spaziPane?.style.display).toBe("none");

    fireEvent.click(screen.getByTitle("Affidamenti diretti < 5k"));
    expect(affidPane?.hidden).toBe(false);
    expect(affidPane?.style.display).toBe("");
    expect(traspPane?.hidden).toBe(true);
    expect(spaziPane?.hidden).toBe(true);
  });

  it("collega RoleKeepAliveHost dinamicamente al registro Funzioni futuro ed esclude eventuali ID standalone", () => {
    const mountCounts: Record<string, number> = {};

    function FutureFunctionPane({id}: {id: string}) {
      const [draft, setDraft] = React.useState("");
      React.useEffect(() => {
        mountCounts[id] = (mountCounts[id] || 0) + 1;
      }, [id]);
      return (
        <div>
          <input
            aria-label={`Bozza ${id}`}
            value={draft}
            onChange={e => setDraft(e.target.value)}
          />
        </div>
      );
    }

    const dynamicFunctions = [{id: "trasparenza"}, {id: "futura_funzione"}] as const;
    const mounted = ["futura_funzione", "trasparenza", "pdfa", "ocr", "edit-pdf", "qr"];
    const renderRole = (role: string) => <FutureFunctionPane id={role}/>;

    const {rerender} = render(
      <RoleKeepAliveHost
        functions={dynamicFunctions}
        activeRole="futura_funzione"
        mountedRoles={mounted}
        renderRole={renderRole}
      />,
    );

    const input = screen.getByLabelText("Bozza futura_funzione") as HTMLInputElement;
    fireEvent.change(input, {target: {value: "Bozza futura funzione"}});
    expect(mountCounts.futura_funzione).toBe(1);
    expect(document.querySelector('[data-role-pane="pdfa"]')).toBeNull();
    expect(document.querySelector('[data-role-pane="ocr"]')).toBeNull();
    expect(document.querySelector('[data-role-pane="edit-pdf"]')).toBeNull();
    expect(document.querySelector('[data-role-pane="qr"]')).toBeNull();

    rerender(
      <RoleKeepAliveHost
        functions={dynamicFunctions}
        activeRole="trasparenza"
        mountedRoles={mounted}
        renderRole={renderRole}
      />,
    );
    rerender(
      <RoleKeepAliveHost
        functions={dynamicFunctions}
        activeRole={null}
        mountedRoles={mounted}
        renderRole={renderRole}
      />,
    );
    rerender(
      <RoleKeepAliveHost
        functions={dynamicFunctions}
        activeRole="futura_funzione"
        mountedRoles={mounted}
        renderRole={renderRole}
      />,
    );

    expect((screen.getByLabelText("Bozza futura_funzione") as HTMLInputElement).value).toBe("Bozza futura funzione");
    expect(mountCounts.futura_funzione).toBe(1);
  });

  it("sblocca Manifestazioni, mostra alert eventi condivisi, 3 card strumenti e mantiene keep-alive del Calendario interno", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url === "/api/network/status" || url.startsWith("/api/network/status?")) {
        return {ok: true, json: async () => ({online: true})};
      }
      if (url === "/api/config/operator") {
        return {
          ok: true,
          json: async () => ({
            first_name: "Mario",
            last_name: "Rossi",
            email: "mario.rossi@comune.salo.bs.it",
            full_name: "Mario Rossi",
            configured: true,
          }),
        };
      }
      if (url === "/api/startup/safety") {
        return {ok: true, json: async () => ({})};
      }
      if (url === "/api/config/dashboard") {
        return {ok: true, json: async () => ({})};
      }
      if (url === "/api/qr/status") {
        return {ok: true, json: async () => ({available: true, preloadedLogo: false})};
      }
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            config: {rootDir: "C:\\Cal", filePrefix: "Cal_", autoExport: false, docTitle: "Cal", docSubtitle: "", docBanner: "", entityName: "Comune"},
            dataDir: "C:\\Cal\\_dati_calendario",
            events: [
              {
                id: "evt_manif_draft",
                title: "Sagra d'estate",
                description: "",
                startDate: "2099-07-10",
                endDate: "2099-07-10",
                startTime: "",
                endTime: "",
                openingTime: "",
                space: "Piazza Vittoria",
                spaceColor: "#00e600",
                backupSpace: "",
                category: "evento",
                domain: "manifestazioni",
                status: "da_confermare",
                organizer: "",
                ancRequested: true,
                ancNotified: false,
                missingFields: ["Note interne ufficio"],
                serviceNote: "ANC",
                internalNotes: "",
                updatedAt: "2026-12-15T10:00:00",
              },
            ],
            spaces: [{id: "sp_1", name: "Piazza Vittoria", color: "#00e600", domain: "manifestazioni", checkConflicts: true}],
            meta: {entityName: "Comune", title: "Cal", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [
              {
                date: "2099-07-10",
                space: "Piazza Vittoria",
                severity: "conflict",
                eventIds: ["evt_manif_draft", "evt_manif_2"],
                titles: ["Sagra d'estate", "Mercato serale"],
                message: "2099-07-10 · Piazza Vittoria: sovrapposizione",
              },
            ],
            exportFiles: [],
          }),
        };
      }
      return {ok: true, json: async () => ({})};
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<PDFSuiteApp/>);

    // 1. Sidebar & Dashboard: Manifestazioni sbloccata
    const manifSidebarBtn = screen.getByTitle("Manifestazioni");
    expect(manifSidebarBtn.classList.contains("roleLocked")).toBe(false);
    expect(screen.getByRole("button", {name: /Apri Manifestazioni/i})).not.toBeNull();

    // 2. Apri Manifestazioni: mostra il riquadro alert disattivato + le pillole/conflitti del Calendario (senza doppioni) + le 3 card strumenti
    fireEvent.click(manifSidebarBtn);
    await waitFor(() => expect(screen.getByRole("heading", {level: 1, name: "Manifestazioni"})).not.toBeNull());
    await waitFor(() => expect(screen.getByRole("button", {name: /^⏳ 1 evento da confermare/i})).not.toBeNull());
    expect(screen.getByText(/Sezione alert non ancora attiva: sarà dedicata a scadenze, promemoria adempimenti SIAE/i)).not.toBeNull();
    expect(screen.getByRole("button", {name: /^📣 1 evento ANC da notificare/i})).not.toBeNull();
    expect(screen.getByRole("button", {name: /^⚠ 1 evento con dati mancanti/i})).not.toBeNull();
    expect(document.querySelectorAll('[data-role-pane="manifestazioni"] .dashAlertCard').length).toBe(0);

    const calToolCard = screen.getByRole("button", {name: /Calendario.*Apri Calendario/i});
    const statsCard = screen.getByRole("button", {name: /Statistiche.*Apri Statistiche/i}) as HTMLButtonElement;
    const organizeCard = screen.getByRole("button", {name: /Organizza e gestisci un evento/i}) as HTMLButtonElement;
    expect(calToolCard.disabled).toBe(false);
    expect(statsCard.disabled).toBe(false);
    expect(organizeCard.disabled).toBe(true);
    expect(statsCard.textContent).toContain("Attivo");
    expect(organizeCard.textContent).toContain("In sviluppo — Sezione bloccata");

    // 3. Apri Calendario interno dentro Manifestazioni e modifica stato (ricerca)
    fireEvent.click(calToolCard);
    await waitFor(() => expect(screen.getByRole("button", {name: "← Torna a Manifestazioni"})).not.toBeNull());
    const getEmbeddedSearch = () =>
      document.querySelector('[data-role-pane="manifestazioni"] [data-role-subtool="calendar"] input[aria-label="Cerca nel calendario"]') as HTMLInputElement;
    const innerSearch = getEmbeddedSearch();
    expect(innerSearch).not.toBeNull();
    fireEvent.change(innerSearch, {target: {value: "Sagra"}});
    expect(innerSearch.value).toBe("Sagra");

    // 4. Passa a QR Code Generator e al Calendario standalone in sidebar, poi torna a Manifestazioni
    fireEvent.click(screen.getByTitle("QR Code Generator"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "QR Code Generator"})).not.toBeNull());

    fireEvent.click(screen.getByTitle("Calendario"));
    await waitFor(() => expect(document.querySelector("main.main > .calWorkspace")).not.toBeNull());
    const standaloneSearch = document.querySelector('main.main > .calWorkspace input[aria-label="Cerca nel calendario"]') as HTMLInputElement;
    expect(standaloneSearch).not.toBeNull();
    expect(standaloneSearch.value).toBe("");

    fireEvent.click(screen.getByTitle("Manifestazioni"));
    await waitFor(() => expect(screen.getByRole("button", {name: "← Torna a Manifestazioni"})).not.toBeNull());
    expect(getEmbeddedSearch().value).toBe("Sagra");

    // 5. Torna alla vista principale di Manifestazioni senza smontare il Calendario interno
    fireEvent.click(screen.getByRole("button", {name: "← Torna a Manifestazioni"}));
    await waitFor(() => expect(screen.getByRole("heading", {level: 1, name: "Manifestazioni"})).not.toBeNull());
    const manifPane = document.querySelector('[data-role-pane="manifestazioni"]');
    const embeddedCalPane = manifPane?.querySelector('[data-role-subtool="calendar"]') as HTMLElement | null;
    expect(embeddedCalPane).not.toBeNull();
    expect(embeddedCalPane?.hidden).toBe(true);
    expect(embeddedCalPane?.style.display).toBe("none");

    // 6. Apri Statistiche interne, imposta un filtro persistente e verifica keep-alive tra sotto-strumenti e schede standalone
    fireEvent.click(screen.getByRole("button", {name: /Statistiche.*Apri Statistiche/i}));
    await waitFor(() => expect(screen.getByRole("heading", {level: 1, name: "Statistiche"})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: "Tutto lo storico"}));
    const titleInput = screen.getByLabelText("Titolo del report") as HTMLInputElement;
    fireEvent.change(titleInput, {target: {value: "Report KeepAlive 2099"}});

    // Passa al Calendario interno, poi a QR Code standalone, poi torna a Manifestazioni -> Statistiche
    fireEvent.click(screen.getByRole("button", {name: "Apri Calendario"}));
    await waitFor(() => expect(screen.getByRole("button", {name: "← Torna a Manifestazioni"})).not.toBeNull());
    fireEvent.click(screen.getByTitle("QR Code Generator"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "QR Code Generator"})).not.toBeNull());
    fireEvent.click(screen.getByTitle("Manifestazioni"));
    await waitFor(() => expect(screen.getByRole("button", {name: "← Torna a Manifestazioni"})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: "← Torna a Manifestazioni"}));
    await waitFor(() => expect(screen.getByRole("heading", {level: 1, name: "Manifestazioni"})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: /Statistiche.*Apri Statistiche/i}));
    await waitFor(() => expect(screen.getByRole("heading", {level: 1, name: "Statistiche"})).not.toBeNull());

    expect((screen.getByRole("button", {name: "Tutto lo storico"})).getAttribute("aria-pressed")).toBe("true");
    expect((screen.getByLabelText("Titolo del report") as HTMLInputElement).value).toBe("Report KeepAlive 2099");
  });

  it("azzera lo scroll al cambio vista e gestisce Termina e esci con conferma e reset sessione", async () => {
    const scrollSpy = vi.fn();
    vi.stubGlobal("scrollTo", scrollSpy);
    const {fetchMock} = createTrasparenzaFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<PDFSuiteApp/>);

    fireEvent.click(screen.getByTitle("Trasparenza"));
    await waitFor(() => expect(screen.getByRole("heading", {name: "Assistente Trasparenza PA"})).not.toBeNull());
    expect(screen.queryByRole("button", {name: /Cambia funzione/i})).toBeNull();
    expect(screen.getByRole("button", {name: "Termina e esci"})).not.toBeNull();
    expect(scrollSpy).toHaveBeenCalledWith({top: 0, left: 0, behavior: "auto"});

    const fileInput = screen.getByLabelText("Carica PDF atto per Trasparenza") as HTMLInputElement;
    const pdfFile = new File(["%PDF-1.4"], "atto_test.pdf", {type: "application/pdf"});
    Object.defineProperty(pdfFile, "arrayBuffer", {
      value: async () => new TextEncoder().encode("%PDF-1.4").buffer,
    });
    fireEvent.change(fileInput, {target: {files: [pdfFile]}});

    await waitFor(() => expect(screen.getByText("determina_trasparenza.pdf")).not.toBeNull());

    fireEvent.click(screen.getByRole("button", {name: "Termina e esci"}));
    await waitFor(() => expect(screen.getByRole("dialog")).not.toBeNull());
    expect(screen.getByText(/Terminare la sessione di Trasparenza\?/i)).not.toBeNull();

    const dialog = screen.getByRole("dialog");
    const confirmBtn = dialog.querySelector("button.btn.danger") as HTMLButtonElement;
    fireEvent.click(confirmBtn);

    await waitFor(() => expect(screen.queryByText("determina_trasparenza.pdf")).toBeNull());
    expect(screen.getByRole("heading", {name: "Assistente Trasparenza PA"})).not.toBeNull();
  });
});
