// @vitest-environment jsdom
import * as React from "react";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import {CalendarTool} from "../src/CalendarTool";
import {
  CUSTOM_QUICK_FILTERS_STORAGE_KEY,
  describeCustomFilterDateRange,
  loadCustomQuickFilters,
  MAX_CUSTOM_QUICK_FILTERS,
  matchesCustomQuickFilter,
  resolveCustomFilterDateRange,
  saveCustomQuickFilters,
  type CalendarCustomQuickFilter,
} from "../src/calendarCustomFilters";
import type {CalendarEvent} from "../src/types";

const SAMPLE_SPACES = [
  {id: "sala_provveditori", name: "Sala Provveditori", color: "#00e600", textColor: "#0b2e13", domain: "spazi" as const, checkConflicts: true},
  {id: "biblioteca_auditorium", name: "Biblioteca Auditorium", color: "#e81cff", textColor: "#ffffff", domain: "spazi" as const, checkConflicts: true},
  {id: "biblioteca_aula_corsi", name: "Biblioteca Aula Corsi", color: "#a21caf", textColor: "#ffffff", domain: "spazi" as const, checkConflicts: true},
  {id: "centro_sociale_sala_conferenze", name: "Centro Sociale Sala Conferenze", color: "#00d4ff", textColor: "#083344", domain: "spazi" as const, checkConflicts: true},
];

function makeSampleEvent(overrides: Partial<CalendarEvent> = {}): CalendarEvent {
  return {
    id: "evt_1",
    title: "Corso Digitale Biblioteca",
    description: "Incontro formativo",
    startDate: "2026-12-20",
    endDate: "2026-12-20",
    startTime: "10:00",
    endTime: "12:00",
    openingTime: "",
    space: "Biblioteca Aula Corsi",
    spaceColor: "#a21caf",
    backupSpace: "",
    category: "corso",
    nature: "comunale",
    visibility: "pubblico",
    tags: ["Cultura"],
    domain: "spazi",
    status: "confermato",
    organizer: "Comune",
    ancRequested: false,
    ancNotes: "",
    serviceNote: "",
    internalNotes: "",
    updatedAt: "2026-12-17T10:00:00",
    created_by: {full_name: "Mario Rossi", email: "mario@comune.salo.bs.it", at: "2026-12-17T09:00:00"},
    ...overrides,
  };
}

