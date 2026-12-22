import * as React from "react";
import type {
  LegacyResidueItem,
  PathValidationItem,
  StartupSafetyReport,
  VersionPolicyStatus,
} from "./types";

export function MandatoryUpdateModal({
  currentVersion,
  updateState,
  isOnline,
  onInstallUpdate,
}: {
  currentVersion: string;
  updateState: {
    status: string;
    remoteVersion: string | null;
    progress: number | null;
    message?: string;
  };
  isOnline: boolean;
  onInstallUpdate: () => void;
}) {
  React.useEffect(() => {
    const blockEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("keydown", blockEscape, true);
    return () => window.removeEventListener("keydown", blockEscape, true);
  }, []);

  const isBusy =
    updateState.status === "checking" ||
    updateState.status === "downloading" ||
    updateState.status === "installing";
  const buttonLabel =
    updateState.status === "downloading"
      ? updateState.progress !== null
        ? `Download in corso… ${updateState.progress}%`
        : "Download in corso…"
      : updateState.status === "installing"
        ? "Installazione e riavvio…"
        : "Aggiorna ora e riavvia";

  return (
    <div className="dialogBackdrop safetyModalBackdrop safetyBlockedBackdrop">
      <div
        className="dialog safetyModalCard safetyBlockedCard"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="mandatoryUpdateTitle"
      >
        <div className="dialogTop">
          <div>
            <div className="eyebrow">AGGIORNAMENTO OBBLIGATORIO · SHAREPOINT</div>
            <h2 id="mandatoryUpdateTitle">Aggiornamento obbligatorio disponibile</h2>
          </div>
        </div>

        <p>
          Questo aggiornamento è necessario per migliorare la velocità di salvataggio ed evitare conflitti su
          SharePoint.
        </p>

        <div className="mandatoryVersionBox" aria-label="Confronto versioni">
          <div className="mandatoryVersionItem">
            <span className="mandatoryVersionLabel">Versione attuale</span>
            <strong>v{currentVersion}</strong>
          </div>
          <span className="mandatoryVersionArrow" aria-hidden="true">→</span>
          <div className="mandatoryVersionItem mandatoryVersionNew">
            <span className="mandatoryVersionLabel">Nuova versione</span>
            <strong>v{updateState.remoteVersion}</strong>
          </div>
        </div>

        {(updateState.status === "downloading" || updateState.status === "installing") && (
          <div className="safetyProgressBox">
            <progress
              className="updateProgress"
              max={100}
              value={updateState.status === "installing" ? 100 : (updateState.progress ?? 0)}
            />
            <span>
              {updateState.status === "installing"
                ? "Installazione in corso e riavvio automatico…"
                : `Download aggiornamento${updateState.progress !== null ? `: ${updateState.progress}%` : " in corso…"}`}
            </span>
          </div>
        )}

        {updateState.status === "error" && updateState.message && (
          <div className="calBanner error" role="alert">
            <span>{updateState.message}</span>
          </div>
        )}

        <div className="dialogActions calModalActions">
          <div className="calModalRightActions">
            <button
              type="button"
              className="btn primary"
              onClick={onInstallUpdate}
              disabled={isBusy || (!isOnline && updateState.status !== "error")}
            >
              {buttonLabel}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function VersionBlockedModal({
  policy,
  updateState,
  isOnline,
  onInstallUpdate,
  onCheckUpdates,
  onOpenReleases,
}: {
  policy: VersionPolicyStatus;
  updateState: {
    status: string;
    remoteVersion: string | null;
    progress: number | null;
    message?: string;
  };
  isOnline: boolean;
  onInstallUpdate: () => void;
  onCheckUpdates: () => void;
  onOpenReleases: () => void;
}) {
  const isBusy =
    updateState.status === "checking" ||
    updateState.status === "downloading" ||
    updateState.status === "installing";
  return (
    <div className="dialogBackdrop safetyModalBackdrop safetyBlockedBackdrop">
      <div
        className="dialog safetyModalCard safetyBlockedCard"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="versionBlockedTitle"
      >
        <div className="dialogTop">
          <div>
            <div className="eyebrow">AGGIORNAMENTO OBBLIGATORIO · PROTEZIONE SHAREPOINT</div>
            <h2 id="versionBlockedTitle">Versione obsoleta: aggiornamento richiesto</h2>
          </div>
        </div>

        <p>
          Questa installazione di <strong>Assistente PA</strong> (<strong>v{policy.currentVersion}</strong>) è
          inferiore alla versione minima obbligatoria (<strong>v{policy.minRequiredVersion}</strong>) richiesta per
          scrivere e sincronizzare il calendario condiviso su SharePoint.
        </p>

        <div className="safetyWarnBox">
          <strong>Sincronizzazione e modifiche bloccate:</strong> per prevenire conflitti tra colleghi e dati
          corrotti sui file <code>.json</code> eventi, le operazioni di scrittura su SharePoint restano sospese finché
          non installi l&apos;aggiornamento.
        </div>

        {policy.reason && (
          <div className="opLocalNotice">
            <strong>Motivo:</strong> {policy.reason}
          </div>
        )}

        {updateState.status === "downloading" && (
          <div className="safetyProgressBox">
            <progress className="updateProgress" max={100} value={updateState.progress ?? 0} />
            <span>
              Download aggiornamento{updateState.progress !== null ? `: ${updateState.progress}%` : " in corso…"}
            </span>
          </div>
        )}

        {updateState.message && (
          <div className="calBanner warn" role="status">
            <span>{updateState.message}</span>
          </div>
        )}

        <div className="dialogActions calModalActions">
          <button type="button" className="btn light" onClick={onOpenReleases} disabled={isBusy}>
            Apri GitHub Releases
          </button>
          <div className="calModalRightActions">
            <button
              type="button"
              className="btn light"
              onClick={onCheckUpdates}
              disabled={isBusy || !isOnline}
            >
              {updateState.status === "checking" ? "Controllo…" : "Controlla aggiornamenti"}
            </button>
            {updateState.status === "available" && updateState.remoteVersion && (
              <button
                type="button"
                className="btn primary"
                onClick={onInstallUpdate}
                disabled={isBusy || !isOnline}
              >
                Aggiorna ora a v{updateState.remoteVersion}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function MissingPathsModal({
  missingItems,
  onRepaired,
}: {
  missingItems: PathValidationItem[];
  onRepaired: (report: StartupSafetyReport) => void;
}) {
  const uniqueConfigFields = React.useMemo(() => {
    const map = new Map<string, PathValidationItem>();
    for (const item of missingItems) {
      if (!map.has(item.configKey)) {
        map.set(item.configKey, item);
      }
    }
    return Array.from(map.values());
  }, [missingItems]);

  const [values, setValues] = React.useState<Record<string, string>>({});
  const [disabledOptional, setDisabledOptional] = React.useState<Record<string, boolean>>({});
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState("");

  React.useEffect(() => {
    const nextVals: Record<string, string> = {};
    const nextDis: Record<string, boolean> = {};
    for (const item of uniqueConfigFields) {
      nextVals[item.configKey] = item.path || "";
      nextDis[item.configKey] = false;
    }
    setValues(nextVals);
    setDisabledOptional(nextDis);
    setError("");
  }, [uniqueConfigFields]);

  const handleBrowse = async (configKey: string, currentVal: string) => {
    const bridge = (window as any).pdfSuiteDesktop;
    if (bridge?.selectFolder) {
      const res = await bridge.selectFolder(currentVal || "");
      if (!res?.cancelled && res?.path) {
        setValues(prev => ({...prev, [configKey]: res.path}));
        setDisabledOptional(prev => ({...prev, [configKey]: false}));
        setError("");
      }
      return;
    }
    setError("Incolla il percorso locale della cartella SharePoint/OneDrive aggiornata.");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const patch: Record<string, string> = {};
    for (const item of uniqueConfigFields) {
      if (item.optional && disabledOptional[item.configKey]) {
        patch[item.configKey] = "";
        continue;
      }
      const nextVal = String(values[item.configKey] || "").trim();
      if (!nextVal) {
        setError(`Seleziona una cartella valida per "${item.label}".`);
        return;
      }
      patch[item.configKey] = nextVal;
    }

    setSaving(true);
    setError("");
    try {
      const res = await fetch("/api/startup/paths/repair", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(patch),
      });
      const body = await res.json().catch(() => ({error: "Risposta non valida dal server locale"}));
      if (!res.ok) {
        throw new Error(body.error || "Impossibile verificare i percorsi selezionati.");
      }
      if (body?.safety) {
        onRepaired(body.safety as StartupSafetyReport);
      }
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="dialogBackdrop safetyModalBackdrop">
      <div
        className="dialog safetyModalCard"
        role="dialog"
        aria-modal="true"
        aria-labelledby="missingPathsTitle"
      >
        <div className="dialogTop">
          <div>
            <div className="eyebrow">VALIDAZIONE PERCORSI SHAREPOINT · SYNC SOSPESA</div>
            <h2 id="missingPathsTitle">Cartelle configurate non trovate</h2>
          </div>
        </div>

        <p>
          All&apos;avvio una o più cartelle configurate non risultano più presenti su disco (spostate, rinominate o non
          ancora sincronizzate da OneDrive/SharePoint). La sincronizzazione automatica per questi percorsi è stata{" "}
          <strong>sospesa</strong> per evitare la creazione di file o database vuoti.
        </p>

        {error && (
          <div className="calBanner error" role="alert">
            <span>{error}</span>
          </div>
        )}

        <form className="safetyPathsForm" onSubmit={handleSubmit}>
          {uniqueConfigFields.map(item => {
            const isDisabled = Boolean(item.optional && disabledOptional[item.configKey]);
            return (
              <div key={item.configKey} className="safetyPathItem">
                <div className="safetyPathHeader">
                  <strong>{item.label}</strong>
                  {item.optional && <span className="safetyOptionalTag">Opzionale</span>}
                </div>
                <div className="safetyPathReason">
                  {item.reason || "Cartella non trovata."}
                  {item.missingSubdir && (
                    <div>
                      Sottocartella mancante: <code>{item.missingSubdir}</code>
                    </div>
                  )}
                </div>
                <div className="safetyPathInputRow">
                  <input
                    type="text"
                    value={values[item.configKey] || ""}
                    disabled={isDisabled || saving}
                    onChange={e =>
                      setValues(prev => ({...prev, [item.configKey]: e.target.value}))
                    }
                    placeholder="Percorso locale cartella SharePoint…"
                    aria-label={`Nuovo percorso per ${item.label}`}
                  />
                  <button
                    type="button"
                    className="btn light small"
                    disabled={isDisabled || saving}
                    onClick={() => handleBrowse(item.configKey, values[item.configKey] || "")}
                  >
                    Sfoglia…
                  </button>
                </div>
                {item.optional && (
                  <label className="checkOption safetyDisableOpt">
                    <input
                      type="checkbox"
                      checked={isDisabled}
                      disabled={saving}
                      onChange={e =>
                        setDisabledOptional(prev => ({
                          ...prev,
                          [item.configKey]: e.target.checked,
                        }))
                      }
                    />
                    Disattiva questo percorso opzionale
                  </label>
                )}
              </div>
            );
          })}

          <div className="dialogActions calModalActions">
            <div className="calModalRightActions">
              <button type="submit" className="btn primary" disabled={saving}>
                {saving ? "Verifica in corso…" : "Salva percorsi e riprendi"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

export function LegacyResiduesModal({
  items,
  onResolved,
}: {
  items: LegacyResidueItem[];
  onResolved: (report: StartupSafetyReport, noticeMsg?: string) => void;
}) {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");

  const handleAction = async (mode: "archive" | "ignore") => {
    setBusy(true);
    setError("");
    const endpoint =
      mode === "archive"
        ? "/api/startup/legacy-residues/archive"
        : "/api/startup/legacy-residues/ignore";
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({paths: items.map(i => i.path)}),
      });
      const body = await res.json().catch(() => ({error: "Risposta non valida dal server locale"}));
      if (!res.ok) {
        throw new Error(body.error || "Operazione sui file obsoleti non riuscita.");
      }
      if (mode === "archive" && Array.isArray(body.locked) && body.locked.length > 0) {
        setError(
          `Alcuni file non sono stati spostati perché aperti altrove: ${body.locked
            .map((x: any) => x.name)
            .join(", ")}.`
        );
        if (body.safety) {
          onResolved(body.safety as StartupSafetyReport);
        }
        return;
      }
      const msg =
        mode === "archive"
          ? `Spostati ${body.archivedCount ?? items.length} elementi legacy in _archivio_obsoleti.`
          : "Avviso residui obsoleti ignorato (nessun file è stato modificato o eliminato).";
      if (body.safety) {
        onResolved(body.safety as StartupSafetyReport, msg);
      }
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="dialogBackdrop safetyModalBackdrop">
      <div
        className="dialog safetyModalCard"
        role="dialog"
        aria-modal="true"
        aria-labelledby="legacyResiduesTitle"
      >
        <div className="dialogTop">
          <div>
            <div className="eyebrow">PULIZIA GUIDATA SHAREPOINT · ZERO ELIMINAZIONI</div>
            <h2 id="legacyResiduesTitle">Rilevati file o cartelle obsoleti</h2>
          </div>
        </div>

        <p>
          Nelle cartelle SharePoint configurate sono stati trovati <strong>{items.length}</strong> elementi legacy non
          più previsti dalla struttura attuale. Nessun file è stato eliminato automaticamente.
        </p>

        {error && (
          <div className="calBanner error" role="alert">
            <span>{error}</span>
          </div>
        )}

        <ul className="safetyResidueList" aria-label="Elenco file e cartelle obsoleti rilevati">
          {items.map(item => (
            <li key={item.normPath} className="safetyResidueItem">
              <div className="safetyResidueMain">
                <strong>{item.relativePath}</strong>
                <span className="safetyResidueLoc">{item.location}</span>
              </div>
              <div className="safetyResidueReason">{item.reason}</div>
            </li>
          ))}
        </ul>

        <div className="dialogActions calModalActions">
          <button
            type="button"
            className="btn light"
            disabled={busy}
            onClick={() => handleAction("ignore")}
          >
            Ignora
          </button>
          <div className="calModalRightActions">
            <button
              type="button"
              className="btn primary"
              disabled={busy}
              onClick={() => handleAction("archive")}
            >
              {busy ? "Spostamento…" : "Sposta in `_archivio_obsoleti`"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
