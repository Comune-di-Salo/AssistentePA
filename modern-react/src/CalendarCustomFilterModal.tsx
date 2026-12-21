import * as React from "react";
import {getTodayIso} from "./calendarAlerts";
import {
  createEmptyCustomFilterDraft,
  DATE_PRESET_OPTIONS,
  describeCustomFilterDateRange,
  matchesCustomQuickFilter,
  UNKNOWN_AUTHOR_TOKEN,
  validateCustomQuickFilterDraft,
  type CalendarCustomQuickFilter,
  type CalendarCustomQuickFilterDraft,
  type CustomFilterDatePreset,
} from "./calendarCustomFilters";
import {
  getEventRooms,
  type CalendarCategory,
  CalendarEvent,
  CalendarNature,
  CalendarSpace,
  CalendarStatus,
  CalendarVisibility,
} from "./types";

function toggleArrayValue<T extends string>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter(x => x !== value) : [...list, value];
}

export function CalendarCustomFilterModal({
  open,
  editingFilter,
  spaces,
  events,
  categoryLabels,
  natureLabels,
  visibilityLabels,
  statusLabels,
  presetTags,
  authorOptions,
  unknownAuthorLabel,
  onSave,
  onClose,
}: {
  open: boolean;
  editingFilter: CalendarCustomQuickFilter | null;
  spaces: CalendarSpace[];
  events: CalendarEvent[];
  categoryLabels: Record<CalendarCategory, string>;
  natureLabels: Record<CalendarNature, string>;
  visibilityLabels: Record<CalendarVisibility, string>;
  statusLabels: Record<CalendarStatus, string>;
  presetTags: string[];
  authorOptions: {authors: string[]; hasUnknown: boolean};
  unknownAuthorLabel: string;
  onSave: (draft: CalendarCustomQuickFilterDraft) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = React.useState<CalendarCustomQuickFilterDraft>(() =>
    createEmptyCustomFilterDraft()
  );
  const [spaceQuery, setSpaceQuery] = React.useState("");
  const [formError, setFormError] = React.useState("");

  React.useEffect(() => {
    if (!open) return;
    if (editingFilter) {
      setDraft({
        id: editingFilter.id,
        name: editingFilter.name,
        spaces: [...editingFilter.spaces],
        categories: [...editingFilter.categories],
        natures: [...editingFilter.natures],
        visibilities: [...editingFilter.visibilities],
        statuses: [...editingFilter.statuses],
        authors: [...editingFilter.authors],
        tags: [...editingFilter.tags],
        onlyAnc: Boolean(editingFilter.onlyAnc),
        onlyIncomplete: Boolean(editingFilter.onlyIncomplete),
        datePreset: editingFilter.datePreset || "all",
        dateFrom: editingFilter.dateFrom || "",
        dateTo: editingFilter.dateTo || "",
      });
    } else {
      setDraft(createEmptyCustomFilterDraft());
    }
    setSpaceQuery("");
    setFormError("");
  }, [open, editingFilter]);

  React.useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const allSpaceChoices = React.useMemo(() => {
    const map = new Map<string, {name: string; color?: string; removed?: boolean}>();
    for (const sp of spaces) {
      const clean = (sp.name || "").trim();
      if (!clean) continue;
      map.set(clean.toLocaleLowerCase("it"), {name: clean, color: sp.color});
    }
    for (const ev of events) {
      for (const raw of [...getEventRooms(ev), ev.backupSpace]) {
        const clean = (raw || "").trim();
        if (!clean) continue;
        const key = clean.toLocaleLowerCase("it");
        if (!map.has(key)) map.set(key, {name: clean, color: ev.spaceColor});
      }
    }
    for (const raw of draft.spaces) {
      const clean = (raw || "").trim();
      if (!clean) continue;
      const key = clean.toLocaleLowerCase("it");
      if (!map.has(key)) map.set(key, {name: clean, removed: true});
    }
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name, "it"));
  }, [draft.spaces, events, spaces]);

  const visibleSpaceChoices = React.useMemo(() => {
    const q = spaceQuery.trim().toLocaleLowerCase("it");
    if (!q) return allSpaceChoices;
    return allSpaceChoices.filter(
      sp => sp.name.toLocaleLowerCase("it").includes(q) || draft.spaces.includes(sp.name)
    );
  }, [allSpaceChoices, draft.spaces, spaceQuery]);

  const allAuthorChoices = React.useMemo(() => {
    const set = new Set<string>(authorOptions.authors);
    for (const a of draft.authors) {
      if (a && a !== UNKNOWN_AUTHOR_TOKEN) set.add(a);
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b, "it"));
  }, [authorOptions.authors, draft.authors]);

  const allTagChoices = React.useMemo(() => {
    const map = new Map<string, string>();
    for (const t of presetTags) {
      const clean = t.trim();
      if (clean) map.set(clean.toLocaleLowerCase("it"), clean);
    }
    for (const ev of events) {
      for (const t of ev.tags || []) {
        const clean = String(t || "").trim();
        if (clean && !map.has(clean.toLocaleLowerCase("it"))) {
          map.set(clean.toLocaleLowerCase("it"), clean);
        }
      }
    }
    for (const t of draft.tags) {
      const clean = t.trim();
      if (clean && !map.has(clean.toLocaleLowerCase("it"))) {
        map.set(clean.toLocaleLowerCase("it"), clean);
      }
    }
    return Array.from(map.values()).sort((a, b) => a.localeCompare(b, "it"));
  }, [draft.tags, events, presetTags]);

  const todayStr = React.useMemo(() => getTodayIso(), []);
  const matchingPreviewCount = React.useMemo(
    () => events.filter(ev => matchesCustomQuickFilter(ev, draft, todayStr)).length,
    [draft, events, todayStr]
  );

  if (!open) return null;

  const handlePresetSelect = (preset: CustomFilterDatePreset) => {
    setFormError("");
    if (preset === "custom") {
      setDraft(prev => ({...prev, datePreset: "custom"}));
    } else {
      setDraft(prev => ({...prev, datePreset: preset, dateFrom: "", dateTo: ""}));
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const err = validateCustomQuickFilterDraft(draft);
    if (err) {
      setFormError(err);
      return;
    }
    onSave({
      ...draft,
      name: draft.name.trim(),
    });
  };

  return (
    <div
      className="dialogBackdrop"
      onMouseDown={e => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="dialog calModal calCustomModal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="calCustomFilterModalTitle"
      >
        <div className="calCustomHeader">
          <div className="dialogTop">
            <div>
              <div className="eyebrow">FILTRI LOCALI</div>
              <h2 id="calCustomFilterModalTitle">
                {editingFilter ? "Modifica filtro rapido personalizzato" : "Nuovo filtro rapido personalizzato"}
              </h2>
            </div>
            <button type="button" className="squareBtn" onClick={onClose} aria-label="Chiudi finestra">
              ✕
            </button>
          </div>

          <p className="calDownloadDesc">
            Salvato solo in locale su questo PC (nessuna sincronizzazione su SharePoint). Nelle sezioni con
            checkbox lasciate vuote verranno inclusi tutti i valori.
          </p>

          {formError && (
            <div className="calBanner error" role="alert">
              <span>{formError}</span>
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="calCustomForm">
          <div className="calCustomBody">
            <section className="calCustomSection" aria-label="Identificazione filtro">
              <label className="calField full">
                <span>Nome filtro *</span>
                <input
                  type="text"
                  value={draft.name}
                  onChange={e => {
                    setFormError("");
                    setDraft(prev => ({...prev, name: e.target.value}));
                  }}
                  placeholder="es. Eventi Biblioteca Q1, Presidi ANC da confermare"
                  maxLength={80}
                  autoFocus
                />
              </label>
            </section>

          <section className="calCustomSection" aria-label="Intervallo di date del filtro">
            <div className="calCustomSectionHead">
              <strong>Intervallo di date</strong>
              <span className="calCustomActiveHint">{describeCustomFilterDateRange(draft)}</span>
            </div>
            <div className="calCustomPresetRow">
              {DATE_PRESET_OPTIONS.map(opt => (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={draft.datePreset === opt.value}
                  className={`calQuickSpaceBtn ${draft.datePreset === opt.value ? "active" : ""}`}
                  onClick={() => handlePresetSelect(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <div className="calCustomDateRow">
              <label className="calDateRangeField">
                <span>Data inizio</span>
                <input
                  type="date"
                  aria-label="Data inizio"
                  value={draft.dateFrom}
                  onChange={e => {
                    setFormError("");
                    const val = e.target.value;
                    setDraft(prev => ({
                      ...prev,
                      datePreset: "custom",
                      dateFrom: val,
                    }));
                  }}
                />
              </label>
              <label className="calDateRangeField">
                <span>Data fine</span>
                <input
                  type="date"
                  aria-label="Data fine"
                  value={draft.dateTo}
                  onChange={e => {
                    setFormError("");
                    const val = e.target.value;
                    setDraft(prev => ({
                      ...prev,
                      datePreset: "custom",
                      dateTo: val,
                    }));
                  }}
                />
              </label>
              {(draft.dateFrom || draft.dateTo || draft.datePreset === "custom") && (
                <button
                  type="button"
                  className="btn plain small"
                  onClick={() => {
                    setFormError("");
                    setDraft(prev => ({...prev, datePreset: "all", dateFrom: "", dateTo: ""}));
                  }}
                >
                  Azzera date
                </button>
              )}
            </div>
            <small className="calOtherHint">
              Le date personalizzate sono facoltative e utilizzabili anche singolarmente (es. solo Data
              inizio per &laquo;dal GG/MM/AAAA in poi&raquo; o solo Data fine per &laquo;fino al
              GG/MM/AAAA&raquo;).
            </small>
          </section>

          <section className="calCustomSection" aria-label="Spazi e Sale">
            <div className="calCustomSectionHead">
              <strong>
                Spazi / Sale {draft.spaces.length > 0 ? `(${draft.spaces.length} selezionati)` : "(tutti)"}
              </strong>
              <div className="calCustomSectionTools">
                <input
                  type="search"
                  className="calCustomSpaceSearch"
                  value={spaceQuery}
                  onChange={e => setSpaceQuery(e.target.value)}
                  placeholder="Cerca sala…"
                  aria-label="Cerca spazio o sala nel filtro"
                />
                {draft.spaces.length > 0 && (
                  <button
                    type="button"
                    className="btn plain small"
                    onClick={() => setDraft(prev => ({...prev, spaces: []}))}
                  >
                    Azzera
                  </button>
                )}
              </div>
            </div>
            <div className="calCustomCheckGrid">
              {visibleSpaceChoices.map(sp => {
                const checked = draft.spaces.includes(sp.name);
                return (
                  <label key={sp.name} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setDraft(prev => ({...prev, spaces: toggleArrayValue(prev.spaces, sp.name)}))
                      }
                    />
                    {sp.color && <span className="calQuickSpaceDot" style={{background: sp.color}}/>}
                    <span>
                      {sp.name}
                      {sp.removed ? " (non in anagrafica)" : ""}
                    </span>
                  </label>
                );
              })}
              {visibleSpaceChoices.length === 0 && (
                <span className="calOtherHint">Nessuno spazio trovato.</span>
              )}
            </div>
          </section>

          <section className="calCustomSection" aria-label="Tipologie">
            <div className="calCustomSectionHead">
              <strong>
                Tipologie{" "}
                {draft.categories.length > 0 ? `(${draft.categories.length} selezionate)` : "(tutte)"}
              </strong>
              {draft.categories.length > 0 && (
                <button
                  type="button"
                  className="btn plain small"
                  onClick={() => setDraft(prev => ({...prev, categories: []}))}
                >
                  Azzera
                </button>
              )}
            </div>
            <div className="calCustomCheckGrid">
              {(Object.keys(categoryLabels) as CalendarCategory[]).map(cat => {
                const checked = draft.categories.includes(cat);
                return (
                  <label key={cat} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setDraft(prev => ({
                          ...prev,
                          categories: toggleArrayValue(prev.categories, cat),
                        }))
                      }
                    />
                    <span>{categoryLabels[cat]}</span>
                  </label>
                );
              })}
            </div>
          </section>

          <div className="calCustomTwoCols">
            <section className="calCustomSection" aria-label="Inquadramenti">
              <div className="calCustomSectionHead">
                <strong>
                  Inquadramenti{" "}
                  {draft.natures.length > 0 ? `(${draft.natures.length})` : "(tutti)"}
                </strong>
                {draft.natures.length > 0 && (
                  <button
                    type="button"
                    className="btn plain small"
                    onClick={() => setDraft(prev => ({...prev, natures: []}))}
                  >
                    Azzera
                  </button>
                )}
              </div>
              <div className="calCustomCheckStack">
                {(Object.keys(natureLabels) as CalendarNature[]).map(nat => {
                  const checked = draft.natures.includes(nat);
                  return (
                    <label key={nat} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setDraft(prev => ({
                            ...prev,
                            natures: toggleArrayValue(prev.natures, nat),
                          }))
                        }
                      />
                      <span>{natureLabels[nat]}</span>
                    </label>
                  );
                })}
              </div>
            </section>

            <section className="calCustomSection" aria-label="Visibilità e Stati">
              <div className="calCustomSectionHead">
                <strong>
                  Visibilità{" "}
                  {draft.visibilities.length > 0 ? `(${draft.visibilities.length})` : "(tutte)"}
                </strong>
                {draft.visibilities.length > 0 && (
                  <button
                    type="button"
                    className="btn plain small"
                    onClick={() => setDraft(prev => ({...prev, visibilities: []}))}
                  >
                    Azzera
                  </button>
                )}
              </div>
              <div className="calCustomCheckStack">
                {(Object.keys(visibilityLabels) as CalendarVisibility[]).map(vis => {
                  const checked = draft.visibilities.includes(vis);
                  return (
                    <label key={vis} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setDraft(prev => ({
                            ...prev,
                            visibilities: toggleArrayValue(prev.visibilities, vis),
                          }))
                        }
                      />
                      <span>{visibilityLabels[vis]}</span>
                    </label>
                  );
                })}
              </div>

              <div className="calCustomSectionHead calCustomSubHead">
                <strong>
                  Stati {draft.statuses.length > 0 ? `(${draft.statuses.length})` : "(tutti)"}
                </strong>
                {draft.statuses.length > 0 && (
                  <button
                    type="button"
                    className="btn plain small"
                    onClick={() => setDraft(prev => ({...prev, statuses: []}))}
                  >
                    Azzera
                  </button>
                )}
              </div>
              <div className="calCustomCheckStack">
                {(Object.keys(statusLabels) as CalendarStatus[]).map(st => {
                  const checked = draft.statuses.includes(st);
                  return (
                    <label key={st} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setDraft(prev => ({
                            ...prev,
                            statuses: toggleArrayValue(prev.statuses, st),
                          }))
                        }
                      />
                      <span>{statusLabels[st]}</span>
                    </label>
                  );
                })}
              </div>
            </section>
          </div>

          <section className="calCustomSection" aria-label="Autori">
            <div className="calCustomSectionHead">
              <strong>
                Autori {draft.authors.length > 0 ? `(${draft.authors.length} selezionati)` : "(tutti)"}
              </strong>
              {draft.authors.length > 0 && (
                <button
                  type="button"
                  className="btn plain small"
                  onClick={() => setDraft(prev => ({...prev, authors: []}))}
                >
                  Azzera
                </button>
              )}
            </div>
            <div className="calCustomCheckGrid">
              {allAuthorChoices.map(author => {
                const checked = draft.authors.includes(author);
                return (
                  <label key={author} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setDraft(prev => ({
                          ...prev,
                          authors: toggleArrayValue(prev.authors, author),
                        }))
                      }
                    />
                    <span>{author}</span>
                  </label>
                );
              })}
              {(authorOptions.hasUnknown || draft.authors.includes(UNKNOWN_AUTHOR_TOKEN)) && (
                <label
                  className={`calCustomCheckItem ${
                    draft.authors.includes(UNKNOWN_AUTHOR_TOKEN) ? "checked" : ""
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={draft.authors.includes(UNKNOWN_AUTHOR_TOKEN)}
                    onChange={() =>
                      setDraft(prev => ({
                        ...prev,
                        authors: toggleArrayValue(prev.authors, UNKNOWN_AUTHOR_TOKEN),
                      }))
                    }
                  />
                  <span>{unknownAuthorLabel}</span>
                </label>
              )}
              {allAuthorChoices.length === 0 && !authorOptions.hasUnknown && (
                <span className="calOtherHint">Nessun autore registrato negli eventi attuali.</span>
              )}
            </div>
          </section>

          <section className="calCustomSection" aria-label="Tag e Flag operativi">
            <div className="calCustomSectionHead">
              <strong>
                Tag {draft.tags.length > 0 ? `(${draft.tags.length} selezionati)` : "(tutti)"}
              </strong>
              {draft.tags.length > 0 && (
                <button
                  type="button"
                  className="btn plain small"
                  onClick={() => setDraft(prev => ({...prev, tags: []}))}
                >
                  Azzera
                </button>
              )}
            </div>
            <div className="calCustomCheckGrid">
              {allTagChoices.map(tag => {
                const checked = draft.tags.includes(tag);
                return (
                  <label key={tag} className={`calCustomCheckItem ${checked ? "checked" : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setDraft(prev => ({...prev, tags: toggleArrayValue(prev.tags, tag)}))
                      }
                    />
                    <span>#{tag}</span>
                  </label>
                );
              })}
            </div>
            <div className="calCustomFlagRow">
              <label className={`calCustomCheckItem ${draft.onlyAnc ? "checked" : ""}`}>
                <input
                  type="checkbox"
                  checked={draft.onlyAnc}
                  onChange={e => setDraft(prev => ({...prev, onlyAnc: e.target.checked}))}
                />
                <span>Solo ANC (richiesta ANC o nota servizio)</span>
              </label>
              <label className={`calCustomCheckItem ${draft.onlyIncomplete ? "checked" : ""}`}>
                <input
                  type="checkbox"
                  checked={draft.onlyIncomplete}
                  onChange={e => setDraft(prev => ({...prev, onlyIncomplete: e.target.checked}))}
                />
                <span>Solo dati mancanti</span>
              </label>
            </div>
          </section>

          </div>

          <div className="calCustomPreviewBar">
            <span>
              Corrispondono attualmente <strong>{matchingPreviewCount}</strong>{" "}
              {matchingPreviewCount === 1 ? "evento" : "eventi"}
            </span>
          </div>

          <div className="dialogActions calModalActions calDownloadFooter">
            <button type="button" className="btn light" onClick={onClose}>
              Annulla
            </button>
            <button type="submit" className="btn primary">
              {editingFilter ? "Salva modifiche" : "Salva filtro"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
