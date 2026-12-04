/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : vue « tableau en colonnes » (kanban) d'une base, groupée par une colonne
 * « sélection ». Glisser une carte d'une colonne à l'autre change sa valeur ; un clic ouvre sa fiche.
 */

import { useState } from "react";
import { createPortal } from "react-dom";
import { Button } from "@makeplane/propel/components/button";
import { AddOutline, CloseOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
import { CellValue, OptionPill, PlusCell } from "./cells";
import { ColumnTypeIcon } from "./constants";
import { inputClass } from "./popover";
import type { TPlusColumn, TPlusOption, TPlusRow } from "./service";
import type { TPlusDatabaseApi } from "./use-database";

type Props = { api: TPlusDatabaseApi; workspaceSlug: string };

/** Fiche d'une ligne : toutes ses valeurs, modifiables. */
export function PlusRowDialog(props: {
  api: TPlusDatabaseApi;
  workspaceSlug: string;
  rowId: string;
  onClose: () => void;
}) {
  const { api, workspaceSlug, rowId, onClose } = props;
  const row = api.data?.rows.find((r) => r.id === rowId);
  if (!api.data || !row) return null;
  const title = titleOf(api.data.columns, row);
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-backdrop p-8"
      role="presentation"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Escape") onClose();
      }}
    >
      <div
        role="dialog"
        aria-label={title}
        className="mt-12 w-full max-w-xl rounded-lg border border-subtle bg-surface-1 p-4 shadow-raised-200"
      >
        <div className="mb-3 flex items-center gap-2">
          <h3 className="flex-1 truncate text-h5-medium text-primary">{title}</h3>
          <button
            type="button"
            aria-label="Fermer"
            className="rounded-sm p-1 text-tertiary hover:bg-layer-transparent-hover"
            onClick={onClose}
          >
            <CloseOutline className="size-4" />
          </button>
        </div>
        <dl className="grid grid-cols-[160px_1fr] gap-y-1">
          {api.data.columns.map((column) => (
            <div key={column.id} className="contents">
              <dt className="flex items-center gap-1.5 py-1.5 text-caption-md-medium text-secondary">
                <ColumnTypeIcon type={column.type} />
                <span className="truncate">{column.name}</span>
              </dt>
              <dd className="min-h-8 rounded-sm border border-transparent hover:border-subtle">
                <PlusCell
                  column={column}
                  rowId={row.id}
                  value={row.values[column.id] ?? null}
                  api={api}
                  workspaceSlug={workspaceSlug}
                />
              </dd>
            </div>
          ))}
        </dl>
        {api.canEdit && (
          <div className="mt-4 flex justify-end">
            <Button
              variant="danger"
              size="sm"
              stretch="auto"
              label="Supprimer la ligne"
              onClick={() => {
                onClose();
                void api.deleteRows([row.id]);
              }}
            />
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

/** Titre d'une ligne : la première colonne « texte » remplie. */
export const titleOf = (columns: TPlusColumn[], row: TPlusRow) => {
  const column = columns.find((c) => c.type === "text" && row.values[c.id]);
  return column ? String(row.values[column.id]) : "Sans titre";
};

function Card(props: { api: TPlusDatabaseApi; row: TPlusRow; groupBy: TPlusColumn; onOpen: () => void }) {
  const { api, row, groupBy, onOpen } = props;
  const data = api.data;
  if (!data) return null;
  const titleColumn = data.columns.find((c) => c.type === "text" && row.values[c.id]);
  const details = data.columns
    .filter((c) => c.id !== groupBy.id && c.id !== titleColumn?.id)
    .filter((c) => {
      const value = row.values[c.id];
      return value !== null && value !== undefined && value !== "" && !(Array.isArray(value) && !value.length);
    })
    .slice(0, 4);
  return (
    <div
      // oxlint-disable-next-line jsx-a11y/prefer-tag-over-role -- la carte contient des liens (tâche, URL), interdits dans un <button>
      role="button"
      tabIndex={0}
      draggable={api.canEdit}
      onDragStart={(event) => {
        event.dataTransfer.setData("text/plus-pagedb-row", row.id);
        event.dataTransfer.effectAllowed = "move";
      }}
      onClick={onOpen}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Enter") onOpen();
      }}
      className={cn(
        "shadow-sm flex flex-col gap-1.5 rounded-md border border-subtle bg-surface-1 p-2.5 text-left hover:border-strong",
        { "cursor-grab": api.canEdit }
      )}
    >
      <span className="text-body-xs-medium text-primary">{titleOf(data.columns, row)}</span>
      {details.map((column) => (
        <span key={column.id} className="flex min-w-0 items-center gap-1.5 text-caption-md-regular text-secondary">
          <ColumnTypeIcon type={column.type} />
          <span className="min-w-0 truncate">
            <CellValue column={column} value={row.values[column.id] ?? null} data={data} />
          </span>
        </span>
      ))}
    </div>
  );
}

