import * as React from "react";
import type {OfficeRole} from "./types";

type RoleTemplate = {
  eyebrow: string;
  title: string;
  description: string;
  bannerNote: string;
};

const ROLE_TEMPLATES: Record<Exclude<OfficeRole, "trasparenza">, RoleTemplate> = {
  affidamenti5k: {
    eyebrow: "RUOLO UFFICIO / CONTRATTI PUBBLICI · ART. 50 C. 1 LETT. B D.LGS. 36/2023",
    title: "Affidamenti diretti < 5k",
    description:
      "Area dedicata alla gestione operativa degli affidamenti diretti sotto i 5.000 €. Le funzioni specifiche di questo ruolo sono attualmente in fase di sviluppo.",
    bannerNote:
      "Le funzionalità dedicate agli affidamenti diretti sotto i 5.000 € sono ancora in fase di realizzazione e questa sezione è attualmente bloccata.",
  },
  spazi: {
    eyebrow: "RUOLO UFFICIO / PATRIMONIO E CONCESSIONI",
    title: "Gestione spazi",
    description:
      "Area dedicata alla gestione documentale di sale civiche, locali comunali e concessioni di spazi. Le funzioni specifiche di questo ruolo sono attualmente in fase di sviluppo.",
    bannerNote:
      "Le funzionalità dedicate alla gestione degli spazi sono ancora in fase di realizzazione e questa sezione è attualmente bloccata.",
  },
  palestre: {
    eyebrow: "RUOLO UFFICIO / IMPIANTI SPORTIVI",
    title: "Gestione palestre",
    description:
      "Area dedicata a concessioni, calendari e documentazione di palestre e impianti sportivi. Le funzioni specifiche di questo ruolo sono attualmente in fase di sviluppo.",
    bannerNote:
      "Le funzionalità dedicate alla gestione delle palestre sono ancora in fase di realizzazione e questa sezione è attualmente bloccata.",
  },
  manifestazioni: {
    eyebrow: "RUOLO UFFICIO / EVENTI E CULTURA",
    title: "Manifestazioni",
    description:
      "Area dedicata a pratiche, patrocini, autorizzazioni e fascicoli relativi a eventi e manifestazioni. Le funzioni specifiche di questo ruolo sono attualmente in fase di sviluppo.",
    bannerNote:
      "Le funzionalità dedicate alle manifestazioni sono ancora in fase di realizzazione e questa sezione è attualmente bloccata.",
  },
};

export function AffidamentiWorkspace({
  role = "affidamenti5k",
  onBackHome,
  onOpenTrasparenza,
}: {
  role?: Exclude<OfficeRole, "trasparenza">;
  onBackHome: () => void;
  onOpenTrasparenza?: () => void;
}) {
  const tpl = ROLE_TEMPLATES[role] || ROLE_TEMPLATES.affidamenti5k;

  return (
    <div className="roleWorkspace">
      <div className="roleHeader">
        <div>
          <div className="eyebrow">{tpl.eyebrow}</div>
          <h1>{tpl.title}</h1>
          <p>{tpl.description}</p>
        </div>
        <div className="roleHeaderActions">
          <button type="button" className="btn light small" onClick={onBackHome}>
            ← Home
          </button>
        </div>
      </div>

      <section
        className="roleLockedBanner"
        role="status"
        aria-label={`Ruolo ${tpl.title} in sviluppo e attualmente bloccato`}
      >
        <div className="roleLockedIcon" aria-hidden="true">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
            <path d="M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4"/>
          </svg>
        </div>
        <div className="roleLockedBody">
          <span className="roleLockedPill">IN SVILUPPO · BLOCCATO</span>
          <h2>Funzione in sviluppo — ruolo attualmente bloccato</h2>
          <p>{tpl.bannerNote}</p>
          <p className="roleLockedHint">
            L'area sarà attivata nei prossimi aggiornamenti. Nel frattempo puoi utilizzare la funzione attiva{" "}
            <strong>Trasparenza</strong> oppure gli strumenti PDF generali dalla sezione{" "}
            <strong>STRUMENTI</strong> nella barra laterale a sinistra.
          </p>
          <div className="roleLockedActions">
            {onOpenTrasparenza && (
              <button type="button" className="btn primary small" onClick={onOpenTrasparenza}>
                Vai a Trasparenza
              </button>
            )}
            <button type="button" className="btn light small" onClick={onBackHome}>
              ← Torna alla Home
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
