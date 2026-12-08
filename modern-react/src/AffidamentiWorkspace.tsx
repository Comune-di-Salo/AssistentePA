import * as React from "react";
import type {PDFTool} from "./PDFTools";

type SplitMode = "moduli" | "pagopa" | "manuale";

export function AffidamentiWorkspace({
  onOpenTool,
  onOpenSplit,
  onBackHome,
}: {
  onOpenTool: (tool: PDFTool) => void;
  onOpenSplit: (mode: SplitMode) => void;
  onBackHome: () => void;
}) {
  const quickTools = [
    {
      id: "moduli",
      cat: "DOCUMENTAZIONE OPERATORE",
      title: "Dividi moduli",
      desc: "Riconosce e separa automaticamente Esenzione DURC, Dichiarazione requisiti, Conto corrente dedicato e Comunicazione CCNL.",
      color: "mint",
      action: () => onOpenSplit("moduli"),
    },
    {
      id: "redact",
      cat: "PRIVACY · RIZZO PII",
      title: "Oscura dati",
      desc: "Anonimizza automaticamente o manualmente CF, IBAN, nomi e recapiti privati prima della pubblicazione dell'affidamento.",
      color: "coral",
      action: () => onOpenTool("redact"),
    },
    {
      id: "pdfa",
      cat: "CONSERVAZIONE",
      title: "Converti in PDF/A",
      desc: "Prepara determina, preventivi e allegati in formato PDF/A-2b pronti per protocollo e conservazione.",
      color: "blue",
      action: () => onOpenTool("pdfa"),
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
      desc: "Estrai specifici intervalli di pagine da fascicoli o scansioni uniche dell'affidamento.",
      color: "amber",
      action: () => onOpenSplit("manuale"),
    },
  ];

  return (
    <div className="roleWorkspace">
      <div className="roleHeader">
        <div>
          <div className="eyebrow">RUOLO UFFICIO / CONTRATTI PUBBLICI · ART. 50 C. 1 LETT. B D.LGS. 36/2023</div>
          <h1>Affidamenti diretti &lt; 5k</h1>
          <p>
            Area operativa per gli affidamenti diretti sotto i 5.000 €. Tutti gli strumenti PDF sono sempre accessibili
            dalla barra laterale a sinistra oppure direttamente dalle schede qui sotto.
          </p>
        </div>
        <div className="roleHeaderActions">
          <button type="button" className="btn light small" onClick={onBackHome}>
            ← Cambia ruolo
          </button>
        </div>
      </div>

      <section className="affidamentiChecklist">
        <div>
          <div className="eyebrow">PROMEMORIA OPERATIVO SOTTO I 5.000 €</div>
          <h2>Flusso rapido documentazione</h2>
        </div>
        <div className="checklistGrid">
          <div className="checklistItem">
            <b>1</b>
            <div>
              <strong>Separa i moduli dell'operatore</strong>
              <span>Usa «Dividi moduli» per estrarre DURC, requisiti, CC dedicato e CCNL da un'unica scansione.</span>
            </div>
          </div>
          <div className="checklistItem">
            <b>2</b>
            <div>
              <strong>Oscura dati personali eccedenti</strong>
              <span>Usa «Oscura dati» con i suggerimenti automatici Rizzo PII prima di pubblicare allegati.</span>
            </div>
          </div>
          <div className="checklistItem">
            <b>3</b>
            <div>
              <strong>Archivia in PDF/A-2b</strong>
              <span>Usa «Converti in PDF/A» per preparare i documenti alla conservazione sostitutiva.</span>
            </div>
          </div>
        </div>
      </section>

      <div className="homeToolsTitle">
        <div>
          <span className="eyebrow">STRUMENTI DISPONIBILI IN QUESTA FUNZIONE</span>
          <h2>Strumenti PDF per Affidamenti diretti &lt; 5k</h2>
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
