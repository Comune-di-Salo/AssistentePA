// @vitest-environment jsdom
import * as React from "react";
import JSZip from "jszip";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {PDFTools} from "../src/PDFTools";

function pdfFile(name: string) {
  const file = new File(["%PDF-1.7 synthetic"], name, {type: "application/pdf"});
  Object.defineProperty(file, "arrayBuffer", {value: async () => new TextEncoder().encode("%PDF-1.7 synthetic").buffer});
  return file;
}

function pdfResponse(contents: string) {
  return {
    ok: true,
    headers: {get: (name: string) => name === "Content-Type" ? "application/pdf" : null},
    blob: async () => new Blob([contents], {type: "application/pdf"}),
  };
}

function bytes(blob: Blob): Promise<ArrayBuffer> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(blob);
  });
}

let downloads: Blob[];
let names: string[];

beforeEach(() => {
  downloads = [];
  names = [];
  vi.stubGlobal("URL", {
    ...URL,
    createObjectURL: vi.fn((blob: Blob) => {downloads.push(blob); return "blob:synthetic";}),
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    names.push(this.download);
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("conversione PDF/A in blocco", () => {
  it("carica più documenti, converte in sequenza e scarica uno ZIP con tutti i risultati", async () => {
    const calls: string[] = [];
    let current = "";
    vi.stubGlobal("fetch", vi.fn(async (url: string, options?: {headers?: Record<string, string>}) => {
      calls.push(url);
      if (url === "/api/upload") {
        current = decodeURIComponent(options?.headers?.["X-Pdf-Name"] || "");
        return {ok: true, json: async () => ({filename: current, pages: 1, signatureFlag: 0})};
      }
      return pdfResponse(`PDF/A di ${current}`);
    }));
    render(<PDFTools tool="pdfa" onBack={() => {}}/>);
    const picker = screen.getByLabelText("Carica uno o più PDF") as HTMLInputElement;
    expect(picker.multiple).toBe(true);
    fireEvent.change(picker, {target: {files: [pdfFile("Primo.pdf"), pdfFile("Secondo.pdf")]}});
    expect(screen.getByText("2 documenti selezionati")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", {name: "Converti 2 PDF e scarica ZIP"}));
    await waitFor(() => expect(names).toEqual(["PDF_Suite_PDF-A-2b.zip"]));
    expect(calls).toEqual(["/api/upload", "/api/pdfa", "/api/upload", "/api/pdfa"]);
    const zip = await JSZip.loadAsync(await bytes(downloads[0]));
    expect(Object.keys(zip.files)).toEqual(["Primo_PDF-A-2b.pdf", "Secondo_PDF-A-2b.pdf"]);
    expect(await zip.file("Primo_PDF-A-2b.pdf")?.async("string")).toBe("PDF/A di Primo.pdf");
    expect(await zip.file("Secondo_PDF-A-2b.pdf")?.async("string")).toBe("PDF/A di Secondo.pdf");
    expect(screen.getAllByText("✓ Completato")).toHaveLength(2);
  });

  it("scarica direttamente il PDF/A con un solo documento", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => url === "/api/upload"
      ? {ok: true, json: async () => ({filename: "Uno.pdf", pages: 1, signatureFlag: 0})}
      : pdfResponse("converted")));
    render(<PDFTools tool="pdfa" onBack={() => {}}/>);
    fireEvent.change(screen.getByLabelText("Carica uno o più PDF"), {target: {files: [pdfFile("Uno.pdf")]}});
    fireEvent.click(screen.getByRole("button", {name: "Converti e scarica PDF/A"}));
    await waitFor(() => expect(names).toEqual(["Uno_PDF-A-2b.pdf"]));
    expect(downloads[0].type).toBe("application/pdf");
  });

  it("continua dopo un errore e include nello ZIP solo i documenti riusciti", async () => {
    let counter = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/upload") {
        counter++;
        return {ok: counter !== 1, json: async () => ({error: "PDF non leggibile", filename: "file.pdf", pages: 1, signatureFlag: 0})};
      }
      return pdfResponse("converted");
    }));
    render(<PDFTools tool="pdfa" onBack={() => {}}/>);
    fireEvent.change(screen.getByLabelText("Carica uno o più PDF"), {target: {files: [pdfFile("Corrotto.pdf"), pdfFile("Valido.pdf")]}});
    fireEvent.click(screen.getByRole("button", {name: "Converti 2 PDF e scarica ZIP"}));
    await waitFor(() => expect(names).toEqual(["PDF_Suite_PDF-A-2b.zip"]));
    const zip = await JSZip.loadAsync(await bytes(downloads[0]));
    expect(Object.keys(zip.files)).toEqual(["Valido_PDF-A-2b.pdf"]);
    expect(screen.getByText("PDF non leggibile")).not.toBeNull();
    expect(screen.getByText(/1 documento non è stato convertito/)).not.toBeNull();
  });
});