function makeFilter(overrides: Partial<CalendarCustomQuickFilter> = {}): CalendarCustomQuickFilter {
  return {
    id: "cf_1",
    name: "Test",
    spaces: [],
    categories: [],
    natures: [],
    visibilities: [],
    statuses: [],
    authors: [],
    tags: [],
    onlyAnc: false,
    onlyIncomplete: false,
    datePreset: "all",
    dateFrom: "",
    dateTo: "",
    createdAt: "2026-12-17T10:00:00.000Z",
    updatedAt: "2026-12-17T10:00:00.000Z",
    ...overrides,
  };
}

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
  memoryStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("calendarCustomFilters — logica pura e persistenza locale", () => {
  it("risolve correttamente tutti i preset dinamici e le date personalizzate", () => {
    const today = "2026-12-17";
    expect(resolveCustomFilterDateRange({datePreset: "all", dateFrom: "", dateTo: ""}, today)).toEqual({from: "", to: ""});
    expect(resolveCustomFilterDateRange({datePreset: "from_today", dateFrom: "", dateTo: ""}, today)).toEqual({from: "2026-12-17", to: ""});
    expect(resolveCustomFilterDateRange({datePreset: "until_today", dateFrom: "", dateTo: ""}, today)).toEqual({from: "", to: "2026-12-17"});
    expect(resolveCustomFilterDateRange({datePreset: "next_30_days", dateFrom: "", dateTo: ""}, today)).toEqual({from: "2026-12-17", to: "2027-01-15"});
    expect(resolveCustomFilterDateRange({datePreset: "current_year", dateFrom: "", dateTo: ""}, today)).toEqual({from: "2026-01-01", to: "2026-12-31"});

    expect(
      resolveCustomFilterDateRange({datePreset: "custom", dateFrom: "2027-01-01", dateTo: ""}, today)
    ).toEqual({from: "2027-01-01", to: ""});
    expect(
      resolveCustomFilterDateRange({datePreset: "custom", dateFrom: "", dateTo: "2027-03-31"}, today)
    ).toEqual({from: "", to: "2027-03-31"});
    expect(
      describeCustomFilterDateRange({datePreset: "custom", dateFrom: "2027-01-01", dateTo: ""})
    ).toBe("Dal 01/01/2027 in poi");
    expect(
      describeCustomFilterDateRange({datePreset: "custom", dateFrom: "", dateTo: "2027-03-31"})
    ).toBe("Fino al 31/03/2027");
  });

  it("filtra per criteri multipli (spazi inclusa Biblioteca Aula Corsi, stati, autori, tag, ANC, dati mancanti) e tollera spazi assenti", () => {
    const ev1 = makeSampleEvent({
      id: "e1",
      space: "Biblioteca Aula Corsi",
      category: "corso",
      nature: "comunale",
      visibility: "pubblico",
      status: "confermato",
      tags: ["Cultura", "Bambini"],
      ancRequested: true,
    });
    const ev2 = makeSampleEvent({
      id: "e2",
      space: "Sala Provveditori",
      category: "incontro",
      nature: "patrocinata",
      visibility: "privato",
      status: "da_confermare",
      tags: ["Musica"],
      ancRequested: false,
      internalNotes: "",
      created_by: undefined,
    });

    const multiFilter = makeFilter({
      spaces: ["Biblioteca Aula Corsi", "Spazio Rimosso"],
      categories: ["corso", "evento"],
      natures: ["comunale"],
      visibilities: ["pubblico"],
      statuses: ["confermato"],
      authors: ["Mario Rossi"],
      tags: ["Bambini"],
      onlyAnc: true,
    });

    expect(matchesCustomQuickFilter(ev1, multiFilter, "2026-12-17")).toBe(true);
    expect(matchesCustomQuickFilter(ev2, multiFilter, "2026-12-17")).toBe(false);

    const incompleteFilter = makeFilter({
      authors: ["__unknown__"],
      onlyIncomplete: true,
    });
    expect(matchesCustomQuickFilter(ev1, incompleteFilter, "2026-12-17")).toBe(false);
    expect(matchesCustomQuickFilter(ev2, incompleteFilter, "2026-12-17")).toBe(true);

    const removedSpaceOnly = makeFilter({spaces: ["Spazio Non Piu Presente"]});
    expect(matchesCustomQuickFilter(ev1, removedSpaceOnly, "2026-12-17")).toBe(false);
  });

  it("impone il limite massimo di 5 filtri nel salvataggio locale", () => {
    const six = Array.from({length: 6}, (_, idx) => makeFilter({id: `cf_${idx + 1}`, name: `Filtro ${idx + 1}`}));
    saveCustomQuickFilters(six);
    const loaded = loadCustomQuickFilters();
    expect(loaded).toHaveLength(MAX_CUSTOM_QUICK_FILTERS);
    expect(loaded.map(f => f.name)).toEqual(["Filtro 1", "Filtro 2", "Filtro 3", "Filtro 4", "Filtro 5"]);
  });
});

