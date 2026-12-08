import * as React from "react";
import type {PDFTool} from "./PDFTools";
import type {OfficeRole} from "./types";

type SplitMode = "moduli" | "pagopa" | "manuale";

type RoleTemplate = {
  eyebrow: string;
  title: string;
  description: string;
  checklistTitle: string;
  steps: Array<{title: string; desc: string}>;
  toolsHeading: string;
};

const ROLE_TEMPLATES: Record<Exclude<OfficeRole, "trasparenza">, RoleTemplate> = {
  affidamenti5k: {
    eyebrow: "RUOLO UFFICIO / CONTRATTI PUBBLICI · ART. 50 C. 1 LETT. B D.LGS. 36/2023",
    title: "Affidamenti diretti < 5k",
    description:
      "Area operativa per gli affidamenti diretti sotto i 5.000 €. Tutti gli strumenti PDF sono sempre accessibili dalla barra laterale a sinistra oppure direttamente qui sotto.",
    checklistTitle: "Flusso rapido documentazione",
    steps: [
      {title: "Separa i moduli dell'operatore", desc: "Usa «Dividi moduli» per estrarre DURC, requisiti, CC dedicato e CCNL da un'unica scansione."},
      {title: "Oscura dati personali eccedenti", desc: "Usa «Oscura dati» con i suggerimenti automatici Rizzo PII prima di pubblicare allegati."},
      {title: "Archivia in PDF/A-2b", desc: "Usa «Converti in PDF/A» per preparare i documenti alla conservazione sostitutiva."},
    ],
    toolsHeading: "Strumenti PDF per Affidamenti diretti < 5k",
  },
  spazi: {
    eyebrow: "RUOLO UFFICIO / PATRIMONIO E CONCESSIONI",
    title: "Gestione spazi",
    description:
      "Area dedicata alla gestione documentale di sale civiche, locali comunali e concessioni di spazi. Usa gli strumenti PDF dalla barra a sinistra o dalle schede qui sotto.",
    checklistTitle: "Flusso rapido pratiche spazi",
    steps: [
      {title: "Separa moduli e istanze", desc: "Estrai richieste, allegati e dichiarazioni dai fascicoli scansionati."},
      {title: "Tutela dati personali", desc: "Oscura recapiti privati, CF e IBAN con Rizzo PII prima di pubblicare atti o elenchi."},
      {title: "Prepara PDF/A-2b", desc: "Converti autorizzazioni e concessioni in PDF/A-2b pronti per il protocollo."},
    ],
    toolsHeading: "Strumenti PDF per Gestione spazi",
  },
  palestre: {
    eyebrow: "RUOLO UFFICIO / IMPIANTI SPORTIVI",
    title: "Gestione palestre",
    description:
      "Area operativa per concessioni, calendari e documentazione di palestre e impianti sportivi. Tutti gli strumenti PDF sono disponibili nella barra a sinistra e qui sotto.",
    checklistTitle: "Flusso rapido pratiche palestre",
    steps: [
      {title: "Organizza la documentazione", desc: "Separa domande delle associazioni sportive, certificazioni e moduli allegati."},
      {title: "Oscura dati sensibili", desc: "Rimuovi definitivamente dati anagrafici, CF o recapiti privati con Rizzo PII."},
      {title: "Converti in PDF/A-2b", desc: "Genera file conformi all'archiviazione per protocollo e conservazione."},
    ],
    toolsHeading: "Strumenti PDF per Gestione palestre",
  },
  manifestazioni: {
    eyebrow: "RUOLO UFFICIO / EVENTI E CULTURA",
    title: "Manifestazioni",
    description:
      "Area operativa per pratiche, patrocini, autorizzazioni e fascicoli relativi a eventi e manifestazioni. Tutti gli strumenti PDF sono sempre pronti nella barra a sinistra.",
    checklistTitle: "Flusso rapido pratiche manifestazioni",
    steps: [
      {title: "Separa fascicoli e allegati", desc: "Dividi istanze, programmi, piani di sicurezza e dichiarazioni in PDF separati."},
      {title: "Anonimizza prima di pubblicare", desc: "Applica i suggerimenti Rizzo PII per oscurare dati personali non pertinenti."},
      {title: "Archivia in PDF/A-2b", desc: "Converti in blocco determine, autorizzazioni e rendicontazioni in PDF/A-2b."},
    ],
    toolsHeading: "Strumenti PDF per Manifestazioni",
  },
};

export function AffidamentiWorkspace({
  role = "affidamenti5k",
  onOpenTool,
  onOpenSplit,
  onBackHome,
}: {
  role?: Exclude<OfficeRole, "trasparenza">;
  onOpenTool: (tool: PDFTool) => void;
  onOpenSplit: (mode: SplitMode) => void;
  onBackHome: () => void;
}) {
  const tpl = ROLE_TEMPLATES[role] || ROLE_TEMPLATES.affidamenti5k;
  const quickTools = [
    {
      id: "pdfa",
      cat: "CONSERVAZIONE",
      title: "Converti in PDF/A",
      desc: "Prepara determine, istanze e allegati in formato PDF/A-2b pronti per protocollo e conservazione.",
      color: "blue",
      action: () => onOpenTool("pdfa"),
    },
    {
      id: "redact",
      cat: "PRIVACY · RIZZO PII",
      title: "Oscura dati",
      desc: "Anonimizza automaticamente o manualmente CF, IBAN, nomi e recapiti privati prima della pubblicazione.",
      color: "coral",
      action: () => onOpenTool("redact"),
    },
    {
      id: "moduli",
      cat: "DOCUMENTAZIONE",
      title: "Dividi moduli",
      desc: "Riconosce e separa automaticamente moduli amministrativi e dichiarazioni.",
      color: "mint",
      action: () => onOpenSplit("moduli"),
    },
    {
      id: "pagopa",
      cat: "AVVISI",
      title: "Separa pagoPA",
      desc: "Separa eventuali avvisi pagoPA per destinatario e li rinomina in automatico.",
      color: "lilac",
      action: () => onOpenSplit("pagopa"),
    },
    {
      id: "manuale",
      cat: "ORGANIZZA",
      title: "Dividi per pagine",
      desc: "Estrai specifici intervalli di pagine da fascicoli o scansioni uniche.",
      color: "amber",
      action: () => onOpenSplit("manuale"),
    },
  ];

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

      <section className="affidamentiChecklist">
        <div>
          <div className="eyebrow">PROMEMORIA OPERATIVO</div>
          <h2>{tpl.checklistTitle}</h2>
        </div>
        <div className="checklistGrid">
          {tpl.steps.map((step, idx) => (
            <div className="checklistItem" key={step.title}>
              <b>{idx + 1}</b>
              <div>
                <strong>{step.title}</strong>
                <span>{step.desc}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      <div className="homeToolsTitle">
        <div>
          <span className="eyebrow">STRUMENTI DISPONIBILI IN QUESTA FUNZIONE</span>
          <h2>{tpl.toolsHeading}</h2>
        </div>
        <span>Sempre disponibili anche nella barra a sinistra</span>
      </div>

      <div className="homeToolGrid">
        {quickTools.map(item => (
          <button
            key={item.id}
            type="button"
            className={`homeToolCard ${item.color}`}
            onClick={item.action}
          >
            <span className="homeToolCategory">{item.cat}</span>
            <strong>{item.title}</strong>
            <p>{item.desc}</p>
            <span className="homeToolLink">Apri strumento →</span>
          </button>
        ))}
      </div>
    </div>
  );
}
