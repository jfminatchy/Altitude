/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : calculs du zoom et du déplacement des diagrammes Mermaid.
 */

import { describe, expect, it } from "vitest";
import {
  INLINE_MAX_HEIGHT,
  INLINE_MIN_HEIGHT,
  MAX_SCALE,
  MIN_SCALE,
  fitView,
  inlineHeight,
  panBy,
  svgNaturalSize,
  wheelFactor,
  zoomAt,
} from "../mermaid-zoom";

describe("fitView", () => {
  it("réduit un grand diagramme pour le montrer en entier, centré", () => {
    const view = fitView({ width: 2000, height: 500 }, { width: 1000, height: 400 });
    expect(view.scale).toBe(0.5);
    expect(view.x).toBe(0);
    expect(view.y).toBe(75);
  });

  it("n'agrandit pas un petit diagramme dans la page, mais l'agrandit en plein écran", () => {
    expect(fitView({ width: 200, height: 100 }, { width: 1000, height: 400 }).scale).toBe(1);
    const lightbox = fitView({ width: 200, height: 100 }, { width: 1000, height: 600 }, 3, 50);
    expect(lightbox.scale).toBe(3);
    expect(lightbox.x).toBe(200);
  });

  it("tient compte de la marge", () => {
    expect(fitView({ width: 900, height: 100 }, { width: 1000, height: 1000 }, 1, 50).scale).toBe(1);
    expect(fitView({ width: 1800, height: 100 }, { width: 1000, height: 1000 }, 1, 50).scale).toBe(0.5);
  });
});

describe("zoomAt", () => {
  it("garde immobile le point du diagramme sous le pointeur", () => {
    const view = { scale: 1, x: 10, y: 20 };
    const point = { x: 110, y: 70 };
    const zoomed = zoomAt(view, 2, point);
    expect(zoomed.scale).toBe(2);
    // Le point (100, 50) du diagramme reste sous le pointeur.
    expect(zoomed.x + 100 * zoomed.scale).toBe(point.x);
    expect(zoomed.y + 50 * zoomed.scale).toBe(point.y);
  });

  it("borne le zoom", () => {
    expect(zoomAt({ scale: 6, x: 0, y: 0 }, 10, { x: 0, y: 0 }).scale).toBe(MAX_SCALE);
    expect(zoomAt({ scale: 0.2, x: 0, y: 0 }, 0.001, { x: 0, y: 0 }).scale).toBe(MIN_SCALE);
  });
});

it("panBy déplace la vue", () => {
  expect(panBy({ scale: 2, x: 1, y: 2 }, 10, -5)).toEqual({ scale: 2, x: 11, y: -3 });
});

describe("inlineHeight", () => {
  it("suit la largeur, plafonnée", () => {
    expect(inlineHeight({ width: 400, height: 300 }, 800)).toBe(300);
    expect(inlineHeight({ width: 1600, height: 400 }, 800)).toBe(200);
    expect(inlineHeight({ width: 400, height: 3000 }, 800)).toBe(INLINE_MAX_HEIGHT);
  });

  it("garde une hauteur minimale pour un diagramme très large, sauf s'il est plus petit", () => {
    expect(inlineHeight({ width: 4000, height: 120 }, 200)).toBe(INLINE_MIN_HEIGHT);
    expect(inlineHeight({ width: 4000, height: 60 }, 200)).toBe(60);
  });
});

const svg = (attributes: Record<string, string>) => {
  const element = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  return element;
};

describe("svgNaturalSize", () => {
  it("lit le viewBox que produit Mermaid", () => {
    expect(svgNaturalSize(svg({ viewBox: "-8 -8 1234.5 456", width: "100%" }))).toEqual({
      width: 1234.5,
      height: 456,
    });
  });

  it("se rabat sur width et height, sinon renvoie null", () => {
    expect(svgNaturalSize(svg({ width: "300", height: "200px" }))).toEqual({ width: 300, height: 200 });
    expect(svgNaturalSize(svg({ width: "100%" }))).toBeNull();
  });
});

it("wheelFactor : vers le haut zoome, vers le bas dézoome, borné", () => {
  expect(wheelFactor(-100)).toBeGreaterThan(1);
  expect(wheelFactor(100)).toBeLessThan(1);
  expect(wheelFactor(100) * wheelFactor(-100)).toBeCloseTo(1);
  expect(wheelFactor(-100000)).toBe(wheelFactor(-200));
  expect(wheelFactor(-3, 1)).toBe(wheelFactor(-48));
});