describe("CalendarTool — Filtri rapidi personalizzati e scaricamento diretto", () => {
  function setupCalendarFetchMock(events: CalendarEvent[], onExport?: (req: {ids: string[]; format: string}) => void) {
    const makeState = () => ({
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
      events,
      spaces: SAMPLE_SPACES,
      meta: {entityName: "Città di Salò", title: "CALENDARIO EVENTI", subtitle: "", banner: "", lastUpdated: "", lastExported: ""},
      conflicts: [],
      exportFiles: [],
      trash: [],
      operatorProfile: {first_name: "Mario", last_name: "Rossi", email: "mario@comune.salo.bs.it", full_name: "Mario Rossi", configured: true},
    });

    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === "/api/calendar/state") return {ok: true, json: async () => makeState()};
      if (url === "/api/calendar/events/export-selected" && opts?.method === "POST") {
        const body = JSON.parse(String(opts.body || "{}"));
        onExport?.(body);
        return {ok: true, blob: async () => new Blob(["EXPORT_DATA"])};
      }
      throw new Error(`Richiesta inattesa (nessuna scrittura SharePoint ammessa): ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("crea, modifica ed elimina filtri rapidi personalizzati in locale, applica il limite 5 e gestisce l'export diretto con banner verde", async () => {
    const evBiblio = makeSampleEvent({
      id: "evt_biblio",
      title: "Corso Biblioteca Q1",
      startDate: "2027-01-15",
      endDate: "2027-01-15",
      space: "Biblioteca Aula Corsi",
      status: "confermato",
      ancRequested: true,
    });
    const evSala = makeSampleEvent({
      id: "evt_sala",
      title: "Riunione Provveditori",
      startDate: "2027-01-20",
      endDate: "2027-01-20",
      space: "Sala Provveditori",
      status: "da_confermare",
      ancRequested: false,
    });
    const evFutureOut = makeSampleEvent({
      id: "evt_giugno",
      title: "Evento Estivo Biblioteca",
      startDate: "2027-06-10",
      endDate: "2027-06-10",
      space: "Biblioteca Aula Corsi",
      status: "confermato",
      ancRequested: true,
    });

    const exportCalls: Array<{ids: string[]; format: string}> = [];
    const fetchMock = setupCalendarFetchMock([evBiblio, evSala, evFutureOut], req => exportCalls.push(req));
    const showItemInFolderMock = vi.fn(async () => {});
    const saveFileMock = vi.fn(async ({defaultPath}: {defaultPath: string}) => ({
      path: `C:\\Downloads\\${defaultPath}`,
    }));
    (window as any).pdfSuiteDesktop = {
      saveFile: saveFileMock,
      showItemInFolder: showItemInFolderMock,
    };

    render(<CalendarTool onBack={() => {}}/>);

    const newBtn = await waitFor(() => screen.getByRole("button", {name: "+ Nuovo filtro rapido"}));
    // Sui filtri di sistema NON compare la riga di scaricamento diretto
    expect(screen.queryByText(/Scarica direttamente:/i)).toBeNull();

    // Crea un filtro personalizzato tramite la modale
    fireEvent.click(newBtn);
    const dialog = await waitFor(() => screen.getByRole("dialog"));
    fireEvent.change(within(dialog).getByLabelText(/Nome filtro/i), {
      target: {value: "Biblioteca Q1"},
    });
    fireEvent.click(within(dialog).getByLabelText("Biblioteca Aula Corsi"));
    fireEvent.click(within(dialog).getByLabelText("Confermato"));
    fireEvent.change(within(dialog).getByLabelText("Data inizio"), {target: {value: "2027-01-01"}});
    fireEvent.change(within(dialog).getByLabelText("Data fine"), {target: {value: "2027-03-31"}});
    fireEvent.click(within(dialog).getByRole("button", {name: "Salva filtro"}));

    await waitFor(() => expect(screen.getByRole("button", {name: "Biblioteca Q1"})).not.toBeNull());
    expect(loadCustomQuickFilters()).toHaveLength(1);
    expect(window.localStorage.getItem(CUSTOM_QUICK_FILTERS_STORAGE_KEY)).toContain("Biblioteca Q1");

    // Attiva il filtro personalizzato -> passa alla vista Elenco per verificare i risultati e mostra i bottoni diretti
    fireEvent.click(screen.getByRole("button", {name: "Biblioteca Q1"}));
    fireEvent.click(screen.getByRole("tab", {name: /Elenco/i}));

    await waitFor(() => expect(screen.getByText("Corso Biblioteca Q1")).not.toBeNull());
    expect(screen.queryByText("Riunione Provveditori")).toBeNull();
    expect(screen.queryByText("Evento Estivo Biblioteca")).toBeNull();

    const exportBar = screen.getByRole("region", {name: "Esportazione diretta filtro Biblioteca Q1"});
    expect(within(exportBar).getByRole("button", {name: "↓ PDF"})).not.toBeNull();
    expect(within(exportBar).getByRole("button", {name: "↓ DOCX"})).not.toBeNull();
    expect(within(exportBar).getByRole("button", {name: "↓ Excel (.xlsx)"})).not.toBeNull();
    expect(within(exportBar).getByRole("button", {name: "↓ XML"})).not.toBeNull();

    // Esporta in PDF, DOCX, XLSX e XML -> verifica ID esatti e banner verde unificato (ultimi 3 + Mostra nella cartella)
    for (const [btnLabel, expectedFmt] of [
      ["↓ PDF", "pdf"],
      ["↓ DOCX", "docx"],
      ["↓ Excel (.xlsx)", "xlsx"],
      ["↓ XML", "xml"],
    ] as const) {
      const exportBtn = within(exportBar).getByRole("button", {name: btnLabel}) as HTMLButtonElement;
      await waitFor(() => expect(exportBtn.disabled).toBe(false));
      fireEvent.click(exportBtn);
      await waitFor(() =>
        expect(exportCalls.some(c => c.format === expectedFmt && c.ids.join(",") === "evt_biblio")).toBe(true)
      );
      await waitFor(() => expect(exportBtn.disabled).toBe(false));
    }

    const revealButtons = await waitFor(() => screen.getAllByRole("button", {name: "Mostra nella cartella"}));
    expect(revealButtons).toHaveLength(3);
    fireEvent.click(revealButtons[0]);
    expect(showItemInFolderMock).toHaveBeenCalledTimes(1);

    // Cliccando un filtro standard di sistema la riga export diretto scompare
    fireEvent.click(screen.getByRole("button", {name: "Biblioteca"}));
    expect(screen.queryByText(/Scarica direttamente:/i)).toBeNull();

    // Modifica del filtro tramite icona matita (es. cambio spazio su uno inesistente -> 0 eventi -> bottoni disabilitati)
    fireEvent.click(screen.getByRole("button", {name: "Modifica filtro Biblioteca Q1"}));
    const editDialog = await waitFor(() => screen.getByRole("dialog"));
    fireEvent.change(within(editDialog).getByLabelText(/Nome filtro/i), {
      target: {value: "Biblioteca Vuoto"},
    });
    // Deseleziona Biblioteca Aula Corsi e seleziona Sala Provveditori (ma stato è Confermato e evSala è da_confermare => 0 eventi)
    fireEvent.click(within(editDialog).getByLabelText("Biblioteca Aula Corsi"));
    fireEvent.click(within(editDialog).getByLabelText("Sala Provveditori"));
    fireEvent.click(within(editDialog).getByRole("button", {name: "Salva modifiche"}));

    const emptyFilterBtn = await waitFor(() => screen.getByRole("button", {name: "Biblioteca Vuoto"}));
    fireEvent.click(emptyFilterBtn);
    const emptyBar = await waitFor(() =>
      screen.getByRole("region", {name: "Esportazione diretta filtro Biblioteca Vuoto"})
    );
    expect(within(emptyBar).getByText(/Nessun evento corrisponde al filtro attivo/i)).not.toBeNull();
    expect((within(emptyBar).getByRole("button", {name: "↓ PDF"}) as HTMLButtonElement).disabled).toBe(true);
    expect((within(emptyBar).getByRole("button", {name: "↓ XML"}) as HTMLButtonElement).disabled).toBe(true);

    // Eliminazione con conferma rapida
    fireEvent.click(screen.getByRole("button", {name: "Elimina filtro Biblioteca Vuoto"}));
    fireEvent.click(screen.getByRole("button", {name: "Conferma"}));
    await waitFor(() => expect(screen.queryByRole("button", {name: "Biblioteca Vuoto"})).toBeNull());
    expect(loadCustomQuickFilters()).toHaveLength(0);

    // Nessuna chiamata di scrittura SharePoint mai eseguita
    const calledUrls = fetchMock.mock.calls.map(c => c[0]);
    expect(calledUrls.every(u => u === "/api/calendar/state" || u === "/api/calendar/events/export-selected")).toBe(true);
  });

  it("disabilita '+ Nuovo filtro rapido' e mostra l'avviso quando si raggiunge il limite massimo di 5 filtri", async () => {
    saveCustomQuickFilters(
      Array.from({length: 5}, (_, idx) => makeFilter({id: `cf_${idx + 1}`, name: `Preset ${idx + 1}`}))
    );
    setupCalendarFetchMock([makeSampleEvent()]);

    render(<CalendarTool onBack={() => {}}/>);

    const addBtn = (await waitFor(() =>
      screen.getByRole("button", {name: "+ Nuovo filtro rapido"})
    )) as HTMLButtonElement;
    expect(addBtn.disabled).toBe(true);
    expect(screen.getByText(/Limite massimo di 5 filtri personalizzati raggiunto/i)).not.toBeNull();
  });

  it("applica alla modale Nuovo filtro rapido personalizzato la struttura grafica coerente con Scarica calendario", async () => {
    setupCalendarFetchMock([makeSampleEvent()]);

    render(<CalendarTool onBack={() => {}}/>);

    const newBtn = await waitFor(() => screen.getByRole("button", {name: "+ Nuovo filtro rapido"}));
    fireEvent.click(newBtn);

    const dialog = await waitFor(() => screen.getByRole("dialog"));
    expect(dialog.classList.contains("dialog")).toBe(true);
    expect(dialog.classList.contains("calModal")).toBe(true);
    expect(dialog.classList.contains("calCustomModal")).toBe(true);
    expect(dialog.classList.contains("dialogCard")).toBe(false);

    expect(within(dialog).getByText("FILTRI LOCALI")).not.toBeNull();
    expect(
      within(dialog).getByRole("heading", {name: "Nuovo filtro rapido personalizzato"})
    ).not.toBeNull();

    expect(dialog.querySelector(".calCustomHeader")).not.toBeNull();
    expect(dialog.querySelector(".calCustomBody")).not.toBeNull();

    const footer = dialog.querySelector(".dialogActions.calModalActions.calDownloadFooter");
    expect(footer).not.toBeNull();
    const cancelBtn = within(dialog).getByRole("button", {name: "Annulla"});
    const saveBtn = within(dialog).getByRole("button", {name: "Salva filtro"});
    expect(cancelBtn.className).toContain("btn light");
    expect(saveBtn.className).toContain("btn primary");

    const closeBtn = within(dialog).getByRole("button", {name: "Chiudi finestra"});
    expect(closeBtn.className).toContain("squareBtn");
    fireEvent.click(closeBtn);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});
