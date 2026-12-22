// @vitest-environment jsdom
import * as React from "react";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import {PDFSuiteApp} from "../src/App";
import pkg from "../package.json";

const memoryStorage = (() => {
  let store: Record<string, string> = {};
  return {
    getItem: (key: string) => (key in store ? store[key] : null),
    setItem: (key: string, value: string) => {store[key] = String(value);},
    removeItem: (key: string) => {delete store[key];},
    clear: () => {store = {};},
    key: (index: number) => Object.keys(store)[index] ?? null,
    get length() {return Object.keys(store).length;},
  };
})();

beforeEach(() => {
  Object.defineProperty(window, "localStorage", {value: memoryStorage, configurable: true});
  memoryStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  memoryStorage.clear();
});

describe("esperienza utente semplificata", () => {
  it("mostra la nuova Dashboard Home personalizzabile senza le vecchie card di lancio", async () => {
    const postBodies: Array<Record<string, unknown>> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/startup/safety") return {ok: true, json: async () => ({})};
      if (url === "/api/config/operator") {
        return {
          ok: true,
          json: async () => ({first_name: "Mario", last_name: "Rossi", email: "mario.rossi@comune.salo.bs.it", full_name: "Mario Rossi", configured: true}),
        };
      }
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            events: [
              {
                id: "evt_past_ignored",
                title: "Evento passato ignorato",
                description: "",
                startDate: "2020-01-10",
                endDate: "2020-01-10",
                startTime: "",
                endTime: "",
                openingTime: "",
                space: "Sala Provveditori",
                spaceColor: "#00e600",
                backupSpace: "",
                category: "evento",
                domain: "spazi",
                status: "da_confermare",
                organizer: "",
                ancRequested: true,
                ancNotified: false,
                missingFields: ["Note interne ufficio"],
                serviceNote: "",
                internalNotes: "",
                updatedAt: "2020-01-01T10:00:00",
              },
              {
                id: "evt_fut_draft",
                title: "Spettacolo futuro",
                description: "",
                startDate: "2099-06-10",
                endDate: "2099-06-10",
                startTime: "",
                endTime: "",
                openingTime: "",
                space: "Biblioteca Auditorium",
                spaceColor: "#e2e8f0",
                backupSpace: "",
                category: "evento",
                domain: "manifestazioni",
                status: "da_confermare",
                organizer: "",
                ancRequested: false,
                ancNotified: false,
                missingFields: ["Note interne ufficio"],
                serviceNote: "",
                internalNotes: "",
                updatedAt: "2026-12-13T10:00:00",
              },
              {
                id: "evt_fut_anc",
                title: "Concerto ANC futuro",
                description: "",
                startDate: "2099-06-15",
                endDate: "2099-06-15",
                startTime: "21:00",
                endTime: "23:00",
                openingTime: "",
                space: "Piazza Vittoria",
                spaceColor: "#e2e8f0",
                backupSpace: "",
                category: "evento",
                nature: "comunale",
                visibility: "pubblico",
                domain: "manifestazioni",
                status: "confermato",
                organizer: "Comune",
                ancRequested: true,
                ancNotified: false,
                missingFields: [],
                serviceNote: "",
                internalNotes: "",
                updatedAt: "2026-12-13T10:00:00",
              },
            ],
            conflicts: [
              {
                date: "2020-01-10",
                space: "Sala Provveditori",
                severity: "conflict",
                eventIds: ["evt_past_ignored", "evt_past_2"],
                titles: ["Passato 1", "Passato 2"],
                message: "2020-01-10 · Sala Provveditori: conflitto passato",
              },
              {
                date: "2099-06-20",
                space: "Biblioteca Auditorium",
                severity: "conflict",
                eventIds: ["evt_fut_1", "evt_fut_2"],
                titles: ["Evento A", "Evento B"],
                message: "2099-06-20 · Biblioteca Auditorium: sovrapposizione",
              },
            ],
            spaces: [],
            meta: {},
            exportFiles: [],
          }),
        };
      }
      if (url === "/api/config/dashboard") {
        if (init?.method === "POST") {
          const parsed = JSON.parse(String(init.body || "{}"));
          postBodies.push(parsed);
          return {ok: true, json: async () => parsed};
        }
        return {ok: true, json: async () => ({
          order: ["calendario", "trasparenza", "affidamenti5k", "spazi", "palestre", "manifestazioni"],
          hidden: [],
          sizes: {
            calendario: "normal",
            trasparenza: "normal",
            affidamenti5k: "normal",
            spazi: "normal",
            palestre: "normal",
            manifestazioni: "normal",
          },
        })};
      }
      return {ok: true, json: async () => ({})};
    }));

    const view = render(<PDFSuiteApp/>);
    expect(screen.getByRole("heading", {level: 1, name: "Dashboard"})).not.toBeNull();
    expect(view.container.querySelectorAll(".homeToolCard")).toHaveLength(0);
    expect(view.container.querySelectorAll(".roleCard")).toHaveLength(0);

    // Verifica pulsante Dashboard in cima alla barra laterale e accesso a strumenti/funzioni dalla sidebar
    expect(screen.getByTitle("Dashboard")).not.toBeNull();
    expect(screen.getByTitle("Converti in PDF/A")).not.toBeNull();
    expect(screen.getByTitle("Oscura dati")).not.toBeNull();
    expect(screen.getByTitle("Calendario")).not.toBeNull();

    // Verifica le 6 macro-sezioni: Calendario con avvisi reali futuri (no Lorem ipsum), altre 5 in sviluppo/bloccate
    const sections = view.container.querySelectorAll(".dashSection");
    expect(sections).toHaveLength(6);
    expect(screen.getByRole("heading", {level: 2, name: "Calendario ed Eventi"})).not.toBeNull();
    expect(screen.getByRole("heading", {level: 2, name: "Trasparenza"})).not.toBeNull();
    expect(screen.getByRole("heading", {level: 2, name: "Affidamenti < 5k"})).not.toBeNull();
    expect(screen.getByRole("heading", {level: 2, name: "Gestione spazi"})).not.toBeNull();
    expect(screen.getByRole("heading", {level: 2, name: "Gestione palestre"})).not.toBeNull();
    expect(screen.getByRole("heading", {level: 2, name: "Manifestazioni"})).not.toBeNull();
    expect(screen.queryAllByText(/Lorem ipsum/i)).toHaveLength(0);

    await waitFor(() => expect(screen.getByText("1 sovrapposizione sala rilevata")).not.toBeNull());
    expect(screen.getByText("1 evento da confermare")).not.toBeNull();
    expect(screen.getByText("1 evento ANC da notificare")).not.toBeNull();
    expect(screen.getByText("1 evento con dati mancanti")).not.toBeNull();
    expect(screen.queryByText(/Evento passato ignorato/i)).toBeNull();
    expect(screen.getAllByText(/In sviluppo — Sezione bloccata/i)).toHaveLength(5);

    // Personalizzazione vista: ridimensionamento, riordino e visibilità con persistenza locale + API
    fireEvent.click(screen.getByRole("button", {name: /Personalizza vista/i}));
    fireEvent.click(screen.getByRole("button", {name: "Dimensione Ampio per Calendario ed Eventi"}));
    expect(view.container.querySelector('[data-section-id="calendario"]')?.getAttribute("data-size")).toBe("wide");

    fireEvent.click(screen.getByRole("button", {name: "Sposta giù Calendario ed Eventi"}));
    const orderedIds = Array.from(view.container.querySelectorAll(".dashSection")).map(el => el.getAttribute("data-section-id"));
    expect(orderedIds[0]).toBe("trasparenza");
    expect(orderedIds[1]).toBe("calendario");

    fireEvent.click(screen.getByLabelText("Mostra sezione Manifestazioni"));
    expect(view.container.querySelectorAll(".dashSection")).toHaveLength(5);

    const savedLocal = JSON.parse(window.localStorage.getItem("assistente_pa_dashboard_prefs_v1") || "{}");
    expect(savedLocal.sizes.calendario).toBe("wide");
    expect(savedLocal.hidden).toContain("manifestazioni");
    expect(savedLocal.order[0]).toBe("trasparenza");
    await waitFor(() => expect(postBodies.length).toBeGreaterThanOrEqual(3));

    fireEvent.click(screen.getByRole("button", {name: /Ripristina predefiniti/i}));
    expect(view.container.querySelectorAll(".dashSection")).toHaveLength(6);
    expect(view.container.querySelector('[data-section-id="calendario"]')?.getAttribute("data-size")).toBe("normal");
  });

  it("apre Edit PDF dalla sidebar, mostra le 3 scelte e carica un PDF mostrando le miniature", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/startup/safety") return {ok: true, json: async () => ({})};
      if (url === "/api/config/operator") {
        return {
          ok: true,
          json: async () => ({first_name: "Mario", last_name: "Rossi", email: "mario.rossi@comune.salo.bs.it", full_name: "Mario Rossi", configured: true}),
        };
      }
      if (url === "/api/config/dashboard") return {ok: true, json: async () => ({})};
      if (url === "/api/calendar/state") return {ok: true, json: async () => ({configured: false, exists: false, events: [], conflicts: []})};
      if (url === "/api/startup/safety") return {ok: true, json: async () => ({})};
      calls.push(url);
      if (url === "/api/edit-pdf/upload") {
        return {
          ok: true,
          json: async () => ({
            docId: "doc_abc123",
            filename: "Documento.pdf",
            originalFilename: "Documento.pdf",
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
      throw new Error(`Richiesta inattesa: ${url}`);
    }));
    const view = render(<PDFSuiteApp/>);
    expect(screen.queryByTitle("Dividi moduli")).toBeNull();
    expect(screen.queryByTitle("Separa avvisi pagoPA")).toBeNull();
    expect(screen.queryByTitle("Dividi per pagine")).toBeNull();

    fireEvent.click(screen.getByTitle("Edit PDF"));
    expect(screen.getByRole("heading", {level: 1, name: "Edit PDF"})).not.toBeNull();
    expect(screen.getByRole("heading", {name: "Carica PDF da editare"})).not.toBeNull();
    expect(screen.getByRole("heading", {name: "Carica PagoPA da dividere"})).not.toBeNull();
    expect(screen.getByRole("heading", {name: "Genera PDF editabile"})).not.toBeNull();

    const file = new File(["%PDF-1.7"], "Documento.pdf", {type: "application/pdf"});
    Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7").buffer});
    fireEvent.change(screen.getByLabelText("Carica PDF da editare") as HTMLInputElement, {target: {files: [file]}});
    await waitFor(() => expect(view.container.querySelectorAll(".editpdf-thumb-card")).toHaveLength(2));
    expect(calls).toEqual(["/api/edit-pdf/upload"]);
    expect(screen.getByRole("tab", {name: /1\s*Unisci/i})).not.toBeNull();
    expect(screen.getByRole("tab", {name: /2\s*Dividi/i})).not.toBeNull();
    expect(screen.getByRole("tab", {name: /3\s*Scrivi/i})).not.toBeNull();
  });

  it("mostra lo stato del canale e la sezione aggiornamenti in Impostazioni", () => {
    const isBeta = /-(alpha|beta|rc)/i.test(pkg.version);
    render(<PDFSuiteApp/>);
    if (isBeta) {
      expect(screen.getAllByText("BETA").length).toBeGreaterThan(0);
      expect(screen.getAllByText(/Versione Beta/i).length).toBeGreaterThan(0);
    } else {
      expect(screen.queryByText("BETA")).toBeNull();
    }
    fireEvent.click(screen.getByTitle("Impostazioni"));
    expect(screen.getByRole("heading", {name: "Impostazioni e informazioni"})).not.toBeNull();
    expect(screen.getByRole("heading", {name: "Profilo Operatore"})).not.toBeNull();
    expect(screen.getByText(isBeta ? /Beta \(Test \/ Pre-release\)/i : /Stabile \(Produzione\)/i)).not.toBeNull();
    expect(screen.getByRole("button", {name: /Controlla aggiornamenti/i})).not.toBeNull();
  });

  it("mostra la modale guidata al primo avvio se il profilo operatore non è configurato e permette la modifica in Impostazioni", async () => {
    let profile = {first_name: "", last_name: "", email: "", full_name: "", configured: false};
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/config/dashboard") return {ok: true, json: async () => ({})};
      if (url === "/api/calendar/state") return {ok: true, json: async () => ({configured: false, exists: false, events: [], conflicts: []})};
      if (url === "/api/startup/safety") return {ok: true, json: async () => ({})};
      if (url === "/api/config/ai") {
        return {ok: true, json: async () => ({hasApiKey: false, apiKeySource: "none", apiKeyMasked: "", geminiModels: [], operatorProfile: profile})};
      }
      if (url === "/api/pii/status") return {ok: true, json: async () => ({downloads: {ner: {status: "idle"}, ocr: {status: "idle"}}})};
      if (url === "/api/config/operator") {
        if (init?.method === "POST") {
          const body = JSON.parse(String(init.body || "{}"));
          profile = {
            first_name: body.first_name,
            last_name: body.last_name,
            email: body.email,
            full_name: `${body.first_name} ${body.last_name}`.trim(),
            configured: true,
          };
          return {ok: true, json: async () => profile};
        }
        return {ok: true, json: async () => profile};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<PDFSuiteApp/>);
    await waitFor(() => expect(screen.getByRole("heading", {name: /Configura il tuo Profilo Operatore/i})).not.toBeNull());

    // Validazione email non valida
    fireEvent.change(screen.getByLabelText("Nome operatore"), {target: {value: "Elena"}});
    fireEvent.change(screen.getByLabelText("Cognome operatore"), {target: {value: "Verdi"}});
    fireEvent.change(screen.getByLabelText("Email operatore"), {target: {value: "email-sbagliata"}});
    fireEvent.click(screen.getByRole("button", {name: /Salva profilo e continua/i}));
    expect(screen.getByText(/indirizzo email valido/i)).not.toBeNull();

    // Salvataggio valido -> chiude la modale
    fireEvent.change(screen.getByLabelText("Email operatore"), {target: {value: "elena.verdi@comune.salo.bs.it"}});
    fireEvent.click(screen.getByRole("button", {name: /Salva profilo e continua/i}));
    await waitFor(() => expect(screen.queryByRole("heading", {name: /Configura il tuo Profilo Operatore/i})).toBeNull());

    // Modifica in Impostazioni
    fireEvent.click(screen.getByTitle("Impostazioni"));
    await waitFor(() => expect((screen.getByLabelText("Nome operatore impostazioni") as HTMLInputElement).value).toBe("Elena"));
    fireEvent.change(screen.getByLabelText("Cognome operatore impostazioni"), {target: {value: "Neri"}});
    fireEvent.click(screen.getByRole("button", {name: /Salva profilo operatore/i}));
    await waitFor(() => expect(screen.getByText(/Attivo: Elena Neri \(elena\.verdi@comune\.salo\.bs\.it\)/i)).not.toBeNull());
  });

  it("mostra la modale bloccante di aggiornamento obbligatorio solo quando richiesto e blocca la Dashboard", async () => {
    const installUpdate = vi.fn(async () => ({
      status: "downloading",
      currentVersion: "0.15.11",
      channel: "stable",
      remoteVersion: "0.15.14",
      updateRequired: true,
      progress: 42,
      message: "Download versione v0.15.14: 42%",
    }));
    const listenerRef: {current: ((state: any) => void) | null} = {current: null};
    (window as any).pdfSuiteDesktop = {
      getAppInfo: async () => ({
        version: "0.15.11",
        channel: "stable",
        displayName: "Assistente PA",
        repoUrl: "https://github.com/Comune-di-Salo/AssistentePA",
        releasesUrl: "https://github.com/Comune-di-Salo/AssistentePA/releases/latest",
        isPackaged: true,
        canUninstall: false,
        updateState: {
          status: "available",
          currentVersion: "0.15.11",
          channel: "stable",
          remoteVersion: "0.15.14",
          minRequiredVersion: "0.15.14-beta.1",
          updateRequired: true,
          progress: null,
          message: "",
        },
      }),
      checkForUpdates: async () => null,
      installUpdate,
      onUpdateState: (cb: (state: any) => void) => {
        listenerRef.current = cb;
        return () => { listenerRef.current = null; };
      },
    };
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/config/dashboard") return {ok: true, json: async () => ({})};
      if (url === "/api/config/operator") {
        return {ok: true, json: async () => ({first_name: "Mario", last_name: "Rossi", email: "mario.rossi@comune.salo.bs.it", full_name: "Mario Rossi", configured: true})};
      }
      if (url === "/api/startup/safety") return {ok: true, json: async () => ({})};
      return {ok: true, json: async () => ({})};
    }));

    try {
      render(<PDFSuiteApp/>);
      const alertDialog = await waitFor(() => screen.getByRole("alertdialog"));
      expect(within(alertDialog).getByRole("heading", {name: "Aggiornamento obbligatorio disponibile"})).not.toBeNull();
      expect(within(alertDialog).getByText(/migliorare la velocità di salvataggio ed evitare conflitti su SharePoint/i)).not.toBeNull();
      expect(within(alertDialog).getByText("v0.15.11")).not.toBeNull();
      expect(within(alertDialog).getByText("v0.15.14")).not.toBeNull();
      expect(screen.queryByRole("heading", {level: 1, name: "Dashboard"})).toBeNull();

      // Non chiudibile con Esc
      fireEvent.keyDown(window, {key: "Escape"});
      expect(screen.getByRole("alertdialog")).not.toBeNull();

      // Click sul pulsante unico avvia il download/installazione
      const btn = within(alertDialog).getByRole("button", {name: "Aggiorna ora e riavvia"});
      fireEvent.click(btn);
      await waitFor(() => expect(installUpdate).toHaveBeenCalledTimes(1));
      await waitFor(() => expect(within(alertDialog).getByText(/Download aggiornamento: 42%/i)).not.toBeNull());

      // Aggiornamento opzionale successivo non mostra la modale bloccante
      listenerRef.current?.({
        status: "available",
        remoteVersion: "0.15.15",
        updateRequired: false,
        progress: null,
      });
      await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
      expect(screen.getByRole("heading", {level: 1, name: "Dashboard"})).not.toBeNull();
    } finally {
      delete (window as any).pdfSuiteDesktop;
    }
  });

  it("mostra la modale bloccante quando la versione è inferiore a min_required_version", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/config/dashboard") return {ok: true, json: async () => ({})};
      if (url === "/api/config/operator") {
        return {ok: true, json: async () => ({first_name: "Mario", last_name: "Rossi", email: "mario.rossi@comune.salo.bs.it", full_name: "Mario Rossi", configured: true})};
      }
      if (url === "/api/startup/safety") {
        return {
          ok: true,
          json: async () => ({
            paths: {valid: true, checked: [], missing: [], suspendedSyncTargets: []},
            versionPolicy: {
              currentVersion: "0.15.0-beta.6",
              minRequiredVersion: "0.15.0-beta.7",
              blocked: true,
              source: "sharepoint",
              reason: "Nuovo schema eventi JSON obbligatorio.",
            },
            migration: {ranNow: false, migratedToVersion: "", scannedCount: 0, migratedCount: 0, spacesNormalized: 0, auditFallbacksAdded: 0, errors: []},
            legacyResidues: {archiveFolderName: "_archivio_obsoleti", items: [], pending: [], count: 0, pendingCount: 0},
          }),
        };
      }
      return {ok: true, json: async () => ({})};
    }));

    render(<PDFSuiteApp/>);
    await waitFor(() => expect(screen.getByRole("alertdialog")).not.toBeNull());
    expect(screen.getByRole("heading", {name: /Versione obsoleta: aggiornamento richiesto/i})).not.toBeNull();
    expect(screen.getByText(/v0\.15\.0-beta\.7/i)).not.toBeNull();
    expect(screen.getByText(/Nuovo schema eventi JSON obbligatorio/i)).not.toBeNull();
  });

  it("mostra la modale guidata per percorsi mancanti e salva i nuovi percorsi", async () => {
    let repairedPayload: any = null;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/config/dashboard") return {ok: true, json: async () => ({})};
      if (url === "/api/config/operator") {
        return {ok: true, json: async () => ({first_name: "Mario", last_name: "Rossi", email: "mario.rossi@comune.salo.bs.it", full_name: "Mario Rossi", configured: true})};
      }
      if (url === "/api/startup/safety") {
        return {
          ok: true,
          json: async () => ({
            paths: {
              valid: false,
              checked: [],
              missing: [
                {
                  key: "spaceReportsDir",
                  configKey: "spaceReportsDir",
                  syncTarget: "spaceReports",
                  label: "Cartella report sale",
                  path: "C:\\Vecchio\\ReportSale",
                  exists: false,
                  optional: true,
                  reason: "La cartella non esiste più.",
                },
              ],
              suspendedSyncTargets: ["spaceReports"],
            },
            versionPolicy: {currentVersion: "0.15.0-beta.7", minRequiredVersion: "0.15.0-beta.7", blocked: false, source: "local", reason: ""},
            migration: {ranNow: false, migratedToVersion: "0.15.0-beta.7", scannedCount: 0, migratedCount: 0, spacesNormalized: 0, auditFallbacksAdded: 0, errors: []},
            legacyResidues: {archiveFolderName: "_archivio_obsoleti", items: [], pending: [], count: 0, pendingCount: 0},
          }),
        };
      }
      if (url === "/api/startup/paths/repair" && init?.method === "POST") {
        repairedPayload = JSON.parse(String(init.body || "{}"));
        return {
          ok: true,
          json: async () => ({
            safety: {
              paths: {valid: true, checked: [], missing: [], suspendedSyncTargets: []},
              versionPolicy: {currentVersion: "0.15.0-beta.7", minRequiredVersion: "0.15.0-beta.7", blocked: false, source: "local", reason: ""},
              migration: {ranNow: false, migratedToVersion: "0.15.0-beta.7", scannedCount: 0, migratedCount: 0, spacesNormalized: 0, auditFallbacksAdded: 0, errors: []},
              legacyResidues: {archiveFolderName: "_archivio_obsoleti", items: [], pending: [], count: 0, pendingCount: 0},
            },
          }),
        };
      }
      return {ok: true, json: async () => ({})};
    }));

    render(<PDFSuiteApp/>);
    await waitFor(() => expect(screen.getByRole("heading", {name: /Cartelle configurate non trovate/i})).not.toBeNull());
    fireEvent.change(screen.getByLabelText("Nuovo percorso per Cartella report sale"), {
      target: {value: "C:\\SharePoint\\NuoviReportSale"},
    });
    fireEvent.click(screen.getByRole("button", {name: /Salva percorsi e riprendi/i}));
    await waitFor(() => expect(screen.queryByRole("heading", {name: /Cartelle configurate non trovate/i})).toBeNull());
    expect(repairedPayload).toEqual({spaceReportsDir: "C:\\SharePoint\\NuoviReportSale"});
  });

  it("mostra l'avviso per residui obsoleti su SharePoint con i pulsanti Sposta in _archivio_obsoleti e Ignora", async () => {
    let archivedCalled = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      if (url === "/api/config/dashboard") return {ok: true, json: async () => ({})};
      if (url === "/api/config/operator") {
        return {ok: true, json: async () => ({first_name: "Mario", last_name: "Rossi", email: "mario.rossi@comune.salo.bs.it", full_name: "Mario Rossi", configured: true})};
      }
      if (url === "/api/startup/safety") {
        return {
          ok: true,
          json: async () => ({
            paths: {valid: true, checked: [], missing: [], suspendedSyncTargets: []},
            versionPolicy: {currentVersion: "0.15.0-beta.7", minRequiredVersion: "0.15.0-beta.7", blocked: false, source: "local", reason: ""},
            migration: {ranNow: false, migratedToVersion: "0.15.0-beta.7", scannedCount: 0, migratedCount: 0, spacesNormalized: 0, auditFallbacksAdded: 0, errors: []},
            legacyResidues: {
              archiveFolderName: "_archivio_obsoleti",
              count: 1,
              pendingCount: 1,
              items: [
                {
                  path: "C:\\SharePoint\\Calendario\\Vecchio_Report.pdf",
                  normPath: "c:\\sharepoint\\calendario\\vecchio_report.pdf",
                  baseDir: "C:\\SharePoint\\Calendario",
                  relativePath: "Vecchio_Report.pdf",
                  name: "Vecchio_Report.pdf",
                  location: "Cartella principale",
                  itemType: "file",
                  kind: "legacy_root_export",
                  reason: "File obsoleto.",
                  size: 123,
                },
              ],
              pending: [
                {
                  path: "C:\\SharePoint\\Calendario\\Vecchio_Report.pdf",
                  normPath: "c:\\sharepoint\\calendario\\vecchio_report.pdf",
                  baseDir: "C:\\SharePoint\\Calendario",
                  relativePath: "Vecchio_Report.pdf",
                  name: "Vecchio_Report.pdf",
                  location: "Cartella principale",
                  itemType: "file",
                  kind: "legacy_root_export",
                  reason: "File obsoleto.",
                  size: 123,
                },
              ],
            },
          }),
        };
      }
      if (url === "/api/startup/legacy-residues/archive" && init?.method === "POST") {
        archivedCalled = true;
        return {
          ok: true,
          json: async () => ({
            archivedCount: 1,
            locked: [],
            safety: {
              paths: {valid: true, checked: [], missing: [], suspendedSyncTargets: []},
              versionPolicy: {currentVersion: "0.15.0-beta.7", minRequiredVersion: "0.15.0-beta.7", blocked: false, source: "local", reason: ""},
              migration: {ranNow: false, migratedToVersion: "0.15.0-beta.7", scannedCount: 0, migratedCount: 0, spacesNormalized: 0, auditFallbacksAdded: 0, errors: []},
              legacyResidues: {archiveFolderName: "_archivio_obsoleti", items: [], pending: [], count: 0, pendingCount: 0},
            },
          }),
        };
      }
      return {ok: true, json: async () => ({})};
    }));

    render(<PDFSuiteApp/>);
    await waitFor(() => expect(screen.getByRole("heading", {name: /Rilevati file o cartelle obsoleti/i})).not.toBeNull());
    expect(screen.getByText("Vecchio_Report.pdf")).not.toBeNull();
    expect(screen.getByRole("button", {name: "Ignora"})).not.toBeNull();
    const archiveBtn = screen.getByRole("button", {name: /Sposta in `_archivio_obsoleti`/i});
    fireEvent.click(archiveBtn);
    await waitFor(() => expect(screen.queryByRole("heading", {name: /Rilevati file o cartelle obsoleti/i})).toBeNull());
    expect(archivedCalled).toBe(true);
  });
});
