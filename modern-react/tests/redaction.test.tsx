// @vitest-environment jsdom
import * as React from "react";
import {afterEach, describe, expect, it, vi} from "vitest";
import {cleanup, fireEvent, render, screen, waitFor} from "@testing-library/react";
import {PDFTools} from "../src/PDFTools";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("selezione aree di oscuramento", () => {
  it("consente di disegnare un rettangolo senza far sparire l'interfaccia", async () => {
    const upload = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({filename: "test.pdf", pages: 2, signatureFlag: -1}),
    });
    vi.stubGlobal("fetch", upload);
    const view = render(<PDFTools tool="redact" onBack={() => {}}/>);
    const fakeFile = {
      name: "test.pdf", size: 500, arrayBuffer: async () => new ArrayBuffer(500),
    } as File;
    fireEvent.change(screen.getByLabelText("Carica un PDF"), {target: {files: [fakeFile]}});
    await waitFor(() => expect(view.container.querySelector(".tool-draw-layer")).not.toBeNull());

    const layer = view.container.querySelector(".tool-draw-layer") as HTMLDivElement;
    vi.spyOn(layer, "getBoundingClientRect").mockReturnValue({
      left: 100, top: 200, right: 500, bottom: 800,
      width: 400, height: 600, x: 100, y: 200, toJSON: () => ({}),
    });
    fireEvent.pointerDown(layer, {button: 0, pointerId: 1, clientX: 150, clientY: 250});
    fireEvent.pointerMove(layer, {button: 0, buttons: 1, pointerId: 1, clientX: 320, clientY: 410});
    fireEvent.pointerUp(layer, {button: 0, pointerId: 1, clientX: 320, clientY: 410});

    await waitFor(() => expect(view.container.querySelectorAll(".tool-redact-area").length).toBe(2));
    const selected = view.container.querySelector(".tool-redact-area:not(.drawing)") as HTMLDivElement;
    expect(parseFloat(selected.style.left)).toBeCloseTo(12.5);
    expect(parseFloat(selected.style.top)).toBeCloseTo(8.333, 2);
    expect(parseFloat(selected.style.width)).toBeCloseTo(42.5);
    expect(parseFloat(selected.style.height)).toBeCloseTo(26.667, 2);
    expect(screen.getByText("Oscuramento 1")).not.toBeNull();
    expect(screen.getByRole("heading", {name: "Oscura dati sensibili"})).not.toBeNull();
    expect(view.container.querySelector(".tool-preview img")).not.toBeNull();
    expect(view.container.querySelector("svg.tool-draw-layer")).toBeNull();
  });
});
