/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 8 : formats d'affichage en français.
 */

import type { TPlusStatsUser } from "./service";

const DATE_TIME = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" });
const DATE = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" });
const RELATIVE = new Intl.RelativeTimeFormat("fr-FR", { numeric: "auto" });

export const formatDateTime = (value: string | null | undefined) => (value ? DATE_TIME.format(new Date(value)) : "—");
export const formatDate = (value: string | null | undefined) => (value ? DATE.format(new Date(value)) : "—");

/** « il y a 3 jours », « hier », « il y a 2 heures ». */
export const formatAgo = (value: string | null | undefined) => {
  if (!value) return "jamais";
  const seconds = (new Date(value).getTime() - Date.now()) / 1000;
  const abs = Math.abs(seconds);
  if (abs < 3600) return RELATIVE.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return RELATIVE.format(Math.round(seconds / 3600), "hour");
  if (abs < 86400 * 60) return RELATIVE.format(Math.round(seconds / 86400), "day");
  return RELATIVE.format(Math.round(seconds / (86400 * 30)), "month");
};

export const userName = (user: TPlusStatsUser | null | undefined) => {
  if (!user) return "Ancien membre";
  const full = `${user.first_name ?? ""} ${user.last_name ?? ""}`.trim();
  return full || user.display_name;
};

export const plural = (count: number, singular: string, pluralForm = `${singular}s`) =>
  `${count} ${count > 1 ? pluralForm : singular}`;
