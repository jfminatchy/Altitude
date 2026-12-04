/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : libellés et icônes des types de colonnes et des filtres.
 */

import type { ReactNode } from "react";
import {
  CalendarOutline,
  CheckSquareOutline,
  HashOutline,
  LinkOutline,
  MultiTagOutline,
  TextOutline,
  UserOutline,
  WorkItemsOutline,
  DropdownOutline,
} from "@makeplane/propel/icons";
import type { TPlusColumn, TPlusColumnType } from "./service";

export const COLUMN_TYPES: { type: TPlusColumnType; label: string }[] = [
  { type: "text", label: "Texte" },
  { type: "number", label: "Nombre" },
  { type: "date", label: "Date" },
  { type: "checkbox", label: "Case à cocher" },
  { type: "select", label: "Sélection" },
  { type: "multi_select", label: "Multi-sélection" },
  { type: "person", label: "Personne" },
  { type: "work_item", label: "Tâche" },
  { type: "url", label: "URL" },
];

export const typeLabel = (type: TPlusColumnType) => COLUMN_TYPES.find((t) => t.type === type)?.label ?? type;

export function ColumnTypeIcon(props: { type: TPlusColumnType }): ReactNode {
  const className = "size-3.5 shrink-0 text-tertiary";
  switch (props.type) {
    case "number":
      return <HashOutline className={className} />;
    case "date":
      return <CalendarOutline className={className} />;
    case "checkbox":
      return <CheckSquareOutline className={className} />;
    case "select":
      return <DropdownOutline className={className} />;
    case "multi_select":
      return <MultiTagOutline className={className} />;
    case "person":
      return <UserOutline className={className} />;
    case "work_item":
      return <WorkItemsOutline className={className} />;
    case "url":
      return <LinkOutline className={className} />;
    default:
      return <TextOutline className={className} />;
  }
}

const EMPTY = ["is_empty", "is_not_empty"];

/** Opérateurs de filtre par type (mêmes listes que le serveur). */
export const OPERATORS: Record<TPlusColumnType, string[]> = {
  text: ["contains", "not_contains", "is", "is_not", ...EMPTY],
  url: ["contains", "not_contains", "is", "is_not", ...EMPTY],
  number: ["is", "is_not", "gt", "gte", "lt", "lte", ...EMPTY],
  date: ["is", "is_not", "gt", "gte", "lt", "lte", ...EMPTY],
  checkbox: ["checked", "unchecked"],
  select: ["is", "is_not", ...EMPTY],
  multi_select: ["contains", "not_contains", ...EMPTY],
  person: ["is", "is_not", ...EMPTY],
  work_item: ["contains", "is", ...EMPTY],
};

export const operatorLabel = (column: TPlusColumn, operator: string): string => {
  if (column.type === "date") {
    const dates: Record<string, string> = { gt: "après le", gte: "à partir du", lt: "avant le", lte: "jusqu'au" };
    if (dates[operator]) return dates[operator];
  }
  const labels: Record<string, string> = {
    contains: "contient",
    not_contains: "ne contient pas",
    is: "est",
    is_not: "n'est pas",
    gt: "supérieur à",
    gte: "supérieur ou égal à",
    lt: "inférieur à",
    lte: "inférieur ou égal à",
    is_empty: "est vide",
    is_not_empty: "n'est pas vide",
    checked: "est cochée",
    unchecked: "n'est pas cochée",
  };
  return labels[operator] ?? operator;
};

export const needsValue = (operator: string) => ![...EMPTY, "checked", "unchecked"].includes(operator);

export const OPTION_COLORS = ["#64748b", "#3b82f6", "#22c55e", "#f59e0b", "#ef4444", "#a855f7", "#06b6d4", "#ec4899"];

const numberFormat = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 6 });
export const formatNumber = (value: number) => numberFormat.format(value);

/** « 2026-12-31 » → « 31/12/2026 ». */
export const formatDate = (value: string) => {
  const [year, month, day] = value.split("-");
  return day && month && year ? `${day}/${month}/${year}` : value;
};

export const defaultWidth = (column: TPlusColumn, index: number) =>
  column.width ?? (index === 0 ? 240 : column.type === "checkbox" ? 110 : 180);
