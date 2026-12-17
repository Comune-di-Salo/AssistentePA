// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import {CalendarStatsTool} from "../src/CalendarStatsTool";
import {getTodayIso} from "../src/calendarAlerts";
import {resolveStatsDateRange} from "../src/calendarStats";
import type {CalendarEvent, CalendarSpace, CalendarStateResponse} from "../src/types";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete (window as any).pdfSuiteDesktop;
});

function buildSampleSpaces(): CalendarSpace[] {
  return [
    {id: "sala_provveditori", name: "Sala Provveditori", color: "#00e600", textColor: "#0b2e13", domain: "spazi", checkConflicts: true},
    {id: "biblioteca_aula_corsi", name: "Biblioteca Aula Corsi", color: "#a21caf", textColor: "#ffffff", domain: "spazi", checkConflicts: true},
    {id: "piazza_vittoria", name: "Piazza Vittoria", color: "#e2e8f0", textColor: "#1e293b", domain: "manifestazioni", checkConflicts: false},
  ];
}

function buildSampleEvents(): CalendarEvent[] {
  const today = getTodayIso();
  const curYear = Number(today.slice(0, 4));
  const prevYear = curYear - 1;
  return [
    {
      id: "evt-1",
      title: "Corso digitale",
      description: "",
      startDate: `${curYear}-03-14`,
      endDate: `${curYear}-03-14`,
      startTime: "10:00",
      endTime: "12:00",
      openingTime: "",
      space: "Biblioteca Aula Corsi",
      spaceColor: "#a21caf",
      backupSpace: "",
      category: "corso",
      nature: "comunale",
      visibility: "pubblico",
      domain: "spazi",
      status: "confermato",
      organizer: "Biblioteca",
      ancRequested: true,
      ancNotes: "Apertura sala",
      ancNotified: true,
      serviceNote: "ANC",
      internalNotes: "",
      updatedAt: `${curYear}-03-01T10:00:00`,
    },
    {
      id: "evt-2",
      title: "Riunione tecnica",
      description: "",
      startDate: `${curYear}-05-16`,
      endDate: `${curYear}-05-16`,
      startTime: "15:00",
      endTime: "17:00",
      openingTime: "",
      space: "Sala Provveditori",
      spaceColor: "#00e600",
      backupSpace: "",
      category: "assemblea",
      nature: "istituzionale",
      visibility: "privato",
      domain: "istituzionale",
      status: "da_confermare",
      organizer: "Ufficio Tecnico",
      ancRequested: false,
      serviceNote: "",
      internalNotes: "Uso interno",
      updatedAt: `${curYear}-05-01T09:00:00`,
    },
    {
      id: "evt-3",
      title: "Concerto sul lago",
      description: "",
      startDate: `${curYear}-07-18`,
      endDate: `${curYear}-07-18`,
      startTime: "21:00",
      endTime: "23:00",
      openingTime: "",
      space: "Piazza Vittoria",
      spaceColor: "#e2e8f0",
      backupSpace: "",
      category: "evento",
      nature: "patrocinata",
      visibility: "pubblico",
      domain: "manifestazioni",
      status: "confermato",
      organizer: "Pro Loco",
      ancRequested: true,
      ancNotified: false,
      serviceNote: "ANC",
      internalNotes: "",
      updatedAt: `${curYear}-07-01T09:00:00`,
    },
    {
      id: "evt-4",
      title: "Festival anno precedente",
      description: "",
      startDate: `${prevYear}-09-12`,
      endDate: `${prevYear}-09-12`,
      startTime: "18:00",
      endTime: "22:00",
      openingTime: "",
      space: "Piazza Vittoria",
      spaceColor: "#e2e8f0",
      backupSpace: "",
      category: "evento",
      nature: "terzi",
      visibility: "pubblico",
      domain: "manifestazioni",
      status: "confermato",
      organizer: "Associazione",
      ancRequested: false,
      serviceNote: "",
      internalNotes: "",
      updatedAt: `${prevYear}-09-01T09:00:00`,
    },
    {
      id: "evt-5",
      title: "Laboratorio in Aula Corsi",
      description: "",
      startDate: `${curYear}-03-21`,
      endDate: `${curYear}-03-21`,
      startTime: "09:30",
      endTime: "11:30",
      openingTime: "",
      space: "Biblioteca Aula Corsi",
      spaceColor: "#a21caf",
      backupSpace: "",
      category: "corso",
      nature: "comunale",
      visibility: "pubblico",
      domain: "spazi",
      status: "confermato",
      organizer: "Biblioteca",
      ancRequested: false,
      serviceNote: "",
      internalNotes: "",
      updatedAt: `${curYear}-03-02T09:00:00`,
    },
  ];
}

