/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : affichage zoomable d'un diagramme Mermaid (boutons, plein écran).
 */

import { createElement } from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MermaidViewer } from "../mermaid-viewer";

// Mermaid produit un SVG de largeur 100 % et de taille réelle dans son viewBox.
const SVG = '<svg viewBox="0 0 400 200" width="100%" style="max-width: 400px;"><rect width="400" height="200"/></svg>';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let container: HTMLDivElement;
let root: Root;

const button = (label: string, scope: ParentNode = document) =>
  scope.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
const percent = (scope: ParentNode) => scope.querySelector("[aria-live]")?.textContent;

beforeEach(() => {
  // La zone d'affichage mesure 800 px de large.
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(800);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(600);
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.restoreAllMocks();
});

describe("MermaidViewer", () => {
  it("affiche le SVG à sa taille naturelle, ajusté, et zoome avec les boutons", () => {
    act(() => root.render(createElement(MermaidViewer, { svg: SVG })));
    const svg = container.querySelector("svg");
    expect(svg?.getAttribute("width")).toBe("400");
    expect(svg?.getAttribute("height")).toBe("200");
    expect(percent(container)).toBe("100%");

    act(() => button("Zoom avant", container)?.click());
    expect(percent(container)).toBe("125%");
    act(() => button("Zoom arrière", container)?.click());
    act(() => button("Zoom arrière", container)?.click());
    expect(percent(container)).toBe("80%");
    act(() => button("Ajuster à la zone", container)?.click());
    expect(percent(container)).toBe("100%");
  });

  it("ouvre le plein écran, qui se ferme par Échap ou par le bouton", () => {
    act(() => root.render(createElement(MermaidViewer, { svg: SVG })));
    act(() => button("Plein écran", container)?.click());
    const dialog = document.querySelector('[role="dialog"]');
    expect(dialog).not.toBeNull();
    // En plein écran, un petit diagramme est agrandi pour remplir l'écran (marge de 48 px).
    expect(percent(dialog!)).toBe("176%");

    // Le focus peut rester dans l'éditeur de la page : les touches sont lues sur le document.
    const outside = document.createElement("div");
    outside.contentEditable = "true";
    document.body.append(outside);
    const plus = new KeyboardEvent("keydown", { key: "+", bubbles: true, cancelable: true });
    act(() => {
      outside.dispatchEvent(plus);
    });
    expect(plus.defaultPrevented).toBe(true);
    expect(percent(dialog!)).toBe("220%");
    act(() => {
      outside.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    });
    outside.remove();
    expect(document.querySelector('[role="dialog"]')).toBeNull();

    act(() => button("Plein écran", container)?.click());
    act(() => button("Fermer")?.click());
    expect(document.querySelector('[role="dialog"]')).toBeNull();
  });

  it("le double-clic appelle onDoubleClick (ouvrir le source) s'il est fourni", () => {
    const onDoubleClick = vi.fn();
    act(() => root.render(createElement(MermaidViewer, { svg: SVG, onDoubleClick })));
    act(() => {
      container
        .querySelector('[data-testid="plus-mermaid-viewport"]')!
        .dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    });
    expect(onDoubleClick).toHaveBeenCalledOnce();
    expect(document.querySelector('[role="dialog"]')).toBeNull();
  });
});
