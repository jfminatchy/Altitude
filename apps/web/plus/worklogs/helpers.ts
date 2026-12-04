/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 : durées et semaines.
 */

import type { TPlusSubmissionStatus } from "./service";

/** 135 → « 2 h 15 », 45 → « 45 min », 0 → « — ». */
export const formatMinutes = (minutes: number, empty = "—"): string => {
  if (!minutes) return empty;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${String(rest).padStart(2, "0")}` : `${hours} h`;
};

/**
 * Saisie libre d'une durée : « 1h30 », « 1 h 30 », « 1,5 », « 1.5h », « 90 », « 90m », « 45 min ».
 * Un nombre seul inférieur à 10 est compris comme des heures (1,5 → 90 min), sinon comme des minutes.
 * Renvoie null si la saisie n'est pas comprise.
 */
export const parseDuration = (input: string): number | null => {
  const text = input.trim().toLowerCase().replace(",", ".").replace(/\s+/g, "");
  if (!text) return null;
  const hm = /^(\d+(?:\.\d+)?)h(?:(\d{1,2})(?:m|min)?)?$/.exec(text);
  if (hm) return Math.round(parseFloat(hm[1]) * 60 + (hm[2] ? parseInt(hm[2], 10) : 0)) || null;
  const minutes = /^(\d+)(?:m|min)$/.exec(text);
  if (minutes) return parseInt(minutes[1], 10) || null;
  const plain = /^(\d+(?:\.\d+)?)$/.exec(text);
  if (plain) {
    const value = parseFloat(plain[1]);
    return Math.round(value < 10 ? value * 60 : value) || null;
  }
  return null;
};

const pad = (n: number) => String(n).padStart(2, "0");

/** Date locale au format AAAA-MM-JJ (sans passer par l'UTC). */
export const toISODate = (date: Date): string =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

export const fromISODate = (value: string): Date => {
  const [y, m, d] = value.split("-").map(Number);
  return new Date(y, m - 1, d);
};

export const mondayOf = (date: Date): Date => {
  const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7));
  return copy;
};

export const thisMonthStart = (): string => {
  const now = new Date();
  return toISODate(new Date(now.getFullYear(), now.getMonth(), 1));
};

export const addDays = (value: string, days: number): string => {
  const date = fromISODate(value);
  date.setDate(date.getDate() + days);
  return toISODate(date);
};

const DAY_FORMAT = new Intl.DateTimeFormat("fr-FR", { weekday: "short", day: "numeric" });
const LONG_FORMAT = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric" });
const SHORT_FORMAT = new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "2-digit", year: "numeric" });

export const formatDay = (value: string) => DAY_FORMAT.format(fromISODate(value));
export const formatLongDate = (value: string) => LONG_FORMAT.format(fromISODate(value));
export const formatShortDate = (value: string) => SHORT_FORMAT.format(fromISODate(value.slice(0, 10)));
export const formatWeek = (weekStart: string) =>
  `Semaine du ${formatLongDate(weekStart)} au ${formatLongDate(addDays(weekStart, 6))}`;

export const STATUS_STYLES: Record<TPlusSubmissionStatus, string> = {
  draft: "bg-layer-3 text-secondary",
  submitted: "bg-warning-subtle text-warning-primary",
  approved: "bg-success-subtle text-success-primary",
  rejected: "bg-danger-subtle text-danger-primary",
};

export const STATUS_LABELS: Record<TPlusSubmissionStatus, string> = {
  draft: "Non soumise",
  submitted: "En attente de validation",
  approved: "Validée",
  rejected: "Refusée",
};