function buildState(): CalendarStateResponse {
  return {
    configured: true,
    exists: true,
    writable: true,
    config: {
      rootDir: "C:\\Cal",
      filePrefix: "Cal_",
      autoExport: false,
      docTitle: "Calendario Eventi",
      docSubtitle: "",
      docBanner: "",
      entityName: "Città di Salò",
    },
    dataDir: "C:\\Cal\\_dati_calendario",
    events: buildSampleEvents(),
    spaces: buildSampleSpaces(),
    meta: {
      entityName: "Città di Salò",
      title: "Calendario Eventi",
      subtitle: "",
      banner: "",
      lastUpdated: "",
      lastExported: "",
    },
    conflicts: [],
    exportFiles: [],
  };
}

describe("Dashboard Statistiche Calendario (sola lettura)", () => {
  it("calcola correttamente i preset temporali inclusi Ultimi 6 mesi e Prossimi 6 mesi", () => {
    expect(resolveStatsDateRange("last_6_months", "", "", "2026-08-31")).toEqual({
      from: "2026-02-28",
      to: "2026-08-31",
    });
    expect(resolveStatsDateRange("next_6_months", "", "", "2026-08-31")).toEqual({
      from: "2026-08-31",
      to: "2027-02-28",
    });
    expect(resolveStatsDateRange("prev_year", "", "", "2026-12-17")).toEqual({
      from: "2025-01-01",
      to: "2025-12-31",
    });
  });

  it("mostra i 4 KPI, filtra in tempo reale (inclusa Biblioteca Aula Corsi) e gestisce 0 eventi senza errori", () => {
    render(
      <CalendarStatsTool
        calState={buildState()}
        onBack={() => {}}
      />
    );

    const kpiSection = screen.getByLabelText("Indicatori chiave calendario");
    const filterBar = screen.getByLabelText("Filtri interattivi statistiche calendario");
    expect(within(kpiSection).getByText("4")).not.toBeNull();
    expect(within(kpiSection).getByText("50,0%")).not.toBeNull();
    expect(within(kpiSection).getByText("Biblioteca Aula Corsi")).not.toBeNull();

    // Cambia preset ad Anno precedente -> solo 1 evento
    fireEvent.click(screen.getByRole("button", {name: "Anno precedente"}));
    expect(within(filterBar).getByRole("status").textContent).toMatch(/1\s+evento filtrato/i);

    // Tutto lo storico -> tutti e 5 gli eventi
    fireEvent.click(screen.getByRole("button", {name: "Tutto lo storico"}));
    expect(within(filterBar).getByRole("status").textContent).toMatch(/5\s+eventi filtrati/i);

    // Filtro multi-selezione Spazi/Sale su Biblioteca Aula Corsi
    fireEvent.click(screen.getByRole("button", {name: /Spazi \/ Sale/i}));
    const spacesDialog = screen.getByRole("dialog", {name: "Filtro Spazi e Sale"});
    fireEvent.click(within(spacesDialog).getByLabelText("Biblioteca Aula Corsi"));
    expect(within(filterBar).getByRole("status").textContent).toMatch(/2\s+eventi filtrati/i);

    // Filtro Visibilità: Uso interno (incompatibile con gli eventi di Biblioteca Aula Corsi -> 0 eventi)
    fireEvent.click(screen.getByRole("button", {name: /Visibilità/i}));
    const visDialog = screen.getByRole("dialog", {name: "Filtro Visibilità"});
    fireEvent.click(within(visDialog).getByLabelText("Uso interno"));
    expect(within(filterBar).getByRole("status").textContent).toMatch(/0\s+eventi filtrati/i);
    expect(screen.getByText("Nessun evento corrisponde ai filtri impostati")).not.toBeNull();
    expect(document.body.textContent).not.toContain("NaN");
    expect(document.body.textContent).not.toContain("Infinity");

    // Reimposta filtri -> torna ad Anno corrente (4 eventi)
    fireEvent.click(screen.getAllByRole("button", {name: "Reimposta filtri"})[0]);
    expect(within(filterBar).getByRole("status").textContent).toMatch(/4\s+eventi filtrati/i);
  });

  it("supporta switch grafici, ordinamento tabella, refresh read-only e generazione report con Mostra nella cartella", async () => {
    const showItemInFolder = vi.fn(async () => {});
    const saveFile = vi.fn(async () => ({
      path: "C:\\Report\\Cal_statistiche_report.pdf",
      cancelled: false,
    }));
    (window as any).pdfSuiteDesktop = {saveFile, showItemInFolder};

    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/calendar/stats/data") {
        return {
          ok: true,
          json: async () => buildState(),
        };
      }
      if (url === "/api/calendar/stats/report") {
        const body = JSON.parse(String(init?.body || "{}"));
        expect(body.title).toBe("Report Annuale Cultura");
        expect(body.format).toBe("pdf");
        expect(body.sections.kpi).toBe(true);
        expect(Array.isArray(body.eventIds)).toBe(true);
        return {
          ok: true,
          headers: {
            get: (k: string) =>
              k.toLowerCase() === "content-disposition"
                ? 'attachment; filename="Cal_statistiche_report.pdf"'
                : "application/pdf",
          },
          blob: async () => new Blob(["%PDF-1.4\n%test"], {type: "application/pdf"}),
        };
      }
      throw new Error(`Unexpected endpoint: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <CalendarStatsTool
        calState={buildState()}
        onBack={() => {}}
      />
    );

    // Toggle grafico mensile Linea / Barre
    fireEvent.click(screen.getByRole("button", {name: "Linea"}));
    expect(screen.getByRole("button", {name: "Linea"}).getAttribute("aria-pressed")).toBe("true");

    // Tabella riepilogativa: passa a Per Tipologia e ordina per nome
    fireEvent.click(screen.getByRole("button", {name: "Per Tipologia"}));
    fireEvent.click(screen.getByRole("button", {name: /^Tipologia/}));
    const summaryTable = screen.getByLabelText("Tabella riepilogativa dettagliata");
    expect(within(summaryTable).getByText("Corso / Laboratorio")).not.toBeNull();

    // Refresh dati in sola lettura
    fireEvent.click(screen.getByRole("button", {name: "Aggiorna dati"}));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/calendar/stats/data"));

    // Compila titolo report e genera PDF
    fireEvent.change(screen.getByLabelText("Titolo del report"), {
      target: {value: "Report Annuale Cultura"},
    });
    fireEvent.click(screen.getByRole("button", {name: "Genera report PDF"}));

    await waitFor(() =>
      expect(screen.getByRole("button", {name: "Mostra nella cartella"})).not.toBeNull()
    );
    fireEvent.click(screen.getByRole("button", {name: "Mostra nella cartella"}));
    expect(showItemInFolder).toHaveBeenCalledWith("C:\\Report\\Cal_statistiche_report.pdf");
  });
});
