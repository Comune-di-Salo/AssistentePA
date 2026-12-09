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
  {id: "biblioteca", name: "Biblioteca", color: "#e81cff", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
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
    expect(screen.getByRole("button", {name: /Aggiorna DOCX \/ Excel \/ PDF/i})).not.toBeNull();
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
    await waitFor(() => expect(screen.getByText("Corso Tema Cinema")).not.toBeNull());
    expect(screen.getByText(/1 sovrapposizione sala rilevata/i)).not.toBeNull();

    // Passa alla vista Tabella mese e verifica colonna ANC
    fireEvent.click(screen.getByRole("tab", {name: "Tabella mese"}));
    expect(screen.getByText("ANC / Servizi")).not.toBeNull();
    expect(screen.getByText("ANC")).not.toBeNull();

    // Crea un nuovo evento
    fireEvent.click(screen.getByRole("button", {name: "+ Nuovo evento"}));
    fireEvent.change(screen.getByPlaceholderText(/Concerto di Natale/i), {
      target: {value: "Matrimonio Civile"},
    });
    fireEvent.click(screen.getByRole("button", {name: "Aggiungi evento"}));
    await waitFor(() => expect(screen.getByText(/aggiunto al calendario/i)).not.toBeNull());

    // Forza aggiornamento 3 file SharePoint
    fireEvent.click(screen.getByRole("button", {name: /Aggiorna DOCX \/ Excel \/ PDF/i}));
    await waitFor(() => expect(screen.getByText(/Aggiornati in SharePoint: Calendario_Eventi\.docx/i)).not.toBeNull());
  });
});
