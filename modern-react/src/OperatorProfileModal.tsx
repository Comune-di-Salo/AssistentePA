import * as React from "react";
import type {OperatorProfile} from "./types";

const OPERATOR_EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function isValidOperatorEmail(email: string): boolean {
  return OPERATOR_EMAIL_RE.test(String(email || "").trim());
}

export function OperatorProfileModal({
  initialProfile,
  onSaved,
  blocking = true,
  onCancel,
}: {
  initialProfile?: OperatorProfile | null;
  onSaved: (profile: OperatorProfile) => void;
  blocking?: boolean;
  onCancel?: () => void;
}) {
  const [firstName, setFirstName] = React.useState(initialProfile?.first_name || "");
  const [lastName, setLastName] = React.useState(initialProfile?.last_name || "");
  const [email, setEmail] = React.useState(initialProfile?.email || "");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState("");

  React.useEffect(() => {
    setFirstName(initialProfile?.first_name || "");
    setLastName(initialProfile?.last_name || "");
    setEmail(initialProfile?.email || "");
  }, [initialProfile?.first_name, initialProfile?.last_name, initialProfile?.email]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const fn = firstName.replace(/\s+/g, " ").trim();
    const ln = lastName.replace(/\s+/g, " ").trim();
    const em = email.trim().toLowerCase();

    if (!fn) {
      setError("Inserisci il tuo nome.");
      return;
    }
    if (!ln) {
      setError("Inserisci il tuo cognome.");
      return;
    }
    if (!isValidOperatorEmail(em)) {
      setError("Inserisci un indirizzo email valido (es. nome.cognome@comune.salo.bs.it).");
      return;
    }

    setError("");
    setSaving(true);
    try {
      const res = await fetch("/api/config/operator", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({first_name: fn, last_name: ln, email: em}),
      });
      const body = await res.json().catch(() => ({error: "Risposta non valida dal server locale"}));
      if (!res.ok) {
        throw new Error(body.error || "Impossibile salvare il profilo operatore.");
      }
      onSaved(body as OperatorProfile);
    } catch (err: any) {
      setError(err?.message || String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="dialogBackdrop opModalBackdrop"
      onMouseDown={e => {
        if (!blocking && onCancel && e.target === e.currentTarget) {
          onCancel();
        }
      }}
    >
      <div
        className="dialog opModalCard"
        role="dialog"
        aria-modal="true"
        aria-labelledby="opProfileDialogTitle"
      >
        <div className="dialogTop">
          <div>
            <div className="eyebrow">IDENTIFICAZIONE OPERATORE LOCALE · SENZA PASSWORD</div>
            <h2 id="opProfileDialogTitle">Configura il tuo Profilo Operatore</h2>
          </div>
          {!blocking && onCancel && (
            <button type="button" className="squareBtn" onClick={onCancel} aria-label="Chiudi">
              ✕
            </button>
          )}
        </div>

        <p>
          Prima di operare sul calendario condiviso, inserisci il tuo <strong>Nome</strong>,{" "}
          <strong>Cognome</strong> ed <strong>Email</strong>. Questi dati servono a identificare chi
          inserisce o modifica gli eventi in app tra colleghi.
        </p>

        <div className="opLocalNotice">
          <strong>Solo su questo PC:</strong> i dati del profilo vengono salvati esclusivamente nelle
          impostazioni locali di questo computer (non nella cartella condivisa SharePoint e mai nei report esportati).
        </div>

        {error && (
          <div className="calBanner error" role="alert">
            <span>{error}</span>
          </div>
        )}

        <form className="calFormGrid" onSubmit={handleSubmit} noValidate>
          <label className="calField">
            <span>Nome *</span>
            <input
              required
              autoFocus
              value={firstName}
              onChange={e => setFirstName(e.target.value)}
              placeholder="Es. Mario"
              aria-label="Nome operatore"
            />
          </label>
          <label className="calField">
            <span>Cognome *</span>
            <input
              required
              value={lastName}
              onChange={e => setLastName(e.target.value)}
              placeholder="Es. Rossi"
              aria-label="Cognome operatore"
            />
          </label>
          <label className="calField full">
            <span>Email istituzionale o personale *</span>
            <input
              type="email"
              required
              value={email}
              onChange={e => setEmail(e.target.value)}
              placeholder="Es. mario.rossi@comune.salo.bs.it"
              aria-label="Email operatore"
            />
          </label>

          <div className="dialogActions calModalActions full">
            {!blocking && onCancel && (
              <button type="button" className="btn light" onClick={onCancel} disabled={saving}>
                Annulla
              </button>
            )}
            <div className="calModalRightActions">
              <button type="submit" className="btn primary" disabled={saving}>
                {saving ? "Salvataggio…" : "Salva profilo e continua"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
