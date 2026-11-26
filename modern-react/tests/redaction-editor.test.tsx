// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import {PDFTools} from "../src/PDFTools";

afterEach(() => {cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals();});

function prepareEditor() {
  let exported: {boxes: Array<{page: number; x0: number; y0: number; x1: number; y1: number}>} | null = null;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: {body?: string}) => {
    if (url === "/api/upload") return {ok: true, json: async () => ({filename: "Prova.pdf", pages: 3, signatureFlag: 0})};
    if (url === "/api/redact") {
      exported = JSON.parse(init?.body || "{}");
      return {ok: true, headers: {get: () => "application/pdf"}, blob: async () => new Blob(["%PDF-1.7 synthetic"], {type: "application/pdf"})};
    }
    throw new Error("Endpoint inatteso: " + url);
  }));
  vi.stubGlobal("URL", {...URL,
    createObjectURL: vi.fn(() => "blob:redacted-pdf"),
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  const view = render(<PDFTools tool="redact" onBack={() => {}}/>);
  const file = {name: "Prova.pdf", size: 700, arrayBuffer: async () => new ArrayBuffer(700)} as File;
  fireEvent.change(screen.getByLabelText("Carica un PDF"), {target: {files: [file]}});
  return {view, getExport: () => exported};
}

function mockRect(layer: HTMLDivElement) {
  vi.spyOn(layer, "getBoundingClientRect").mockReturnValue({
    left: 100, top: 200, right: 500, bottom: 800,
    width: 400, height: 600, x: 100, y: 200, toJSON: () => ({}),
  });
}

describe("editor di oscuramento", () => {
  it("mostra miniature, sposta e ridimensiona le aree senza perdere l'anteprima, con annulla e ripristina", async () => {
    const {view} = prepareEditor();
    await waitFor(() => expect(view.container.querySelector(".tool-draw-layer")).not.toBeNull());
    expect(view.container.querySelectorAll(".tool-thumbnail")).toHaveLength(3);
    expect((view.container.querySelector(".tool-thumbnail img") as HTMLImageElement).src).toContain("thumb=1");
    const layer = view.container.querySelector(".tool-draw-layer") as HTMLDivElement;
    mockRect(layer);
    fireEvent.pointerDown(layer, {button: 0, clientX: 150, clientY: 250});
    fireEvent.pointerMove(layer, {button: 0, clientX: 320, clientY: 410});
    fireEvent.pointerUp(layer, {button: 0, clientX: 320, clientY: 410});
    const area = view.container.querySelector(".tool-redact-area.editable") as HTMLDivElement;
    expect(parseFloat(area.style.left)).toBeCloseTo(12.5);
    expect(screen.getByText("1 pagina con oscuramenti su 3")).not.toBeNull();

    fireEvent.pointerDown(area, {button: 0, clientX: 200, clientY: 300});
    fireEvent.pointerMove(layer, {button: 0, clientX: 240, clientY: 360});
    fireEvent.pointerUp(layer, {button: 0, clientX: 240, clientY: 360});
    expect(parseFloat(area.style.left)).toBeCloseTo(22.5);
    expect(parseFloat(area.style.top)).toBeCloseTo(18.333, 2);

    const resize = view.container.querySelector(".tool-resize-handle.se") as HTMLSpanElement;
    fireEvent.pointerDown(resize, {button: 0, clientX: 360, clientY: 470});
    fireEvent.pointerMove(layer, {button: 0, clientX: 400, clientY: 500});
    fireEvent.pointerUp(layer, {button: 0, clientX: 400, clientY: 500});
    expect(parseFloat(area.style.width)).toBeCloseTo(52.5);

    fireEvent.click(screen.getByRole("button", {name: "↶ Annulla"}));
    expect(parseFloat(area.style.width)).toBeCloseTo(42.5);
    fireEvent.click(screen.getByRole("button", {name: "↷ Ripristina"}));
    expect(parseFloat(area.style.width)).toBeCloseTo(52.5);

    fireEvent.click(screen.getByTitle("Vai alla pagina 2"));
    expect(screen.queryByRole("dialog", {name: "Editor PDF ingrandito"})).toBeNull();
    expect(view.container.querySelectorAll(".tool-redact-area.editable")).toHaveLength(0);
    expect((view.container.querySelector(".tool-image-wrap img") as HTMLImageElement).src).toContain("/api/page/2");
    fireEvent.click(screen.getByTitle("Vai alla pagina 1"));
    expect(view.container.querySelectorAll(".tool-redact-area.editable")).toHaveLength(1);
  });

  it("richiede la conferma finale e invia al motore coordinate effettivamente modificate", async () => {
    const {view, getExport} = prepareEditor();
    await waitFor(() => expect(view.container.querySelector(".tool-draw-layer")).not.toBeNull());
    const layer = view.container.querySelector(".tool-draw-layer") as HTMLDivElement;
    mockRect(layer);
    fireEvent.pointerDown(layer, {button: 0, clientX: 150, clientY: 250});
    fireEvent.pointerUp(layer, {button: 0, clientX: 320, clientY: 410});
    fireEvent.click(screen.getByRole("button", {name: "Verifica e scarica PDF"}));
    const dialog = screen.getByRole("dialog", {name: "Verifica gli oscuramenti"});
    expect(dialog).not.toBeNull();
    const confirm = screen.getByRole("button", {name: "Conferma e scarica PDF"}) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    expect(getExport()).toBeNull();
    fireEvent.click(within(dialog).getByRole("checkbox"));
    expect(confirm.disabled).toBe(false);
    fireEvent.click(confirm);
    await waitFor(() => expect(getExport()).not.toBeNull());
    expect(getExport()?.boxes).toHaveLength(1);
    expect(getExport()?.boxes[0].x0).toBeCloseTo(0.125);
    expect(getExport()?.boxes[0].y0).toBeCloseTo(0.08333, 3);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("adatta la pagina alla finestra, apre l'editor grande e permette di scorrere trascinando con la mano", async () => {
    const {view} = prepareEditor();
    await waitFor(() => expect(view.container.querySelector(".tool-canvas-scroll")).not.toBeNull());
    const viewport = view.container.querySelector(".tool-canvas-scroll") as HTMLDivElement;
    Object.defineProperty(viewport, "clientWidth", {configurable: true, value: 980});
    Object.defineProperty(viewport, "clientHeight", {configurable: true, value: 640});
    fireEvent(window, new Event("resize"));
    await waitFor(() => expect((view.container.querySelector(".tool-image-wrap") as HTMLDivElement).style.width).toMatch(/px$/));
    expect(parseFloat((view.container.querySelector(".tool-image-wrap") as HTMLDivElement).style.width)).toBeLessThan(980);

    fireEvent.click(screen.getByTitle("Vai alla pagina 2"));
    expect(screen.queryByRole("dialog", {name: "Editor PDF ingrandito"})).toBeNull();
    fireEvent.click(screen.getByRole("button", {name: "⛶ Apri editor grande"}));
    expect(screen.getByRole("dialog", {name: "Editor PDF ingrandito"})).not.toBeNull();
    expect((view.container.querySelector(".tool-image-wrap img") as HTMLImageElement).src).toContain("hd=1");
    fireEvent.click(screen.getByRole("button", {name: "✋ Sposta pagina"}));
    fireEvent.pointerDown(viewport, {button: 0, clientX: 210, clientY: 310});
    fireEvent.pointerMove(viewport, {button: 0, clientX: 170, clientY: 230});
    expect(viewport.scrollLeft).toBe(40);
    expect(viewport.scrollTop).toBe(80);
    fireEvent.pointerUp(viewport, {button: 0, clientX: 170, clientY: 230});

    fireEvent.click(screen.getByRole("button", {name: "▣ Seleziona area"}));
    const layer = view.container.querySelector(".tool-draw-layer") as HTMLDivElement;
    mockRect(layer);
    fireEvent.pointerDown(layer, {button: 0, clientX: 150, clientY: 250});
    fireEvent.pointerUp(layer, {button: 0, clientX: 320, clientY: 410});
    expect(view.container.querySelectorAll(".tool-redact-area.editable")).toHaveLength(1);
    fireEvent.keyDown(window, {key: "Escape"});
    expect(screen.queryByRole("dialog", {name: "Editor PDF ingrandito"})).toBeNull();
    expect(view.container.querySelectorAll(".tool-redact-area.editable")).toHaveLength(1);
    fireEvent.doubleClick(layer);
    expect(screen.getByRole("dialog", {name: "Editor PDF ingrandito"})).not.toBeNull();
  });
});
