/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 2 : petites fonctions partagées.
 */

import type { TPlusTemplateType } from "./service";

export const TYPE_LABELS: Record<TPlusTemplateType, string> = {
  work_item: "Tâche",
  page: "Page",
  project: "Projet",
};

const escapeHtml = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** Texte simple → HTML de l'éditeur de Plane : un paragraphe par ligne. */
export const textToHtml = (text: string): string => {
  const lines = text.split("\n").map((line) => line.trim());
  if (lines.every((line) => !line)) return "<p></p>";
  return lines.map((line) => `<p>${escapeHtml(line)}</p>`).join("");
};

/** HTML → texte simple (aperçu et saisie) ; les blocs deviennent des lignes. */
export const htmlToText = (html: string): string => {
  if (!html) return "";
  const withBreaks = html.replace(/<\/(p|h[1-6]|li|div|blockquote)>/gi, "\n").replace(/<br\s*\/?>/gi, "\n");
  const doc = new DOMParser().parseFromString(withBreaks, "text/html");
  return (doc.body.textContent ?? "")
    .split("\n")
    .map((line) => line.trim())
    .filter((line, i, all) => line || (i > 0 && all[i - 1]))
    .join("\n")
    .trim();
};

/** « 2026-12-07 » → « lun. 7 déc. 2026 » (date d'un jour, sans fuseau). */
export const formatDay = (isoDate: string | null | undefined): string => {
  if (!isoDate) return "—";
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString("fr-FR", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
};

export const WEEKDAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];
