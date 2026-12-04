/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : vue « tableau » d'une base (édition en ligne, colonnes, lignes).
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuSeparator,
  MenuSubmenu,
  MenuSubmenuContent,
  MenuSubmenuTrigger,
  MenuTrigger,
} from "@makeplane/propel/components/menu";
import { AddOutline, DeleteOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
import { PlusCell } from "./cells";
import { COLUMN_TYPES, ColumnTypeIcon, OPTION_COLORS, defaultWidth, typeLabel } from "./constants";
import { PlusPopover, inputClass } from "./popover";
import type { TPlusColumn, TPlusColumnType, TPlusOption } from "./service";
import type { TPlusDatabaseApi } from "./use-database";

type Props = { api: TPlusDatabaseApi; workspaceSlug: string };

export function OptionsEditor(props: {
  column: TPlusColumn;
  onSave: (options: TPlusOption[]) => void;
  onClose: () => void;
}) {
  const { column, onSave, onClose } = props;
  const [options, setOptions] = useState<TPlusOption[]>(column.options);
  const update = (index: number, patch: Partial<TPlusOption>) =>
    setOptions(options.map((o, i) => (i === index ? { ...o, ...patch } : o)));
  return (
    <PlusPopover onClose={onClose} className="w-80">
      <p className="mb-2 text-caption-md-medium text-secondary">Choix de « {column.name} »</p>
      <ul className="flex flex-col gap-1.5">
        {options.map((option, index) => (
          <li key={option.id} className="flex items-center gap-1.5">
            <select
              aria-label="Couleur"
              className="h-7 w-9 shrink-0 cursor-pointer rounded-sm border border-subtle"
              style={{ backgroundColor: option.color }}
              value={option.color}
              onChange={(event) => update(index, { color: event.target.value })}
            >
              {OPTION_COLORS.map((color) => (
                <option key={color} value={color} style={{ backgroundColor: color }}>
                  {color}
                </option>
              ))}
            </select>
            <input
              className={inputClass}
              aria-label="Libellé"
              value={option.label}
              onChange={(event) => update(index, { label: event.target.value })}
            />
            <button
              type="button"
              aria-label={`Retirer « ${option.label} »`}
              className="shrink-0 rounded-sm p-1 text-tertiary hover:bg-layer-transparent-hover hover:text-danger-primary"
              onClick={() => setOptions(options.filter((_, i) => i !== index))}
            >
              <DeleteOutline className="size-3.5" />
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="mt-2 text-caption-md-regular text-secondary hover:underline"
        onClick={() =>
          setOptions([
            ...options,
            {
              id: "",
              label: `Choix ${options.length + 1}`,
              color: OPTION_COLORS[options.length % OPTION_COLORS.length],
            },
          ])
        }
      >
        + Ajouter un choix
      </button>
      <p className="mt-2 text-caption-sm-regular text-tertiary">
        Retirer un choix le vide des lignes qui l&apos;utilisent.
      </p>
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="secondary" size="sm" stretch="auto" label="Annuler" onClick={onClose} />
        <Button
          variant="primary"
          size="sm"
          stretch="auto"
          label="Enregistrer"
          onClick={() => onSave(options.filter((o) => o.label.trim()))}
        />
      </div>
    </PlusPopover>
  );
}

function ColumnHeader(props: { column: TPlusColumn; api: TPlusDatabaseApi }) {
  const { column, api } = props;
  const [renaming, setRenaming] = useState(false);
  const [editingOptions, setEditingOptions] = useState(false);
  const [name, setName] = useState(column.name);
  const sorted = api.view.sorts.find((s) => s.column === column.id);

  if (!api.canEdit) {
    return (
      <div className="flex items-center gap-1.5 px-2 py-1.5 text-caption-md-medium text-secondary">
        <ColumnTypeIcon type={column.type} />
        <span className="truncate">{column.name}</span>
        {sorted && <span className="text-tertiary">{sorted.direction === "asc" ? "↑" : "↓"}</span>}
      </div>
    );
  }

  const rename = () => {
    setRenaming(false);
    if (name.trim() && name.trim() !== column.name) void api.updateColumn(column.id, { name: name.trim() });
    else setName(column.name);
  };

  const sortBy = (direction: "asc" | "desc") =>
    api.setView({ sorts: [{ column: column.id, direction }, ...api.view.sorts.filter((s) => s.column !== column.id)] });

  return (
    <div className="relative">
      {renaming ? (
        <input
          // oxlint-disable-next-line jsx-a11y/no-autofocus -- « Renommer » vient d'être choisi
          autoFocus
          className={cn(inputClass, "my-0.5")}
          value={name}
          aria-label="Nom de la colonne"
          onChange={(event) => setName(event.target.value)}
          onBlur={rename}
          onKeyDown={(event) => {
            event.stopPropagation();
            if (event.key === "Enter") rename();
            if (event.key === "Escape") {
              setName(column.name);
              setRenaming(false);
            }
          }}
        />
      ) : (
        <Menu>
          <MenuTrigger
            render={
              <button
                type="button"
                className="flex w-full items-center gap-1.5 px-2 py-1.5 text-left text-caption-md-medium text-secondary hover:bg-layer-transparent-hover"
              >
                <ColumnTypeIcon type={column.type} />
                <span className="truncate">{column.name}</span>
                {sorted && <span className="text-tertiary">{sorted.direction === "asc" ? "↑" : "↓"}</span>}
              </button>
            }
          />
          <MenuContent>
            <MenuItem label="Renommer" onClick={() => setRenaming(true)} />
            <MenuSubmenu>
              <MenuSubmenuTrigger label="Type" trailing={typeLabel(column.type)} />
              <MenuSubmenuContent>
                {COLUMN_TYPES.map((t) => (
                  <MenuItem
                    key={t.type}
                    icon={<ColumnTypeIcon type={t.type} />}
                    label={t.label}
                    selected={t.type === column.type}
                    onClick={() => t.type !== column.type && void api.updateColumn(column.id, { type: t.type })}
                  />
                ))}
              </MenuSubmenuContent>
            </MenuSubmenu>
            {(column.type === "select" || column.type === "multi_select") && (
              <MenuItem label="Modifier les choix" onClick={() => setEditingOptions(true)} />
            )}
            <MenuSeparator />
            <MenuItem label="Trier par ordre croissant" onClick={() => sortBy("asc")} />
            <MenuItem label="Trier par ordre décroissant" onClick={() => sortBy("desc")} />
            <MenuSeparator />
            <MenuItem
              variant="danger"
              label="Supprimer la colonne"
              onClick={() => void api.deleteColumn(column.id)}
              disabled={(api.data?.columns.length ?? 0) <= 1}
            />
          </MenuContent>
        </Menu>
      )}
      {editingOptions && (
        <OptionsEditor
          column={column}
          onClose={() => setEditingOptions(false)}
          onSave={(options) => {
            setEditingOptions(false);
            void api.updateColumn(column.id, { options });
          }}
        />
      )}
    </div>
  );
}

function AddColumn(props: { api: TPlusDatabaseApi }) {
  const { api } = props;
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [type, setType] = useState<TPlusColumnType>("text");
  const submit = async () => {
    if (!name.trim()) return;
    const created = await api.addColumn({ name: name.trim(), type });
    if (created) {
      setName("");
      setType("text");
      setOpen(false);
    }
  };
  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Ajouter une colonne"
        className="flex h-full items-center px-2 py-1.5 text-tertiary hover:bg-layer-transparent-hover hover:text-primary"
        onClick={() => setOpen(true)}
      >
        <AddOutline className="size-3.5" />
      </button>
      {open && (
        <PlusPopover onClose={() => setOpen(false)} align="right" className="w-64">
          <div className="flex flex-col gap-2">
            <input
              // oxlint-disable-next-line jsx-a11y/no-autofocus -- fenêtre ouverte pour saisir le nom
              autoFocus
              className={inputClass}
              placeholder="Nom de la colonne"
              value={name}
              onChange={(event) => setName(event.target.value)}
              onKeyDown={(event) => event.key === "Enter" && void submit()}
            />
            <select
              aria-label="Type de la colonne"
              className={inputClass}
              value={type}
              onChange={(event) => setType(event.target.value as TPlusColumnType)}
            >
              {COLUMN_TYPES.map((t) => (
                <option key={t.type} value={t.type}>
                  {t.label}
                </option>
              ))}
            </select>
            <Button
              variant="primary"
              size="sm"
              stretch="auto"
              label="Ajouter la colonne"
              disabled={!name.trim()}
              onClick={() => void submit()}
            />
          </div>
        </PlusPopover>
      )}
    </div>
  );
}

export function PlusTableView(props: Props) {
  const { api, workspaceSlug } = props;
  const data = api.data;
  if (!data) return null;
  const columns = data.columns;
  const template = `${columns.map((c, i) => `${defaultWidth(c, i)}px`).join(" ")}${api.canEdit ? " 40px" : ""}`;
  const gutter = api.canEdit ? "28px " : "";

  return (
    <div className="overflow-x-auto pb-1">
      <div className="inline-grid min-w-full" style={{ gridTemplateColumns: `${gutter}${template}` }} role="table">
        <div className="contents" role="row">
          {api.canEdit && <div className="border-b border-subtle" />}
          {columns.map((column) => (
            <div key={column.id} role="columnheader" className="border-b border-l border-subtle first:border-l-0">
              <ColumnHeader column={column} api={api} />
            </div>
          ))}
          {api.canEdit && (
            <div className="border-b border-l border-subtle">
              <AddColumn api={api} />
            </div>
          )}
        </div>
        {data.rows.map((row) => (
          <div key={row.id} className="group/row contents" role="row">
            {api.canEdit && (
              <div className="flex items-center justify-center border-b border-subtle">
                <button
                  type="button"
                  aria-label="Supprimer la ligne"
                  className="invisible rounded-sm p-1 text-tertiary group-hover/row:visible hover:text-danger-primary"
                  onClick={() => void api.deleteRows([row.id])}
                >
                  <DeleteOutline className="size-3.5" />
                </button>
              </div>
            )}
            {columns.map((column) => (
              <div key={column.id} role="cell" className="border-b border-l border-subtle first:border-l-0">
                <PlusCell
                  column={column}
                  rowId={row.id}
                  value={row.values[column.id] ?? null}
                  api={api}
                  workspaceSlug={workspaceSlug}
                />
              </div>
            ))}
            {api.canEdit && <div className="border-b border-l border-subtle" />}
          </div>
        ))}
      </div>
      {data.rows.length === 0 && (
        <p className="px-2 py-3 text-body-xs-regular text-tertiary">
          {data.row_count > 0 ? "Aucune ligne ne correspond aux filtres." : "Aucune ligne pour l'instant."}
        </p>
      )}
      {api.canEdit && (
        <button
          type="button"
          className="mt-1 flex items-center gap-1 rounded-sm px-2 py-1 text-body-xs-regular text-tertiary hover:bg-layer-transparent-hover hover:text-primary"
          onClick={() => void api.addRow()}
        >
          <AddOutline className="size-3.5" />
          Nouvelle ligne
        </button>
      )}
    </div>
  );
}
