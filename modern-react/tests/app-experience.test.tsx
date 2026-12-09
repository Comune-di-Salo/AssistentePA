// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {PDFSuiteApp} from "../src/App";
import pkg from "../package.json";

afterEach(() => {cleanup(); vi.unstubAllGlobals();});

describe("esperienza utente semplificata", () => {
  it("mostra tutti gli strumenti e permette di cercarli dalla Home", () => {
    render(<PDFSuiteApp/>);
    expect(screen.getAllByRole("button", {name: /Converti in PDF\/A/i}).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("button", {name: /Oscura dati/i}).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("button", {name: /Calendario/i}).length).toBeGreaterThan(0);
    expect(document.querySelectorAll(".homeToolCard")).toHaveLength(7);
    fireEvent.change(screen.getByLabelText("Cerca uno strumento"), {target: {value: "pagoPA"}});
    expect(document.querySelectorAll(".homeToolCard")).toHaveLength(1);
    expect(screen.getByRole("heading", {name: "1 risultato"})).not.toBeNull();
    fireEvent.click(screen.getByLabelText("Cancella ricerca"));
    expect(document.querySelectorAll(".homeToolCard")).toHaveLength(7);
  });

  it("analizza automaticamente un file e usa schede di revisione compatte", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.startsWith("/api/network/status")) return {ok: true, json: async () => ({online: true})};
      calls.push(url);
      if (url === "/api/upload") return {ok: true, json: async () => ({filename: "Documento.pdf", pages: 2, signatureFlag: 0})};
      if (url === "/api/analyze") return {ok: true, json: async () => ({segments: [
        {id: "m1", label: "Divisione manuale", name: "Documento_01", start: 1, end: 2,
          review: false, note: "", first: "", last: "", cf: "", recognized: false},
      ]})};
      throw new Error(`Richiesta inattesa: ${url}`);
    }));
    const view = render(<PDFSuiteApp/>);
    fireEvent.click(view.container.querySelector(".homeToolCard.amber") as HTMLButtonElement);
    expect(screen.getByRole("heading", {name: "Seleziona il tuo PDF"})).not.toBeNull();
    const file = new File(["%PDF-1.7 test"], "Documento.pdf", {type: "application/pdf"});
    Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7 test").buffer});
    fireEvent.change(view.container.querySelector('.uploadCard input[type="file"]') as HTMLInputElement, {target: {files: [file]}});
    await waitFor(() => expect(screen.getByRole("heading", {name: "Controlla i risultati"})).not.toBeNull());
    expect(calls).toEqual(["/api/upload", "/api/analyze"]);
    expect(view.container.querySelectorAll(".docCard")).toHaveLength(1);
    const editor = view.container.querySelector("details.groupEditor") as HTMLDetailsElement;
    expect(editor.open).toBe(false);
    fireEvent.click(screen.getByText("Modifica nome e pagine"));
    expect(editor.open).toBe(true);
    expect(screen.getByLabelText("Nome del PDF Divisione manuale")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", {name: "Scarica ZIP"}));
    expect(screen.getByRole("dialog", {name: "Esporta documenti"})).not.toBeNull();
  });

  it("mostra lo stato del canale e la sezione aggiornamenti in Impostazioni", () => {
    const isBeta = /-(alpha|beta|rc)/i.test(pkg.version);
    render(<PDFSuiteApp/>);
    if (isBeta) {
      expect(screen.getAllByText("BETA").length).toBeGreaterThan(0);
      expect(screen.getAllByText(/Versione Beta/i).length).toBeGreaterThan(0);
    } else {
      expect(screen.queryByText("BETA")).toBeNull();
    }
    fireEvent.click(screen.getByTitle("Impostazioni"));
    expect(screen.getByRole("heading", {name: "Impostazioni e informazioni"})).not.toBeNull();
    expect(screen.getByText(isBeta ? /Beta \(Test \/ Pre-release\)/i : /Stabile \(Produzione\)/i)).not.toBeNull();
    expect(screen.getByRole("button", {name: /Controlla aggiornamenti/i})).not.toBeNull();
  });
});