export function PlusBoardView(props: Props) {
  const { api, workspaceSlug } = props;
  const [openRow, setOpenRow] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const data = api.data;
  if (!data) return null;
  const selects = data.columns.filter((c) => c.type === "select");
  const groupBy = data.columns.find((c) => c.id === api.view.group_by && c.type === "select") ?? null;

  if (!groupBy) {
    return (
      <div className="flex flex-col items-start gap-2 rounded-md border border-dashed border-subtle p-4 text-body-xs-regular text-secondary">
        {selects.length === 0 ? (
          <span>
            Le tableau en colonnes regroupe les lignes par une colonne « Sélection ». Ajoutez-en une (vue Tableau,
            bouton « + »).
          </span>
        ) : api.canEdit ? (
          <label className="flex items-center gap-2">
            Regrouper par
            <select
              className={cn(inputClass, "w-48")}
              value=""
              onChange={(event) => api.setView({ group_by: event.target.value })}
            >
              <option value="" disabled>
                Choisir une colonne
              </option>
              {selects.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span>Aucune colonne de regroupement n&apos;est choisie pour cette base.</span>
        )}
      </div>
    );
  }

  const groups: { key: string; option: TPlusOption | null; rows: TPlusRow[] }[] = [
    { key: "", option: null, rows: [] },
    ...groupBy.options.map((option) => ({ key: option.id, option, rows: [] as TPlusRow[] })),
  ];
  for (const row of data.rows) {
    const value = row.values[groupBy.id];
    const group = groups.find((g) => g.key === (typeof value === "string" ? value : "")) ?? groups[0];
    group.rows.push(row);
  }
  const shown = groups.filter((g) => g.option || g.rows.length > 0);

  const drop = (key: string, rowId: string) => {
    setOver(null);
    const row = data.rows.find((r) => r.id === rowId);
    if (!row || (row.values[groupBy.id] ?? "") === key) return;
    api.setCell(rowId, groupBy.id, key || null);
  };

  return (
    <div className="flex gap-3 overflow-x-auto pb-2">
      {shown.map((group) => (
        <section
          key={group.key || "aucun"}
          aria-label={group.option?.label ?? `Sans ${groupBy.name}`}
          className={cn("flex w-64 shrink-0 flex-col gap-2 rounded-md bg-layer-1 p-2", {
            "ring-2 ring-accent-strong": over === group.key,
          })}
          onDragOver={(event) => {
            if (!api.canEdit) return;
            event.preventDefault();
            setOver(group.key);
          }}
          onDragLeave={() => setOver(null)}
          onDrop={(event) => {
            event.preventDefault();
            const rowId = event.dataTransfer.getData("text/plus-pagedb-row");
            if (rowId) drop(group.key, rowId);
          }}
        >
          <header className="flex items-center gap-2 px-1">
            {group.option ? (
              <OptionPill option={group.option} />
            ) : (
              <span className="text-caption-md-medium text-tertiary">Sans {groupBy.name}</span>
            )}
            <span className="text-caption-md-regular text-tertiary">{group.rows.length}</span>
          </header>
          {group.rows.map((row) => (
            <Card key={row.id} api={api} row={row} groupBy={groupBy} onOpen={() => setOpenRow(row.id)} />
          ))}
          {api.canEdit && (
            <button
              type="button"
              className="flex items-center gap-1 rounded-sm px-1 py-1 text-caption-md-regular text-tertiary hover:bg-layer-transparent-hover hover:text-primary"
              onClick={async () => {
                const row = await api.addRow(group.key ? { [groupBy.id]: group.key } : {});
                if (row) setOpenRow(row.id);
              }}
            >
              <AddOutline className="size-3.5" />
              Nouvelle carte
            </button>
          )}
        </section>
      ))}
      {openRow && (
        <PlusRowDialog api={api} workspaceSlug={workspaceSlug} rowId={openRow} onClose={() => setOpenRow(null)} />
      )}
    </div>
  );
}
