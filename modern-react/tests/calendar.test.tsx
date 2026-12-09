// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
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

    await waitFor(() => expect(screen.getByText(/Modifica attiva/i)).not.toBeNull());
    expect(screen.getByRole("button", {name: "+ Nuovo evento"})).not.toBeNull();
    expect(screen.getByRole("button", {name: /Aggiorna i 5 file SharePoint/i})).not.toBeNull();
  });

  it("visualizza eventi, conflitti sale, vista Tabella mese e permette creazione e aggiornamento export SharePoint", async () => {
    const events: any[] = [
      {
        id: "evt_1",
        title: "Corso Tema Cinema",
        description: "Laboratorio ragazzi",
        startDate: "2027-02-03",
        endDate: "2027-02-03",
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
    expect(screen.getByRole("button", {name: /↓ PDF uso interno/i})).not.toBeNull();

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
    expect(screen.queryByRole("option", {name: /Centro Sociale Palestra/i})).toBeNull();

    // Scegli "Altro", inserisci un doppione -> deve avvisare che esiste già
    fireEvent.mouseDown(screen.getByRole("button", {name: /\+ Altro/i}));
    const otherInput = screen.getByLabelText("Specifica nuovo spazio Altro");
    fireEvent.change(otherInput, {target: {value: "sala dei provveditori"}});
    expect(screen.getByText(/esiste già nell'elenco come/i)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: /Usa «Sala Provveditori»/i}));

    // Compila ora inizio, ora fine e organizzatore obbligatori per stato Confermato
    fireEvent.change(screen.getByLabelText("Ora inizio"), {target: {value: "10:00"}});
    fireEvent.change(screen.getByLabelText("Ora fine"), {target: {value: "11:30"}});
    fireEvent.change(screen.getByLabelText("Organizzatore evento"), {target: {value: "Comune"}});

    fireEvent.click(screen.getByRole("button", {name: "Aggiungi evento"}));
    await waitFor(() => expect(screen.getByText(/aggiunto al calendario/i)).not.toBeNull());

    // Forza aggiornamento 5 file SharePoint
    fireEvent.click(screen.getByRole("button", {name: /Aggiorna i 5 file SharePoint/i}));
    await waitFor(() => expect(screen.getByText(/Aggiornati in SharePoint: Calendario_Eventi\.docx/i)).not.toBeNull());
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
    expect(screen.getByRole("button", {name: /↓ File ANC \(PDF\)/i})).not.toBeNull();
    // In canale stabile (isBeta=false) il pulsante Elimina tutti gli eventi NON deve comparire
    expect(screen.queryByRole("button", {name: /Elimina tutti gli eventi \(BETA\)/i})).toBeNull();
  });

  it("mostra il pulsante Elimina tutti gli eventi solo in versione Beta", async () => {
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
    const makeState = () => ({
      configured: true,
      exists: true,
      writable: true,
      config: {rootDir: "C:\\SharePoint\\Calendario", filePrefix: "Calendario_Eventi", autoExport: true, docTitle: "CALENDARIO EVENTI", docSubtitle: "", docBanner: "", entityName: "Città di Salò"},
      dataDir: "C:\\SharePoint\\Calendario\\_dati_calendario",
      events: cleared ? [] : [sampleEv],
      spaces: SAMPLE_SPACES,
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [],
      duplicateCount: 0,
      exportFiles: [],
    });

    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.stubGlobal("fetch", vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events/clear" && opts?.method === "POST") {
        cleared = true;
        return {ok: true, json: async () => ({removedCount: 1, exportResult: null, state: makeState()})};
      }
      throw new Error(`Richiesta inattesa: ${url}`);
    }));

    render(<CalendarTool onBack={() => {}} isBeta/>);
    const delAllBtn = await waitFor(() => screen.getByRole("button", {name: /Elimina tutti gli eventi \(BETA\)/i}));
    fireEvent.click(delAllBtn);
    await waitFor(() => expect(screen.getByText(/Calendario svuotato \(1 eventi rimossi\)/i)).not.toBeNull());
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
      conflicts: [],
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
    expect(screen.getByText("Cerimonia civica")).not.toBeNull();

    // Filtro rapido Centro Sociale -> mostra entrambe le sale del Centro Sociale, nasconde Biblioteca e Provveditori
    fireEvent.click(screen.getByRole("button", {name: "Centro Sociale"}));
    expect(screen.getByText("Corso ginnastica")).not.toBeNull();
    expect(screen.getByText("Riunione comitato")).not.toBeNull();
    expect(screen.queryByText("Letture animate")).toBeNull();
    expect(screen.queryByText("Cerimonia civica")).toBeNull();

    // Filtro rapido Biblioteca -> mostra solo Biblioteca
    fireEvent.click(screen.getByRole("button", {name: "Biblioteca"}));
    expect(screen.getByText("Letture animate")).not.toBeNull();
    expect(screen.queryByText("Corso ginnastica")).toBeNull();
    expect(screen.queryByText("Cerimonia civica")).toBeNull();

    // Filtro rapido Sala Provveditori -> mostra solo Sala Provveditori
    fireEvent.click(screen.getByRole("button", {name: "Sala Provveditori"}));
    expect(screen.getByText("Cerimonia civica")).not.toBeNull();
    expect(screen.queryByText("Letture animate")).toBeNull();

    // Ripristina tutti gli spazi
    fireEvent.click(screen.getByRole("button", {name: "Tutti gli spazi"}));
    expect(screen.getByText("Corso ginnastica")).not.toBeNull();
    expect(screen.getByText("Letture animate")).not.toBeNull();
    expect(screen.getByText("Cerimonia civica")).not.toBeNull();
  });
});
