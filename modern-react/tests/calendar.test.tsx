// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import {CalendarTool} from "../src/CalendarTool";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const SAMPLE_SPACES = [
  {id: "sala_provveditori", name: "Sala Provveditori", color: "#00e600", textColor: "#0b2e13", domain: "spazi", checkConflicts: true},
  {id: "biblioteca_auditorium", name: "Biblioteca Auditorium", color: "#e81cff", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
  {id: "biblioteca_spazio_bimbi", name: "Biblioteca Spazio Bimbi", color: "#d946ef", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
  {id: "biblioteca_salotto_cultura", name: "Biblioteca Salotto Cultura", color: "#c026d3", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
  {id: "biblioteca_aula_corsi", name: "Biblioteca Aula Corsi", color: "#a21caf", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
  {id: "centro_sociale_sala_conferenze", name: "Centro Sociale Sala CONFERENZE", color: "#00d4ff", textColor: "#083344", domain: "spazi", checkConflicts: true},
  {id: "centro_sociale_palestra", name: "Centro Sociale Palestra", color: "#06b6d4", textColor: "#ffffff", domain: "palestre", checkConflicts: true},
];

describe("strumento Calendario condiviso SharePoint", () => {
  it("mostra la configurazione a cartella unica SharePoint e consente di collegarla", async () => {
    let configured = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured,
            exists: configured,
            writable: configured,
            config: {
              rootDir: configured ? "C:\\SharePoint\\Calendario" : "",
              filePrefix: "Calendario_Eventi",
              autoExport: true,
              docTitle: "CALENDARIO EVENTI",
              docSubtitle: "",
              docBanner: "BOZZA INTERNA UFFICIO – non divulgare",
              entityName: "Città di Salò",
            },
            dataDir: configured ? "C:\\SharePoint\\Calendario\\_dati_calendario" : "",
            events: [],
            spaces: SAMPLE_SPACES,
            meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            exportFiles: [],
          }),
        };
      }
      if (url === "/api/calendar/config" && opts?.method === "POST") {
        configured = true;
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            config: {
              rootDir: "C:\\SharePoint\\Calendario",
              filePrefix: "Calendario_Eventi",
              autoExport: true,
              docTitle: "CALENDARIO EVENTI",
              docSubtitle: "",
              docBanner: "BOZZA INTERNA UFFICIO – non divulgare",
              entityName: "Città di Salò",
            },
            dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
            events: [],
            spaces: SAMPLE_SPACES,
            meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            exportFiles: [],
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByText(/Collega la cartella SharePoint del tuo ufficio/i)).not.toBeNull());

    fireEvent.change(screen.getByLabelText("Percorso cartella SharePoint Calendario"), {
      target: {value: "C:\\SharePoint\\Calendario"},
    });
    fireEvent.click(screen.getByRole("button", {name: "Collega cartella"}));

    await waitFor(() => expect(screen.getByRole("button", {name: "+ Nuovo evento"})).not.toBeNull());
    expect(screen.getByRole("button", {name: /Importa calendari/i})).not.toBeNull();
    expect(screen.getByRole("button", {name: /Scarica calendario/i})).not.toBeNull();
    expect(screen.getByRole("button", {name: /Impostazioni/i})).not.toBeNull();
    expect(screen.getByRole("button", {name: /← Home/i})).not.toBeNull();
    expect(screen.queryByRole("button", {name: /Aggiorna i file SharePoint/i})).toBeNull();
    expect(screen.queryByRole("button", {name: /Cronologia backup/i})).toBeNull();
    expect(screen.queryByRole("button", {name: /Elimina tutti/i})).toBeNull();
    expect(screen.queryByText(/Modifica attiva/i)).toBeNull();
    expect(screen.queryByRole("link", {name: /Apri cartella/i})).toBeNull();
    expect(screen.queryByText(/Ultimo export:/i)).toBeNull();
    expect(screen.queryByRole("button", {name: "Ricarica"})).toBeNull();
  });

  it("visualizza eventi, conflitti sale, vista Tabella mese e permette creazione e aggiornamento export SharePoint", async () => {
    const today = new Date();
    const curMonthDate = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-15`;
    const events: any[] = [
      {
        id: "evt_1",
        title: "Corso Tema Cinema",
        description: "Laboratorio ragazzi",
        startDate: curMonthDate,
        endDate: curMonthDate,
        startTime: "17:00",
        endTime: "18:30",
        openingTime: "",
        space: "Biblioteca",
        spaceColor: "#e81cff",
        backupSpace: "",
        category: "evento",
        domain: "manifestazioni",
        status: "confermato",
        organizer: "",
        serviceNote: "ANC",
        internalNotes: "",
        updatedAt: "2026-12-09T15:00:00",
      },
    ];

    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {
        rootDir: "C:\\SharePoint\\Calendario",
        filePrefix: "Calendario_Eventi",
        autoExport: true,
        docTitle: "CALENDARIO EVENTI",
        docSubtitle: "2026 - 2027",
        docBanner: "BOZZA INTERNA UFFICIO – non divulgare",
        entityName: "Città di Salò",
      },
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: [...events],
      spaces: SAMPLE_SPACES,
      meta: {
        entityName: "Città di Salò",
        title: "CALENDARIO EVENTI",
        subtitle: "2026 - 2027",
        banner: "BOZZA INTERNA UFFICIO – non divulgare",
        lastUpdated: "2026-12-09T15:00:00",
        lastExported: "2026-12-09T15:00:00",
      },
      conflicts: [
        {
          date: "2027-02-03",
          space: "Biblioteca",
          severity: "conflict",
          eventIds: ["evt_1", "evt_2"],
          titles: ["Corso Tema Cinema", "Conferenza"],
          message: "2027-02-03 · Biblioteca: possibile sovrapposizione",
        },
      ],
      exportFiles: [],
    });

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events" && opts?.method === "POST") {
        const body = JSON.parse(String(opts.body || "{}"));
        const created = {
          ...body.event,
          id: "evt_new",
          spaceColor: "#00e600",
          updatedAt: "2026-12-09T15:10:00",
        };
        events.push(created);
        return {
          ok: true,
          json: async () => ({
            saved: [created],
            exportResult: {written: ["Calendario_Eventi.docx", "Calendario_Eventi.xlsx", "Calendario_Eventi.pdf"], locked: []},
            state: makeState(),
          }),
        };
      }
      if (url === "/api/calendar/export" && opts?.method === "POST") {
        return {
          ok: true,
          json: async () => ({
            exportResult: {written: ["Calendario_Eventi.docx", "Calendario_Eventi.xlsx", "Calendario_Eventi.pdf"], locked: []},
            state: makeState(),
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    // Di default si apre sulla tabella "Prossimi 30 giorni"
    await waitFor(() => expect(screen.getByRole("tab", {name: "Prossimi 30 giorni", selected: true})).not.toBeNull());
    expect(screen.getByText(/1 sovrapposizione sala rilevata/i)).not.toBeNull();
    // Barra superiore pulita: niente banner stato né pulsanti di export/sync globale sulla schermata principale
    expect(screen.queryByRole("link", {name: /Apri cartella/i})).toBeNull();
    expect(screen.queryByRole("button", {name: /↓ PDF uso interno/i})).toBeNull();

    // Verifica ordine schede: Prossimi 30 giorni -> Tabella mese -> Elenco -> Calendario
    const tabs = screen.getAllByRole("tab").map(el => el.textContent?.trim() || "");
    expect(tabs[0]).toBe("Prossimi 30 giorni");
    expect(tabs[1]).toBe("Tabella mese");
    expect(tabs[2]).toContain("Elenco");
    expect(tabs[3]).toBe("Calendario");

    // Passa alla vista Tabella mese e verifica evento di febbraio 2027 e nuove 6 colonne
    fireEvent.click(screen.getByRole("tab", {name: "Tabella mese"}));
    await waitFor(() => expect(screen.getByText("Corso Tema Cinema")).not.toBeNull());
    expect(screen.getByRole("columnheader", {name: "Data"})).not.toBeNull();
    expect(screen.getByRole("columnheader", {name: /Orario/i})).not.toBeNull();
    expect(screen.getByRole("columnheader", {name: /Evento, descrizione e luogo/i})).not.toBeNull();
    expect(screen.getByRole("columnheader", {name: "Tag"})).not.toBeNull();
    expect(screen.getByRole("columnheader", {name: "ANC"})).not.toBeNull();
    expect(screen.getByRole("columnheader", {name: "Note"})).not.toBeNull();
    expect(screen.getAllByText("ANC").length).toBeGreaterThanOrEqual(2);

    // Crea un nuovo evento testando il campo spazio con ricerca live + opzione Altro + avviso doppione
    fireEvent.click(screen.getByRole("button", {name: "+ Nuovo evento"}));
    fireEvent.change(screen.getByPlaceholderText(/Concerto di Natale/i), {
      target: {value: "Matrimonio Civile"},
    });

    const spaceInput = screen.getByLabelText("Spazio o sala evento");
    fireEvent.focus(spaceInput);
    fireEvent.change(spaceInput, {target: {value: "Biblioteca"}});
    expect(screen.getByRole("option", {name: /Biblioteca Auditorium/i})).not.toBeNull();
    expect(screen.getByRole("option", {name: /Biblioteca Spazio Bimbi/i})).not.toBeNull();
    expect(screen.getByRole("option", {name: /Biblioteca Salotto Cultura/i})).not.toBeNull();
    expect(screen.getByRole("option", {name: /Biblioteca Aula Corsi/i})).not.toBeNull();
    expect(screen.queryByRole("option", {name: /Centro Sociale Palestra/i})).toBeNull();

    // Scegli "Altro", inserisci un doppione -> deve avvisare che esiste già; nessuna opzione di salvataggio nel catalogo predefinito
    fireEvent.mouseDown(screen.getByRole("button", {name: /\+ Altro/i}));
    const otherInput = screen.getByLabelText("Specifica nuovo spazio Altro");
    fireEvent.change(otherInput, {target: {value: "Spazio Temporaneo Test"}});
    expect(screen.queryByLabelText(/Salva nel catalogo spazi condiviso/i)).toBeNull();
    expect(screen.getByText(/non viene aggiunto all'elenco predefinito/i)).not.toBeNull();
    fireEvent.change(otherInput, {target: {value: "sala dei provveditori"}});
    expect(screen.getByText(/esiste già nell'elenco come/i)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: /Usa «Sala Provveditori»/i}));

    // Compila ora inizio, ora fine e organizzatore obbligatori per stato Confermato
    fireEvent.change(screen.getByLabelText("Ora inizio"), {target: {value: "10:00"}});
    fireEvent.change(screen.getByLabelText("Ora fine"), {target: {value: "11:30"}});
    fireEvent.change(screen.getByLabelText("Organizzatore evento"), {target: {value: "Comune"}});

    fireEvent.click(screen.getByRole("button", {name: "Aggiungi evento"}));
    await waitFor(() => expect(screen.getByText(/aggiunto al calendario/i)).not.toBeNull());

    // Forza aggiornamento file SharePoint dalle Impostazioni
    fireEvent.click(screen.getByRole("button", {name: /Impostazioni/i}));
    await waitFor(() => expect(screen.getByRole("button", {name: /Aggiorna i file SharePoint/i})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: /Aggiorna i file SharePoint/i}));
    await waitFor(() => expect(screen.getAllByText(/Aggiornati in SharePoint: Calendario_Eventi\.docx/i).length).toBeGreaterThan(0));
  });

  it("gestisce gli eventi prolungati con fascia dedicata e orari Lun-Ven / Sabato / Domenica e festivi", async () => {
    const today = new Date();
    const startIso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    const endDate = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 20);
    const endIso = `${endDate.getFullYear()}-${String(endDate.getMonth() + 1).padStart(2, "0")}-${String(endDate.getDate()).padStart(2, "0")}`;

    let capturedPayload: any = null;
    const extEvent = {
      id: "evt_ext_1",
      title: "Mercatini di Natale",
      description: "",
      startDate: startIso,
      endDate: endIso,
      startTime: "",
      endTime: "",
      openingTime: "",
      extended: true,
      schedule: {
        weekday: {start: "15:00", end: "19:00"},
        saturday: {start: "10:00", end: "20:00"},
        holiday: {start: "10:00", end: "19:00"},
        exceptions: "25 dic chiuso",
      },
      space: "Piazza Vittoria",
      spaceColor: "#e2e8f0",
      backupSpace: "",
      category: "manifestazione",
      domain: "manifestazioni",
      status: "confermato",
      organizer: "",
      serviceNote: "",
      internalNotes: "",
      updatedAt: "2026-12-09T16:00:00",
    };

    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {
        rootDir: "C:\\SharePoint\\Calendario",
        filePrefix: "Calendario_Eventi",
        autoExport: true,
        docTitle: "CALENDARIO EVENTI",
        docSubtitle: "2026 - 2027",
        docBanner: "BOZZA INTERNA UFFICIO – non divulgare",
        entityName: "Città di Salò",
      },
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: [extEvent],
      spaces: SAMPLE_SPACES,
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "2026 - 2027", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [],
      duplicateCount: 0,
      exportFiles: [],
    });

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events" && opts?.method === "POST") {
        capturedPayload = JSON.parse(String(opts.body || "{}"));
        return {ok: true, json: async () => ({saved: [extEvent], exportResult: null, state: makeState()})};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByLabelText("Eventi prolungati attivi nel periodo")).not.toBeNull());
    expect(screen.getAllByText(/Lun–Ven 15:00–19:00 \| Sab 10:00–20:00 \| Dom e festivi 10:00–19:00/i).length).toBeGreaterThan(0);

    // Verifica editor 3 fasce orarie nel modale Nuovo evento
    fireEvent.click(screen.getByRole("button", {name: "+ Nuovo evento"}));
    fireEvent.change(screen.getByPlaceholderText(/Concerto di Natale/i), {target: {value: "Pista di pattinaggio"}});
    const dateInputs = document.querySelectorAll('input[type="date"]');
    fireEvent.change(dateInputs[0], {target: {value: startIso}});
    fireEvent.change(dateInputs[1], {target: {value: endIso}});
    fireEvent.click(screen.getByLabelText(/Evento prolungato \/ continuativo/i));
    fireEvent.change(screen.getByLabelText("Orario inizio Lun-Ven"), {target: {value: "15:00"}});
    fireEvent.change(screen.getByLabelText("Orario fine Lun-Ven"), {target: {value: "19:00"}});
    fireEvent.change(screen.getByLabelText("Orario inizio Sabato"), {target: {value: "10:00"}});
    fireEvent.change(screen.getByLabelText("Orario fine Sabato"), {target: {value: "20:00"}});
    // Spunta Richiesta ANC -> compare campo Note per ANC e i 4 tag rapidi
    fireEvent.click(screen.getByLabelText(/Richiesta ANC/i));
    expect(screen.getByRole("button", {name: "Solo apertura"})).not.toBeNull();
    expect(screen.getByRole("button", {name: "Solo chiusura"})).not.toBeNull();
    expect(screen.getByRole("button", {name: "Apertura e chiusura sala"})).not.toBeNull();
    expect(screen.getByRole("button", {name: "Presidio evento"})).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Note per ANC"), {target: {value: "Apertura pista ore 14:30"}});
    // Seleziona Organizzatore = Fondazione
    fireEvent.change(screen.getByLabelText("Organizzatore evento"), {target: {value: "Fondazione"}});
    fireEvent.click(screen.getByRole("button", {name: "Aggiungi evento"}));

    await waitFor(() => expect(capturedPayload).not.toBeNull());
    expect(capturedPayload.event.extended).toBe(true);
    expect(capturedPayload.event.schedule.weekday).toEqual({start: "15:00", end: "19:00"});
    expect(capturedPayload.event.schedule.saturday).toEqual({start: "10:00", end: "20:00"});
    expect(capturedPayload.event.ancRequested).toBe(true);
    expect(capturedPayload.event.ancNotes).toBe("Apertura pista ore 14:30");
    // Il pulsante Elimina tutti e la Cronologia backup sono spostati dentro Impostazioni (non sulla barra principale)
    expect(screen.queryByRole("button", {name: /Elimina tutti/i})).toBeNull();
    expect(screen.queryByRole("button", {name: /Cronologia backup/i})).toBeNull();
    fireEvent.click(screen.getByRole("button", {name: /Impostazioni/i}));
    await waitFor(() => expect(screen.getByRole("button", {name: /🗑 Elimina tutti/i})).not.toBeNull());
    expect(screen.getByRole("button", {name: /🕒 Cronologia backup/i})).not.toBeNull();
  });

  it("abilita Elimina tutti con backup 30gg e Time-Machine per ripristino ed eliminazione definitiva su tutti i canali", async () => {
    const sampleEv = {
      id: "evt_1",
      title: "Evento test",
      description: "",
      startDate: "2026-12-10",
      endDate: "2026-12-10",
      startTime: "10:00",
      endTime: "11:00",
      openingTime: "",
      space: "Sala Provveditori",
      spaceColor: "#00e600",
      backupSpace: "",
      category: "evento",
      domain: "spazi",
      status: "confermato",
      organizer: "",
      serviceNote: "",
      internalNotes: "",
      updatedAt: "2026-12-09T16:00:00",
    };
    let cleared = false;
    let trashSnaps: any[] = [];
    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: cleared ? [] : [sampleEv],
      spaces: SAMPLE_SPACES,
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [
        {
          date: "2020-05-10",
          space: "Sala Provveditori",
          severity: "conflict",
          eventIds: ["evt_past_ignored", "evt_past_2"],
          titles: ["Passato A", "Passato B"],
          message: "2020-05-10 · Sala Provveditori: conflitto passato",
        },
      ],
      duplicateCount: 0,
      exportFiles: [],
      trash: trashSnaps,
    });

    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events/clear" && opts?.method === "POST") {
        cleared = true;
        trashSnaps = [{
          id: "20261213-160000",
          createdAt: "2026-12-13T16:00:00",
          expiresAt: "2027-01-12T16:00:00",
          eventCount: 1,
          years: [2026],
          daysLeft: 30,
          eventsSummary: [{id: "evt_1", title: "Evento test", startDate: "2026-12-10", endDate: "2026-12-10", startTime: "10:00", space: "Sala Provveditori", status: "confermato"}],
        }];
        return {ok: true, json: async () => ({removedCount: 1, clearResult: {backup: trashSnaps[0], locked: []}, state: makeState()})};
      }
      if (url.startsWith("/api/calendar/trash/preview")) {
        return {ok: true, json: async () => ({snapshot: trashSnaps[0], events: trashSnaps[0].eventsSummary})};
      }
      if (url === "/api/calendar/trash/restore" && opts?.method === "POST") {
        cleared = false;
        return {ok: true, json: async () => ({result: {restoredCount: 1, skippedCount: 0}, exportResult: {written: ["Calendario_Eventi.xlsx"], locked: []}, state: makeState()})};
      }
      if (url === "/api/calendar/trash/delete" && opts?.method === "POST") {
        trashSnaps = [];
        return {ok: true, json: async () => ({result: {deleted: true}, exportResult: null, state: makeState()})};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    const settingsBtn = await waitFor(() => screen.getByRole("button", {name: /Impostazioni/i}));
    fireEvent.click(settingsBtn);
    const delAllBtn = await waitFor(() => screen.getByRole("button", {name: /🗑 Elimina tutti/i}));
    fireEvent.click(delAllBtn);
    await waitFor(() => expect(screen.getByText(/Calendario svuotato \(1 eventi rimossi\)/i)).not.toBeNull());

    // Apri Impostazioni -> verifica Ultimo backup + apri Time-Machine e ripristina snapshot
    fireEvent.click(screen.getByRole("button", {name: /Impostazioni/i}));
    const settingsDialog = await waitFor(() => screen.getByRole("dialog", {name: /Cartella SharePoint, Export e Spazi/i}));
    expect(within(settingsDialog).getByText(/Ultimo backup:/i)).not.toBeNull();
    expect(within(settingsDialog).getByText(/13\/12\/2026 16:00/)).not.toBeNull();
    expect(within(settingsDialog).getAllByRole("button", {name: /Elimina tutti/i})).toHaveLength(1);
    fireEvent.click(within(settingsDialog).getByRole("button", {name: /🕒 Cronologia backup \(1\)/i}));
    await waitFor(() => expect(screen.getByText(/Snapshot del 13\/12\/2026 16:00:00/i)).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: /↺ Ripristina questo backup/i}));
    await waitFor(() => expect(screen.getByText(/Ripristinati 1 eventi dal backup/i)).not.toBeNull());

    // Riapri Impostazioni -> Time-Machine ed elimina definitivamente
    fireEvent.click(screen.getByRole("button", {name: /Impostazioni/i}));
    await waitFor(() => expect(screen.getByRole("button", {name: /🕒 Cronologia backup \(1\)/i})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: /🕒 Cronologia backup \(1\)/i}));
    await waitFor(() => expect(screen.getByRole("button", {name: /🗑 Elimina definitivamente/i})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: /🗑 Elimina definitivamente/i}));
    await waitFor(() => expect(screen.getByText(/eliminato definitivamente/i)).not.toBeNull());
  });

  it("mostra barra Avvertimenti (da confermare, ANC da notificare 1 clic, dati mancanti) e valida campi obbligatori", async () => {
    let ancNotified = false;
    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: [
        {
          id: "evt_past_ignored",
          title: "Evento passato escluso",
          description: "",
          startDate: "2020-05-10",
          endDate: "2020-05-10",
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
          ancNotes: "",
          ancNotified: false,
          ancNotifiedAt: "",
          missingFields: ["Note interne ufficio"],
          serviceNote: "",
          internalNotes: "",
          updatedAt: "2020-05-01T10:00:00",
        },
        {
          id: "evt_draft",
          title: "Spettacolo bozza",
          description: "",
          startDate: "2027-06-10",
          endDate: "2027-06-10",
          startTime: "",
          endTime: "",
          openingTime: "",
          space: "Fossa Piazza Vittorio Emanuele II",
          spaceColor: "#e2e8f0",
          backupSpace: "",
          category: "evento",
          nature: "comunale",
          visibility: "pubblico",
          domain: "manifestazioni",
          status: "da_confermare",
          organizer: "",
          ancRequested: false,
          ancNotes: "",
          ancNotified: false,
          ancNotifiedAt: "",
          missingFields: ["Note interne ufficio"],
          serviceNote: "",
          internalNotes: "",
          updatedAt: "2026-12-09T16:00:00",
        },
        {
          id: "evt_anc",
          title: "Concerto estivo",
          description: "",
          startDate: "2027-06-15",
          endDate: "2027-06-15",
          startTime: "21:00",
          endTime: "23:00",
          openingTime: "",
          space: "Fossa Piazza Vittorio Emanuele II",
          spaceColor: "#e2e8f0",
          backupSpace: "",
          category: "evento",
          nature: "comunale",
          visibility: "pubblico",
          domain: "manifestazioni",
          status: "confermato",
          organizer: "Comune",
          ancRequested: true,
          ancNotes: "Solo apertura",
          ancNotified,
          ancNotifiedAt: ancNotified ? "2026-12-09T17:15:00" : "",
          missingFields: [],
          serviceNote: "ANC — Solo apertura",
          internalNotes: "",
          updatedAt: "2026-12-09T16:00:00",
        },
      ],
      spaces: [
        ...SAMPLE_SPACES,
        {id: "fossa_piazza_vittorio_emanuele", name: "Fossa Piazza Vittorio Emanuele II", color: "#e2e8f0", textColor: "#1e293b", domain: "manifestazioni", checkConflicts: false},
      ],
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [
        {
          date: "2020-05-10",
          space: "Sala Provveditori",
          severity: "conflict",
          eventIds: ["evt_past_ignored", "evt_past_2"],
          titles: ["Passato A", "Passato B"],
          message: "2020-05-10 · Sala Provveditori: conflitto passato",
        },
      ],
      duplicateCount: 0,
      exportFiles: [],
    });

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events/anc-notified" && opts?.method === "POST") {
        ancNotified = true;
        return {ok: true, json: async () => ({event: makeState().events[1], state: makeState()})};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByRole("button", {name: /1 evento da confermare/i})).not.toBeNull());
    expect(screen.getByRole("button", {name: /1 evento ANC da notificare/i})).not.toBeNull();
    expect(screen.getByRole("button", {name: /1 evento con dati mancanti/i})).not.toBeNull();
    expect(screen.queryByText(/sovrapposizione sala rilevata/i)).toBeNull();

    // Segna ANC come notificato in 1 clic -> scompare l'avvertimento ANC
    fireEvent.click(screen.getByRole("button", {name: /1 evento ANC da notificare/i}));
    fireEvent.click(screen.getByRole("button", {name: /✓ Notificato ad ANC/i}));
    await waitFor(() => expect(screen.queryByRole("button", {name: /evento ANC da notificare/i})).toBeNull());

    // Verifica validazione obbligatoria + Organizzatore Altro
    fireEvent.click(screen.getByRole("button", {name: "+ Nuovo evento"}));
    fireEvent.change(screen.getByPlaceholderText(/Concerto di Natale/i), {target: {value: "Evento incompleto"}});
    fireEvent.change(screen.getByLabelText("Organizzatore evento"), {target: {value: "Altro"}});
    expect(screen.getByLabelText("Specifica altro organizzatore")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: "Aggiungi evento"}));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/specifica chi organizza|campi obbligatori/i));
  });

  it("filtra rapidamente tutte le sale di Centro Sociale, tutti gli spazi di Biblioteca e Sala Provveditori", async () => {
    const today = new Date();
    const dIso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    const events = [
      {
        id: "e_cs_1",
        title: "Corso ginnastica",
        description: "",
        startDate: dIso,
        endDate: dIso,
        startTime: "09:00",
        endTime: "10:00",
        openingTime: "",
        space: "Centro Sociale Palestra",
        spaceColor: "#06b6d4",
        backupSpace: "",
        category: "corso",
        nature: "terzi",
        visibility: "pubblico",
        domain: "palestre",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-09T17:00:00",
      },
      {
        id: "e_cs_2",
        title: "Riunione comitato",
        description: "",
        startDate: dIso,
        endDate: dIso,
        startTime: "15:00",
        endTime: "16:30",
        openingTime: "",
        space: "Centro Sociale Sala CONFERENZE",
        spaceColor: "#00d4ff",
        backupSpace: "",
        category: "assemblea",
        nature: "terzi",
        visibility: "privato",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-09T17:00:00",
      },
      {
        id: "e_bib_1",
        title: "Letture animate",
        description: "",
        startDate: dIso,
        endDate: dIso,
        startTime: "16:30",
        endTime: "17:30",
        openingTime: "",
        space: "Biblioteca Spazio Bimbi",
        spaceColor: "#d946ef",
        backupSpace: "",
        category: "incontro",
        nature: "comunale",
        visibility: "pubblico",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-09T17:00:00",
      },
      {
        id: "e_bib_2",
        title: "Corso digitale",
        description: "",
        startDate: dIso,
        endDate: dIso,
        startTime: "17:30",
        endTime: "18:30",
        openingTime: "",
        space: "Biblioteca Aula Corsi",
        spaceColor: "#a21caf",
        backupSpace: "",
        category: "corso",
        nature: "comunale",
        visibility: "pubblico",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-09T17:00:00",
      },
      {
        id: "e_prov_1",
        title: "Cerimonia civica",
        description: "",
        startDate: dIso,
        endDate: dIso,
        startTime: "18:00",
        endTime: "19:30",
        openingTime: "",
        space: "Sala Provveditori",
        spaceColor: "#00e600",
        backupSpace: "",
        category: "evento",
        nature: "comunale",
        visibility: "pubblico",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-09T17:00:00",
      },
    ];

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
            dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
            events,
            spaces: SAMPLE_SPACES,
            meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            duplicateCount: 0,
            exportFiles: [],
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByText("Corso ginnastica")).not.toBeNull());
    expect(screen.getByText("Letture animate")).not.toBeNull();
    expect(screen.getByText("Corso digitale")).not.toBeNull();
    expect(screen.getByText("Cerimonia civica")).not.toBeNull();

    // Filtro rapido Centro Sociale -> mostra entrambe le sale del Centro Sociale, nasconde Biblioteca e Provveditori
    fireEvent.click(screen.getByRole("button", {name: "Centro Sociale"}));
    expect(screen.getByText("Corso ginnastica")).not.toBeNull();
    expect(screen.getByText("Riunione comitato")).not.toBeNull();
    expect(screen.queryByText("Letture animate")).toBeNull();
    expect(screen.queryByText("Corso digitale")).toBeNull();
    expect(screen.queryByText("Cerimonia civica")).toBeNull();

    // Filtro rapido Biblioteca -> mostra tutti gli spazi Biblioteca inclusa Biblioteca Aula Corsi
    fireEvent.click(screen.getByRole("button", {name: "Biblioteca"}));
    expect(screen.getByText("Letture animate")).not.toBeNull();
    expect(screen.getByText("Corso digitale")).not.toBeNull();
    expect(screen.queryByText("Corso ginnastica")).toBeNull();
    expect(screen.queryByText("Cerimonia civica")).toBeNull();

    // Filtro rapido Sala Provveditori -> mostra solo Sala Provveditori
    fireEvent.click(screen.getByRole("button", {name: "Sala Provveditori"}));
    expect(screen.getByText("Cerimonia civica")).not.toBeNull();
    expect(screen.queryByText("Letture animate")).toBeNull();
    expect(screen.queryByText("Corso digitale")).toBeNull();

    // Ripristina tutti gli spazi
    fireEvent.click(screen.getByRole("button", {name: "Tutti gli spazi"}));
    expect(screen.getByText("Corso ginnastica")).not.toBeNull();
    expect(screen.getByText("Letture animate")).not.toBeNull();
    expect(screen.getByText("Corso digitale")).not.toBeNull();
    expect(screen.getByText("Cerimonia civica")).not.toBeNull();
  });

  it("gestisce import multi-formato con anteprima selettiva, badge AI/OCR e apertura singolo evento nel modulo", async () => {
    let committedPayload: any = null;
    const importedEv1 = {
      id: "imp_1",
      title: "Concerto da invito ICS",
      description: "Concerto serale in piazza",
      startDate: "2027-06-14",
      endDate: "2027-06-14",
      startTime: "20:30",
      endTime: "22:30",
      openingTime: "",
      space: "Piazza Vittoria",
      spaceColor: "#e2e8f0",
      backupSpace: "",
      category: "evento",
      nature: "comunale",
      visibility: "pubblico",
      tags: ["Musica"],
      domain: "manifestazioni",
      status: "confermato",
      organizer: "Comune",
      ancRequested: true,
      ancNotes: "Presidio evento",
      serviceNote: "ANC — Presidio evento",
      internalNotes: "",
      updatedAt: "",
    };
    const importedEvCancelled = {
      ...importedEv1,
      id: "imp_2",
      title: "Riunione annullata",
      status: "annullato",
    };

    const baseState = {
      configured: true,
      exists: true,
      writable: true,
      config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: [] as any[],
      spaces: SAMPLE_SPACES,
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [
        {
          date: "2020-05-10",
          space: "Sala Provveditori",
          severity: "conflict",
          eventIds: ["evt_past_ignored", "evt_past_2"],
          titles: ["Passato A", "Passato B"],
          message: "2020-05-10 · Sala Provveditori: conflitto passato",
        },
      ],
      duplicateCount: 0,
      exportFiles: [],
    };

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => baseState};
      if (url.startsWith("/api/calendar/import?commit=0")) {
        return {
          ok: true,
          json: async () => ({
            importResult: {
              sourceKind: "pdf",
              detectedFormat: "PDF scansionato (1/1 pagine immagine)",
              engineUsed: "ai",
              aiReason: "Rilevate 1 pagine scansionate: eseguito OCR interno + AI.",
              modelUsed: "gemini-2.5-flash",
              providerUsed: "Google Gemini",
              ocrUsed: true,
              warnings: ["Corretta data 29/02 in 01/03."],
              parsedCount: 2,
              newCount: 2,
              duplicateCount: 0,
              importedCount: 0,
              events: [importedEv1, importedEvCancelled],
              preview: [importedEv1, importedEvCancelled],
            },
            exportResult: null,
            state: baseState,
          }),
        };
      }
      if (url === "/api/calendar/import/commit" && opts?.method === "POST") {
        committedPayload = JSON.parse(String(opts.body || "{}"));
        return {
          ok: true,
          json: async () => ({
            importResult: {importedCount: committedPayload.events.length, duplicateCount: 0},
            exportResult: {written: ["Calendario_Eventi.xlsx"], locked: []},
            state: {...baseState, events: committedPayload.events},
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    const importBtn = await waitFor(() => screen.getByRole("button", {name: /Importa calendari/i}));
    fireEvent.click(importBtn);

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput.accept).toContain(".xlsx");
    expect(fileInput.accept).toContain(".ics");
    expect(fileInput.accept).toContain(".csv");
    expect(fileInput.accept).toContain(".json");
    expect(fileInput.accept).toContain(".xml");

    const fakeFile = new File(["dummy"], "scansione.pdf", {type: "application/pdf"});
    (fakeFile as any).arrayBuffer = async () => new Uint8Array([37, 80, 68, 70]).buffer;
    fireEvent.change(fileInput, {target: {files: [fakeFile]}});

    await waitFor(() => expect(screen.getByText(/Estrazione AI/i)).not.toBeNull());
    expect(screen.getByText(/OCR locale eseguito/i)).not.toBeNull();
    expect(screen.getByText(/Corretta data 29\/02/i)).not.toBeNull();
    // L'evento annullato è nascosto di default -> 1 solo selezionato
    expect(screen.getByText("Concerto da invito ICS")).not.toBeNull();
    expect(screen.queryByText("Riunione annullata")).toBeNull();

    // Test "Apri nel modulo" per revisione singolo evento
    fireEvent.click(screen.getByRole("button", {name: "Apri nel modulo"}));
    await waitFor(() => expect(screen.getByDisplayValue("Concerto da invito ICS")).not.toBeNull());
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", {name: "Chiudi"}));

    // Riapri e committa l'evento selezionato verso /api/calendar/import/commit
    fireEvent.click(screen.getByRole("button", {name: /Importa calendari/i}));
    const fileInput2 = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(fileInput2, {target: {files: [fakeFile]}});
    await waitFor(() => expect(screen.getByRole("button", {name: /Importa 1 evento in SharePoint/i})).not.toBeNull());
    fireEvent.click(screen.getByRole("button", {name: /Importa 1 evento in SharePoint/i}));

    await waitFor(() => expect(committedPayload).not.toBeNull());
    expect(committedPayload.events).toHaveLength(1);
    expect(committedPayload.events[0].title).toBe("Concerto da invito ICS");
  });

  it("configura le 3 cartelle opzionali (Centro Sociale, Biblioteca, Sala Provveditori), aggiorna su focus e mostra avvisi non bloccanti per file bloccati", async () => {
    let savedConfigPayload: any = null;
    let stateCalls = 0;
    let centroSocialeSecondaryDir = "";
    let bibliotecaSecondaryDir = "";
    let salaProvveditoriSecondaryDir = "";

    const makeState = () => {
      stateCalls += 1;
      const includeLocked = stateCalls >= 2;
      return {
        configured: true,
        exists: true,
        writable: true,
        config: {
          rootDir: "C:\\SharePoint\\Calendario",
          filePrefix: "Calendario_Eventi",
          autoExport: true,
          docTitle: "CALENDARIO EVENTI",
          docSubtitle: "",
          docBanner: "BOZZA INTERNA UFFICIO – non divulgare",
          entityName: "Città di Salò",
          centroSocialeSecondaryDir,
          bibliotecaSecondaryDir,
          salaProvveditoriSecondaryDir,
        },
        dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
        events: [],
        spaces: SAMPLE_SPACES,
        meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
        conflicts: [],
        duplicateCount: 0,
        exportFiles: [],
        syncStatus: includeLocked
          ? {
              autoSynced: true,
              reasons: ["external_changes"],
              locked: [{format: "xlsx", filename: "Centro_Sociale.xlsx", reason: "File aperto in Excel"}],
              restoredSecondaryFiles: [],
              lastSyncDate: "2026-12-13",
            }
          : {autoSynced: false, reasons: [], locked: [], restoredSecondaryFiles: [], lastSyncDate: "2026-12-13"},
      };
    };

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/config" && opts?.method === "POST") {
        savedConfigPayload = JSON.parse(String(opts.body || "{}"));
        centroSocialeSecondaryDir = savedConfigPayload.centroSocialeSecondaryDir || "";
        bibliotecaSecondaryDir = savedConfigPayload.bibliotecaSecondaryDir || "";
        salaProvveditoriSecondaryDir = savedConfigPayload.salaProvveditoriSecondaryDir || "";
        return {ok: true, json: async () => makeState()};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    const settingsBtn = await waitFor(() => screen.getByRole("button", {name: /Impostazioni/i}));
    fireEvent.click(settingsBtn);

    expect(screen.queryByLabelText("Cartella report sale principale")).toBeNull();
    const secondaryCsInput = screen.getByLabelText("Cartella secondaria Centro Sociale");
    const secondaryBibInput = screen.getByLabelText("Cartella opzionale Biblioteca");
    const secondaryProvInput = screen.getByLabelText("Cartella opzionale Sala Provveditori");
    fireEvent.change(secondaryCsInput, {target: {value: "C:\\SharePoint\\CentroSociale"}});
    fireEvent.change(secondaryBibInput, {target: {value: "C:\\SharePoint\\Biblioteca"}});
    fireEvent.change(secondaryProvInput, {target: {value: "C:\\SharePoint\\SalaProvveditori"}});
    fireEvent.click(screen.getByRole("button", {name: "Salva impostazioni"}));

    await waitFor(() => expect(savedConfigPayload).not.toBeNull());
    await waitFor(() => expect(screen.getByText(/Cartella collegata/i)).not.toBeNull());
    expect(savedConfigPayload.spaceReportsDir).toBeUndefined();
    expect(savedConfigPayload.centroSocialeSecondaryDir).toBe("C:\\SharePoint\\CentroSociale");
    expect(savedConfigPayload.bibliotecaSecondaryDir).toBe("C:\\SharePoint\\Biblioteca");
    expect(savedConfigPayload.salaProvveditoriSecondaryDir).toBe("C:\\SharePoint\\SalaProvveditori");

    // Simula un ritorno di focus dopo almeno 3s per attivare l'auto-refresh SharePoint
    const baseNow = Date.now();
    vi.spyOn(Date, "now").mockImplementation(() => baseNow + 5000);
    fireEvent(window, new Event("focus"));

    await waitFor(() => expect(screen.getByText(/Centro_Sociale\.xlsx/i)).not.toBeNull());
  });

  it("gestisce Vista Elenco con selezione multipla, Seleziona tutto, export multi-formato e cancellazione selezionati", async () => {
    let evs = [
      {
        id: "evt_a",
        title: "Concerto A",
        description: "",
        startDate: "2027-04-10",
        endDate: "2027-04-10",
        startTime: "20:00",
        endTime: "22:00",
        openingTime: "",
        space: "Duomo",
        spaceColor: "#e2e8f0",
        backupSpace: "",
        category: "evento",
        domain: "manifestazioni",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-10T10:00:00",
      },
      {
        id: "evt_b",
        title: "Mostra B",
        description: "",
        startDate: "2027-04-12",
        endDate: "2027-04-12",
        startTime: "10:00",
        endTime: "18:00",
        openingTime: "",
        space: "Sala Provveditori",
        spaceColor: "#00e600",
        backupSpace: "",
        category: "mostra",
        domain: "spazi",
        status: "confermato",
        organizer: "Fondazione",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-10T10:00:00",
      },
    ];
    let exportedReq: any = null;
    let deletedReq: any = null;
    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: evs,
      spaces: SAMPLE_SPACES,
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [
        {
          date: "2020-05-10",
          space: "Sala Provveditori",
          severity: "conflict",
          eventIds: ["evt_past_ignored", "evt_past_2"],
          titles: ["Passato A", "Passato B"],
          message: "2020-05-10 · Sala Provveditori: conflitto passato",
        },
      ],
      duplicateCount: 0,
      exportFiles: [],
      trash: [],
    });

    vi.stubGlobal("confirm", vi.fn(() => true));
    (URL as any).createObjectURL = vi.fn(() => "blob:mock");
    (URL as any).revokeObjectURL = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events/export-selected" && opts?.method === "POST") {
        exportedReq = JSON.parse(String(opts.body || "{}"));
        return {ok: true, blob: async () => new Blob(["BEGIN:VCALENDAR"])};
      }
      if (url === "/api/calendar/events/delete-many" && opts?.method === "POST") {
        deletedReq = JSON.parse(String(opts.body || "{}"));
        evs = evs.filter(e => !deletedReq.ids.includes(e.id));
        return {ok: true, json: async () => ({deletedCount: deletedReq.ids.length, locked: [], exportResult: {written: ["Calendario_Eventi.xlsx"], locked: []}, state: makeState()})};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    const listTab = await waitFor(() => screen.getByRole("tab", {name: /Elenco \(2\)/i}));
    fireEvent.click(listTab);

    const exportBtn = screen.getByRole("button", {name: /↓ Esporta selezionati/i}) as HTMLButtonElement;
    const deleteBtn = screen.getByRole("button", {name: /🗑 Elimina selezionati/i}) as HTMLButtonElement;
    expect(exportBtn.disabled).toBe(true);
    expect(deleteBtn.disabled).toBe(true);

    // Seleziona tutto -> abilita export e cancellazione
    fireEvent.click(screen.getByLabelText("Seleziona tutto"));
    expect(exportBtn.disabled).toBe(false);
    expect(deleteBtn.disabled).toBe(false);

    // Cambia formato in ICS ed esporta
    fireEvent.change(screen.getByLabelText("Formato esportazione"), {target: {value: "ics"}});
    fireEvent.click(exportBtn);
    await waitFor(() => expect(exportedReq).not.toBeNull());
    expect(exportedReq).toEqual({ids: ["evt_a", "evt_b"], format: "ics", filterName: ""});

    // Deseleziona evt_b ed elimina solo evt_a
    fireEvent.click(screen.getByLabelText("Seleziona Mostra B"));
    fireEvent.click(deleteBtn);
    await waitFor(() => expect(deletedReq).not.toBeNull());
    expect(deletedReq).toMatchObject({ids: ["evt_a"]});
    await waitFor(() => expect(screen.getByText(/Eliminati 1 evento/i)).not.toBeNull());
  });

  it("blocca il calendario se il profilo operatore manca, mostra Inserito da / Modificato da / Autore non registrato e filtra per autore", async () => {
    let operatorProfile = {first_name: "", last_name: "", email: "", full_name: "", configured: false};
    const evs = [
      {
        id: "evt_mario",
        title: "Evento Mario",
        description: "",
        startDate: "2027-04-01",
        endDate: "2027-04-01",
        startTime: "10:00",
        endTime: "12:00",
        openingTime: "",
        space: "Sala Provveditori",
        spaceColor: "#00e600",
        backupSpace: "",
        category: "evento",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-10T10:00:00",
        created_by: {full_name: "Mario Rossi", email: "mario.rossi@comune.salo.bs.it", at: "2026-12-10T09:00:00"},
        updated_by: {full_name: "Laura Bianchi", email: "laura.bianchi@comune.salo.bs.it", at: "2026-12-10T10:00:00"},
      },
      {
        id: "evt_legacy",
        title: "Evento Storico Legacy",
        description: "",
        startDate: "2027-04-02",
        endDate: "2027-04-02",
        startTime: "15:00",
        endTime: "16:00",
        openingTime: "",
        space: "Biblioteca Auditorium",
        spaceColor: "#e81cff",
        backupSpace: "",
        category: "incontro",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-01T08:00:00",
      },
    ];

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
            dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
            events: evs,
            spaces: SAMPLE_SPACES,
            meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            duplicateCount: 0,
            exportFiles: [],
            trash: [],
            operatorProfile,
          }),
        };
      }
      if (url === "/api/config/operator" && opts?.method === "POST") {
        const body = JSON.parse(String(opts.body || "{}"));
        operatorProfile = {
          first_name: body.first_name,
          last_name: body.last_name,
          email: body.email,
          full_name: `${body.first_name} ${body.last_name}`.trim(),
          configured: true,
        };
        return {ok: true, json: async () => operatorProfile};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByRole("heading", {name: /Configura il tuo Profilo Operatore/i})).not.toBeNull());

    fireEvent.change(screen.getByLabelText("Nome operatore"), {target: {value: "Paolo"}});
    fireEvent.change(screen.getByLabelText("Cognome operatore"), {target: {value: "Neri"}});
    fireEvent.change(screen.getByLabelText("Email operatore"), {target: {value: "paolo.neri@comune.salo.bs.it"}});
    fireEvent.click(screen.getByRole("button", {name: /Salva profilo e continua/i}));
    await waitFor(() => expect(screen.queryByRole("heading", {name: /Configura il tuo Profilo Operatore/i})).toBeNull());

    // Vista Elenco: mostra Inserito da, Modificato da e Autore non registrato
    fireEvent.click(screen.getByRole("tab", {name: /Elenco \(2\)/i}));
    await waitFor(() => expect(screen.getByText("Evento Mario")).not.toBeNull());
    expect(screen.getAllByText(/Inserito da:/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText(/Autore non registrato/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Mario Rossi/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Laura Bianchi/i).length).toBeGreaterThanOrEqual(1);

    // Filtro rapido per autore
    fireEvent.change(screen.getByLabelText("Filtra per autore"), {target: {value: "Mario Rossi"}});
    expect(screen.getByText("Evento Mario")).not.toBeNull();
    expect(screen.queryByText("Evento Storico Legacy")).toBeNull();

    fireEvent.change(screen.getByLabelText("Filtra per autore"), {target: {value: "__unknown__"}});
    expect(screen.queryByText("Evento Mario")).toBeNull();
    expect(screen.getByText("Evento Storico Legacy")).not.toBeNull();

    // Dettaglio modale dell'evento legacy -> mostra Autore non registrato
    fireEvent.click(screen.getByText("Evento Storico Legacy"));
    await waitFor(() => expect(screen.getByLabelText("Tracciamento autore evento")).not.toBeNull());
    expect(screen.getByLabelText("Tracciamento autore evento").textContent).toContain("Autore non registrato");
  });

  it("filtra per autore e intervallo date in Elenco, focalizza su oggi in Elenco/Calendario e abilita selezione massiva ovunque tranne Calendario", async () => {
    const today = new Date();
    const fmtIso = (d: Date) =>
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const pastDate = new Date(today.getFullYear(), today.getMonth() - 3, 10);
    const todayStr = fmtIso(today);
    const tomorrow = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1);
    const pastIso = fmtIso(pastDate);
    const tomorrowIso = fmtIso(tomorrow);

    const scrollSpy = vi.fn();
    Element.prototype.scrollIntoView = scrollSpy;

    const evs = [
      {
        id: "evt_past",
        title: "Evento Passato Lontano",
        description: "",
        startDate: pastIso,
        endDate: pastIso,
        startTime: "09:00",
        endTime: "10:00",
        openingTime: "",
        space: "Sala Provveditori",
        spaceColor: "#00e600",
        backupSpace: "",
        category: "incontro",
        nature: "comunale",
        visibility: "pubblico",
        domain: "spazi",
        status: "confermato",
        organizer: "Comune",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-10-01T08:00:00",
        created_by: {full_name: "Mario Rossi", email: "mario@test.it", at: "2026-10-01T08:00:00"},
      },
      {
        id: "evt_today",
        title: "Evento Di Oggi",
        description: "",
        startDate: todayStr,
        endDate: todayStr,
        startTime: "14:00",
        endTime: "15:00",
        openingTime: "",
        space: "Biblioteca Auditorium",
        spaceColor: "#e81cff",
        backupSpace: "",
        category: "evento",
        nature: "patrocinata",
        visibility: "pubblico",
        domain: "spazi",
        status: "confermato",
        organizer: "Fondazione",
        serviceNote: "",
        internalNotes: "",
        updatedAt: "2026-12-10T10:00:00",
        created_by: {full_name: "Laura Bianchi", email: "laura@test.it", at: "2026-12-10T10:00:00"},
      },
      {
        id: "evt_future",
        title: "Evento Domani",
        description: "",
        startDate: tomorrowIso,
        endDate: tomorrowIso,
        startTime: "18:00",
        endTime: "19:00",
        openingTime: "",
        space: "Duomo",
        spaceColor: "#e2e8f0",
        backupSpace: "",
        category: "mostra",
        nature: "terzi",
        visibility: "privato",
        domain: "manifestazioni",
        status: "da_confermare",
        organizer: "Comune",
        serviceNote: "ANC",
        ancRequested: true,
        internalNotes: "Da definire",
        updatedAt: "2026-12-10T10:00:00",
        created_by: {full_name: "Mario Rossi", email: "mario@test.it", at: "2026-12-10T10:00:00"},
      },
    ];

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
            dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
            events: evs,
            spaces: SAMPLE_SPACES,
            meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            duplicateCount: 0,
            exportFiles: [],
            trash: [],
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByText("Evento Di Oggi")).not.toBeNull());

    // 1. Filtro Autori nella barra principale visibile e attivo anche in Prossimi 30 giorni
    const authorSelect = screen.getByLabelText("Filtra per autore");
    fireEvent.change(authorSelect, {target: {value: "Laura Bianchi"}});
    expect(screen.getByText("Evento Di Oggi")).not.toBeNull();
    expect(screen.queryByText("Evento Domani")).toBeNull();
    fireEvent.change(authorSelect, {target: {value: ""}});
    expect(screen.getByText("Evento Domani")).not.toBeNull();

    // 2. Selezione + barra operazioni massive attive in Prossimi 30 giorni
    expect(screen.getByRole("region", {name: "Azioni sugli eventi selezionati"})).not.toBeNull();
    expect(screen.getByLabelText("Seleziona Evento Di Oggi")).not.toBeNull();

    // 3. Selezione + barra operazioni massive attive in Tabella mese + mese iniziale = mese corrente
    fireEvent.click(screen.getByRole("tab", {name: "Tabella mese"}));
    await waitFor(() => expect(screen.getByRole("region", {name: "Azioni sugli eventi selezionati"})).not.toBeNull());
    expect(screen.getByLabelText("Seleziona Evento Di Oggi")).not.toBeNull();

    // 4. Elenco: filtro Da data preimpostato a oggi, nessun auto-scroll, A data / Azzera date e selezione massiva attiva
    scrollSpy.mockClear();
    fireEvent.click(screen.getByRole("tab", {name: /Elenco/i}));
    await waitFor(() => expect(screen.getByText("Evento Di Oggi")).not.toBeNull());
    const dateFromInput = screen.getByLabelText("Da data") as HTMLInputElement;
    const dateToInput = screen.getByLabelText("A data") as HTMLInputElement;
    expect(dateFromInput.value).toBe(todayStr);
    expect(dateToInput.value).toBe("");
    expect(screen.queryByText("Evento Passato Lontano")).toBeNull();
    expect(screen.getByText("Evento Domani")).not.toBeNull();
    expect(scrollSpy).not.toHaveBeenCalled();

    fireEvent.change(dateToInput, {target: {value: todayStr}});
    expect(screen.queryByText("Evento Passato Lontano")).toBeNull();
    expect(screen.queryByText("Evento Domani")).toBeNull();
    expect(screen.getByText("Evento Di Oggi")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: "Azzera date"}));
    expect(dateFromInput.value).toBe("");
    expect(dateToInput.value).toBe("");
    expect(screen.getByText("Evento Passato Lontano")).not.toBeNull();
    expect(screen.getByText("Evento Domani")).not.toBeNull();

    // 5. Calendario (griglia mensile): parte dal mese corrente (oggi), focus su oggi, NESSUNA checkbox o barra massiva
    scrollSpy.mockClear();
    fireEvent.click(screen.getByRole("tab", {name: "Calendario"}));
    await waitFor(() => expect(document.querySelector('[data-today-cell="true"]')).not.toBeNull());
    expect(scrollSpy).toHaveBeenCalled();
    expect(screen.queryByRole("region", {name: "Azioni sugli eventi selezionati"})).toBeNull();
    expect(screen.queryByLabelText("Seleziona tutto")).toBeNull();
    expect(screen.queryByLabelText("Seleziona Evento Di Oggi")).toBeNull();
    // Filtro Autori resta visibile e funzionante anche in Calendario
    fireEvent.change(screen.getByLabelText("Filtra per autore"), {target: {value: "Mario Rossi"}});
    expect(screen.queryByText("Evento Di Oggi")).toBeNull();
    expect(screen.getByText("Evento Domani")).not.toBeNull();
  });

  it("mostra esattamente i 5 pulsanti nell'header, sposta stato/sync/backup in Impostazioni e gestisce la modale Scarica calendario senza aprire i file", async () => {
    const openFolderSpy = vi.fn();
    const selectFolderSpy = vi.fn(async () => ({cancelled: false, path: "C:\\DownloadLocali"}));
    (window as any).pdfSuiteDesktop = {
      selectFolder: selectFolderSpy,
      openFolder: openFolderSpy,
    };

    let savedPayload: any = null;
    let refreshed = false;

    const exportFilesList = [
      {
        id: "root::Calendario_Eventi.xlsx",
        sourceKey: "root",
        sourceLabel: "Cartella principale SharePoint",
        groupLabel: "Calendario generale (finestra 6 mesi)",
        year: null,
        relativePath: "Calendario_Eventi.xlsx",
        filename: "Calendario_Eventi.xlsx",
        ext: "xlsx",
        size: 15360,
        updatedAt: "2026-12-14T09:15:00",
      },
      {
        id: "root::Centro_Sociale.pdf",
        sourceKey: "root",
        sourceLabel: "Cartella principale SharePoint",
        groupLabel: "Report sale (finestra 6 mesi)",
        year: null,
        relativePath: "Centro_Sociale.pdf",
        filename: "Centro_Sociale.pdf",
        ext: "pdf",
        size: 24576,
        updatedAt: "2026-12-14T09:15:00",
      },
      {
        id: "root::2026/Calendario_Eventi_2026_pubblico.pdf",
        sourceKey: "root",
        sourceLabel: "Cartella principale SharePoint",
        groupLabel: "Calendario generale — Anno 2026",
        year: 2026,
        relativePath: "2026/Calendario_Eventi_2026_pubblico.pdf",
        filename: "Calendario_Eventi_2026_pubblico.pdf",
        ext: "pdf",
        size: 30720,
        updatedAt: "2026-12-14T09:15:00",
      },
    ];

    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {
        rootDir: "C:\\SharePoint\\Comune\\Calendario",
        filePrefix: "Calendario_Eventi",
        autoExport: true,
        docTitle: "CALENDARIO EVENTI",
        docSubtitle: "",
        docBanner: "",
        entityName: "Città di Salò",
      },
      dataDir: "C:\\SharePoint\\Comune\\Calendario\\_dati_calendario",
      events: refreshed
        ? [{
            id: "evt_colleague",
            title: "Evento Inserito Da Collega",
            description: "",
            startDate: "2027-05-01",
            endDate: "2027-05-01",
            startTime: "10:00",
            endTime: "11:00",
            openingTime: "",
            space: "Sala Provveditori",
            spaceColor: "#00e600",
            backupSpace: "",
            category: "evento",
            domain: "spazi",
            status: "confermato",
            organizer: "Comune",
            serviceNote: "",
            internalNotes: "",
            updatedAt: "2026-12-14T10:00:00",
          }]
        : [],
      spaces: SAMPLE_SPACES,
      meta: {
        entityName: "Città di Salò",
        title: "CALENDARIO EVENTI",
        subtitle: "",
        banner: "",
        lastUpdated: "2026-12-14T09:00:00",
        lastExported: "2026-12-14T09:15:00",
      },
      conflicts: [],
      duplicateCount: 0,
      exportFiles: [],
      trash: [{
        id: "20261214-083000",
        createdAt: "2026-12-14T08:30:00",
        expiresAt: "2027-01-13T08:30:00",
        eventCount: 3,
        years: [2026],
        daysLeft: 30,
        origin: "startup",
      }],
      lastBackupAt: "2026-12-14T08:30:00",
    });

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/refresh" && opts?.method === "POST") {
        refreshed = true;
        return {
          ok: true,
          json: async () => ({
            state: makeState(),
            eventCount: 1,
            externalChangesDetected: true,
            refreshedAt: "2026-12-14T10:05:00",
          }),
        };
      }
      if (url === "/api/calendar/exports/list") {
        return {ok: true, json: async () => ({files: exportFilesList, total: exportFilesList.length, scannedAt: "2026-12-14T10:00:00"})};
      }
      if (url === "/api/calendar/exports/save-to-folder" && opts?.method === "POST") {
        savedPayload = JSON.parse(String(opts.body || "{}"));
        return {
          ok: true,
          json: async () => ({
            savedCount: savedPayload.fileIds.length,
            destinationDir: savedPayload.destinationDir,
            savedFiles: savedPayload.fileIds.map((id: string) => {
              const filename = id.split("::").pop() || "file";
              return {id, filename, path: `${savedPayload.destinationDir}\\${filename}`, size: 100};
            }),
            errors: [],
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const {container} = render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByRole("button", {name: "+ Nuovo evento"})).not.toBeNull());

    // 1. Verifica esatta dei 5 pulsanti nella barra principale e assenza del banner stato
    const headerActions = container.querySelector(".calHeaderActions");
    expect(headerActions).not.toBeNull();
    const headerLabels = Array.from(headerActions!.querySelectorAll("button")).map(b => b.textContent?.trim() || "");
    expect(headerLabels).toEqual([
      "+ Nuovo evento",
      "⬆ Importa calendari",
      "↓ Scarica calendario",
      "⚙ Impostazioni",
      "← Home",
    ]);
    expect(container.querySelector(".calStatusStrip")).toBeNull();
    expect(screen.queryByText(/Modifica attiva/i)).toBeNull();

    // 2. Apri modale "Scarica calendario", verifica accordion default, espansione gruppi, selezione singola/gruppo e salvataggio locale
    fireEvent.click(screen.getByRole("button", {name: /↓ Scarica calendario/i}));
    const downloadDialog = await waitFor(() => screen.getByRole("dialog", {name: /Scarica calendario/i}));
    await waitFor(() => expect(within(downloadDialog).getByText("Calendario_Eventi.xlsx")).not.toBeNull());

    const mainGroupToggle = within(downloadDialog).getByRole("button", {name: /Calendario generale \(finestra 6 mesi\)/i});
    const reportGroupToggle = within(downloadDialog).getByRole("button", {name: /Report sale \(finestra 6 mesi\)/i});
    const year2026GroupToggle = within(downloadDialog).getByRole("button", {name: /Calendario generale — Anno 2026/i});

    expect(mainGroupToggle.getAttribute("aria-expanded")).toBe("true");
    expect(reportGroupToggle.getAttribute("aria-expanded")).toBe("false");
    expect(year2026GroupToggle.getAttribute("aria-expanded")).toBe("false");
    expect(within(downloadDialog).queryByText("Centro_Sociale.pdf")).toBeNull();
    expect(within(downloadDialog).queryByText("Calendario_Eventi_2026_pubblico.pdf")).toBeNull();

    // Espandi gli altri due gruppi e verifica visibilità file
    fireEvent.click(reportGroupToggle);
    fireEvent.click(year2026GroupToggle);
    expect(reportGroupToggle.getAttribute("aria-expanded")).toBe("true");
    expect(year2026GroupToggle.getAttribute("aria-expanded")).toBe("true");
    expect(within(downloadDialog).getByText("Centro_Sociale.pdf")).not.toBeNull();
    expect(within(downloadDialog).getByText("Calendario_Eventi_2026_pubblico.pdf")).not.toBeNull();

    // Seleziona singolo file e poi gruppo Report sale, quindi deseleziona per testare Seleziona tutto
    fireEvent.click(within(downloadDialog).getByLabelText("Seleziona Calendario_Eventi.xlsx"));
    expect(within(downloadDialog).getByRole("button", {name: /↓ Scarica selezionati \(1\)/i})).not.toBeNull();
    fireEvent.click(within(downloadDialog).getByLabelText("Seleziona gruppo Report sale (finestra 6 mesi)"));
    expect(within(downloadDialog).getByRole("button", {name: /↓ Scarica selezionati \(2\)/i})).not.toBeNull();

    fireEvent.click(within(downloadDialog).getByLabelText("Seleziona tutto"));
    fireEvent.click(within(downloadDialog).getByRole("button", {name: /↓ Scarica selezionati \(3\)/i}));

    await waitFor(() => expect(savedPayload).not.toBeNull());
    expect(selectFolderSpy).toHaveBeenCalledTimes(1);
    expect(savedPayload.destinationDir).toBe("C:\\DownloadLocali");
    expect(savedPayload.fileIds).toHaveLength(3);
    expect(openFolderSpy).not.toHaveBeenCalled();
    await waitFor(() => expect(within(downloadDialog).getByText(/3 file salvati in C:\\DownloadLocali/i)).not.toBeNull());

    fireEvent.click(within(downloadDialog).getByRole("button", {name: "Chiudi"}));

    // Verifica banner verde unico nella schermata Calendario dopo il download dal modale
    const postDownloadBanners = container.querySelectorAll(".calBanner.ok");
    expect(postDownloadBanners).toHaveLength(1);
    expect(container.querySelector(".ocr-saved-path")).toBeNull();
    expect(within(postDownloadBanners[0] as HTMLElement).getByText("Download completato · 3 file")).not.toBeNull();
    expect(within(postDownloadBanners[0] as HTMLElement).getAllByRole("button", {name: "Mostra nella cartella"})).toHaveLength(3);

    // 3. Apri Impostazioni -> verifica stato cartella collegata, 2 pulsanti sync e backup
    fireEvent.click(screen.getByRole("button", {name: /⚙ Impostazioni/i}));
    const settingsDialog = await waitFor(() => screen.getByRole("dialog", {name: /Cartella SharePoint, Export e Spazi/i}));
    expect(within(settingsDialog).getByText(/✓ Modifica attiva/i)).not.toBeNull();
    expect(within(settingsDialog).getByText(/C:\\SharePoint\\Comune\\Calendario/)).not.toBeNull();
    expect(within(settingsDialog).getByRole("link", {name: /📂 Apri cartella/i})).not.toBeNull();
    expect(within(settingsDialog).getByText(/14\/12\/2026 09:15/)).not.toBeNull();
    expect(within(settingsDialog).getByRole("button", {name: "Scollega cartella"})).not.toBeNull();
    expect(within(settingsDialog).getByRole("button", {name: /↻ Aggiorna i file SharePoint/i})).not.toBeNull();
    expect(within(settingsDialog).getByRole("button", {name: /🔄 Aggiorna calendario/i})).not.toBeNull();
    expect(within(settingsDialog).getByText(/14\/12\/2026 08:30/)).not.toBeNull();
    expect(within(settingsDialog).getByRole("button", {name: /🕒 Cronologia backup \(1\)/i})).not.toBeNull();
    expect(within(settingsDialog).getAllByRole("button", {name: /Elimina tutti/i})).toHaveLength(1);

    // Clicca "Aggiorna calendario" -> chiama /api/calendar/refresh e carica l'evento del collega
    fireEvent.click(within(settingsDialog).getByRole("button", {name: /🔄 Aggiorna calendario/i}));
    await waitFor(() => expect(within(settingsDialog).getByText(/Calendario aggiornato da SharePoint/i)).not.toBeNull());
    const closeButtons = within(settingsDialog).getAllByRole("button", {name: "Chiudi"});
    fireEvent.click(closeButtons[closeButtons.length - 1]);
    fireEvent.click(screen.getByRole("tab", {name: /Elenco \(1\)/i}));
    await waitFor(() => expect(screen.getByText("Evento Inserito Da Collega")).not.toBeNull());
  });

  it("unifica i banner di download/esportazione mostrando gli ultimi 3 file, il toggle Mostra tutti/Mostra meno e Mostra nella cartella", async () => {
    const showItemInFolderSpy = vi.fn(async () => true);
    const selectFolderSpy = vi.fn(async () => ({cancelled: false, path: "C:\\DownloadLocali"}));
    (window as any).pdfSuiteDesktop = {
      selectFolder: selectFolderSpy,
      openFolder: vi.fn(async () => true),
      showItemInFolder: showItemInFolderSpy,
    };

    const fourFiles = [
      {
        id: "main::Calendario_Eventi.xlsx",
        filename: "Calendario_Eventi.xlsx",
        relativePath: "Calendario_Eventi.xlsx",
        ext: "xlsx",
        size: 12000,
        updatedAt: "2026-12-14T10:00:00",
        groupLabel: "Calendario generale (finestra 6 mesi)",
        sourceLabel: "Cartella SharePoint",
      },
      {
        id: "main::Calendario_Eventi.docx",
        filename: "Calendario_Eventi.docx",
        relativePath: "Calendario_Eventi.docx",
        ext: "docx",
        size: 14000,
        updatedAt: "2026-12-14T10:00:00",
        groupLabel: "Calendario generale (finestra 6 mesi)",
        sourceLabel: "Cartella SharePoint",
      },
      {
        id: "main::Calendario_Eventi_pubblico.pdf",
        filename: "Calendario_Eventi_pubblico.pdf",
        relativePath: "Calendario_Eventi_pubblico.pdf",
        ext: "pdf",
        size: 18000,
        updatedAt: "2026-12-14T10:00:00",
        groupLabel: "Calendario generale (finestra 6 mesi)",
        sourceLabel: "Cartella SharePoint",
      },
      {
        id: "main::Calendario_Eventi_ANC.pdf",
        filename: "Calendario_Eventi_ANC.pdf",
        relativePath: "Calendario_Eventi_ANC.pdf",
        ext: "pdf",
        size: 19000,
        updatedAt: "2026-12-14T10:00:00",
        groupLabel: "Calendario generale (finestra 6 mesi)",
        sourceLabel: "Cartella SharePoint",
      },
    ];

    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: any) => {
      if (url === "/api/calendar/state") {
        return {
          ok: true,
          json: async () => ({
            configured: true,
            exists: true,
            writable: true,
            versionBlocked: false,
            operatorProfile: {first_name: "Mario", last_name: "Rossi", full_name: "Mario Rossi", email: "mario.rossi@comune.salo.bs.it"},
            config: {rootDir: "C:\\SP\\Cal", filePrefix: "Calendario_Eventi", autoExport: true},
            dataDir: "C:\\SP\\Cal\\_dati_calendario",
            events: [],
            spaces: [{id: "s1", name: "Sala Consiglio", color: "#147b73", textColor: "#fff", domain: "istituzionale", checkConflicts: true}],
            meta: {entityName: "Città di Salò", title: "CALENDARIO", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
            conflicts: [],
            duplicateCount: 0,
            exportFiles: [],
            trash: [],
          }),
        };
      }
      if (url === "/api/calendar/exports/list") {
        return {ok: true, json: async () => ({files: fourFiles, total: fourFiles.length, scannedAt: "2026-12-14T10:00:00"})};
      }
      if (url === "/api/calendar/exports/save-to-folder" && opts?.method === "POST") {
        const body = JSON.parse(String(opts.body || "{}"));
        return {
          ok: true,
          json: async () => ({
            savedCount: body.fileIds.length,
            destinationDir: body.destinationDir,
            savedFiles: body.fileIds.map((id: string) => {
              const filename = id.split("::").pop() || "file";
              return {id, filename, path: `${body.destinationDir}\\${filename}`, size: 100};
            }),
            errors: [],
          }),
        };
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    const {container} = render(<CalendarTool onBack={() => {}}/>);
    await waitFor(() => expect(screen.getByRole("button", {name: /↓ Scarica calendario/i})).not.toBeNull());

    fireEvent.click(screen.getByRole("button", {name: /↓ Scarica calendario/i}));
    const downloadDialog = await waitFor(() => screen.getByRole("dialog", {name: /Scarica calendario/i}));
    await waitFor(() => expect(within(downloadDialog).getByText("Calendario_Eventi.xlsx")).not.toBeNull());

    fireEvent.click(within(downloadDialog).getByLabelText("Seleziona tutto"));
    fireEvent.click(within(downloadDialog).getByRole("button", {name: /↓ Scarica selezionati \(4\)/i}));
    await waitFor(() => expect(within(downloadDialog).getByText(/4 file salvati in C:\\DownloadLocali/i)).not.toBeNull());
    fireEvent.click(within(downloadDialog).getByRole("button", {name: "Chiudi"}));

    const banners = container.querySelectorAll(".calBanner.ok");
    expect(banners).toHaveLength(1);
    expect(container.querySelector(".ocr-saved-path")).toBeNull();
    const banner = banners[0] as HTMLElement;

    expect(within(banner).getByText("Download completato · 4 file")).not.toBeNull();
    // Di default mostra gli ultimi 3 in ordine dal più recente al meno recente (ANC.pdf, pubblico.pdf, docx)
    const initialNames = Array.from(banner.querySelectorAll(".calBannerFileName")).map(el => el.textContent);
    expect(initialNames).toEqual([
      "Calendario_Eventi_ANC.pdf",
      "Calendario_Eventi_pubblico.pdf",
      "Calendario_Eventi.docx",
    ]);
    expect(within(banner).queryByText("Calendario_Eventi.xlsx")).toBeNull();

    // Toggle Mostra tutti (4) -> espande tutti e 4 dentro lo stesso banner
    fireEvent.click(within(banner).getByRole("button", {name: "Mostra tutti (4)"}));
    expect(Array.from(banner.querySelectorAll(".calBannerFileName")).map(el => el.textContent)).toEqual([
      "Calendario_Eventi_ANC.pdf",
      "Calendario_Eventi_pubblico.pdf",
      "Calendario_Eventi.docx",
      "Calendario_Eventi.xlsx",
    ]);

    // Mostra nella cartella sul 4° file (Calendario_Eventi.xlsx) evidenzia il file esatto
    const revealButtons = within(banner).getAllByRole("button", {name: "Mostra nella cartella"});
    expect(revealButtons).toHaveLength(4);
    fireEvent.click(revealButtons[3]);
    expect(showItemInFolderSpy).toHaveBeenCalledWith("C:\\DownloadLocali\\Calendario_Eventi.xlsx");

    // Toggle Mostra meno -> richiude a 3 righe
    fireEvent.click(within(banner).getByRole("button", {name: "Mostra meno"}));
    expect(banner.querySelectorAll(".calBannerFileName")).toHaveLength(3);
    expect(within(banner).getByRole("button", {name: "Mostra tutti (4)"})).not.toBeNull();

    // Chiudi -> rimuove l'intero banner
    fireEvent.click(within(banner).getByRole("button", {name: "Chiudi"}));
    expect(container.querySelector(".calBanner.ok")).toBeNull();
  });
});
