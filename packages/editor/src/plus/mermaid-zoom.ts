/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : calculs du zoom et du déplacement dans un diagramme Mermaid.
 *
 * Le diagramme garde sa taille naturelle (celle du viewBox de son SVG) et la vue lui applique
 * `translate(x, y) scale(scale)`, origine en haut à gauche. Tout est en pixels de la zone d'affichage.
 */

export type TSize = { width: number; height: number };
export type TPoint = { x: number; y: number };
export type TView = { scale: number; x: number; y: number };

export const MIN_SCALE = 0.05;
export const MAX_SCALE = 8;
/** Un clic sur « + » ou « − » multiplie ou divise le zoom par ce facteur. */
export const ZOOM_STEP = 1.25;
/** Hauteur maximale d'un diagramme dans la page, avant zoom. */
export const INLINE_MAX_HEIGHT = 560;
/** Hauteur minimale : un diagramme très large reste visible, et la barre de zoom ne le cache pas. */
export const INLINE_MIN_HEIGHT = 120;

export const clampScale = (scale: number): number => Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));

/**
 * Vue qui montre le diagramme en entier, centré dans la zone, sans dépasser `maxScale`
 * (1 dans la page : un petit diagramme n'est pas agrandi). `padding` : marge autour.
 */
export const fitView = (content: TSize, area: TSize, maxScale = 1, padding = 0): TView => {
  const width = Math.max(1, area.width - 2 * padding);
  const height = Math.max(1, area.height - 2 * padding);
  const scale = clampScale(Math.min(width / content.width, height / content.height, maxScale));
  return {
    scale,
    x: (area.width - content.width * scale) / 2,
    y: (area.height - content.height * scale) / 2,
  };
};

/** Zoom de `factor` autour de `point` : le point du diagramme sous `point` ne bouge pas. */
export const zoomAt = (view: TView, factor: number, point: TPoint): TView => {
  const scale = clampScale(view.scale * factor);
  const ratio = scale / view.scale;
  return {
    scale,
    x: point.x - (point.x - view.x) * ratio,
    y: point.y - (point.y - view.y) * ratio,
  };
};

export const panBy = (view: TView, dx: number, dy: number): TView => ({ ...view, x: view.x + dx, y: view.y + dy });

/**
 * Hauteur de la zone d'affichage dans la page : le diagramme ajusté à la largeur, entre
 * INLINE_MIN_HEIGHT (sans dépasser la hauteur naturelle d'un petit diagramme) et INLINE_MAX_HEIGHT.
 */
export const inlineHeight = (content: TSize, width: number, maxHeight = INLINE_MAX_HEIGHT): number => {
  const fitted = content.height * Math.min(1, width / content.width);
  const minimum = Math.min(INLINE_MIN_HEIGHT, content.height);
  return Math.ceil(Math.min(Math.max(fitted, minimum), maxHeight));
};

/** Taille naturelle d'un SVG produit par Mermaid, lue dans son viewBox (ou width/height). */
export const svgNaturalSize = (svg: Element): TSize | null => {
  const viewBox = (svg.getAttribute("viewBox") ?? "")
    .trim()
    .split(/[\s,]+/)
    .map(Number);
  if (viewBox.length === 4 && viewBox[2] > 0 && viewBox[3] > 0) return { width: viewBox[2], height: viewBox[3] };
  const width = parseFloat(svg.getAttribute("width") ?? "");
  const height = parseFloat(svg.getAttribute("height") ?? "");
  if (width > 0 && height > 0) return { width, height };
  return null;
};

/** Facteur de zoom d'un cran de molette (deltaY en pixels ; négatif = vers le haut = zoom avant). */
export const wheelFactor = (deltaY: number, deltaMode = 0): number => {
  const pixels = deltaMode === 1 ? deltaY * 16 : deltaMode === 2 ? deltaY * 400 : deltaY;
  return Math.exp(-Math.max(-200, Math.min(200, pixels)) * 0.002);
};
