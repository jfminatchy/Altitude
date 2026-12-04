/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : barre d'outils d'une base — nom, vue (tableau / colonnes), tri, filtres,
 * import et export CSV, suppression.
 */

import { useRef, useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "@makeplane/propel/components/menu";
import {
  BoardLayoutOutline,
  DeleteOutline,
  FilterOutline,
  MoreHorizontalOutline,
  SortAscendingOutline,
  TableLayoutOutline,
} from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { OPERATORS, needsValue, operatorLabel } from "./constants";
import { PlusPopover, inputClass } from "./popover";
import type { TPlusColumn, TPlusFilter, TPlusPerson, TPlusSort, TPlusValue } from "./service";
import { plusPageDbService } from "./service";
import type { TPlusDatabaseApi } from "./use-database";

const chip =
  "flex items-center gap-1 rounded-sm px-1.5 py-1 text-caption-md-medium text-secondary hover:bg-layer-transparent-hover";

function SortPanel(props: { api: TPlusDatabaseApi; onClose: () => void }) {
  const { api, onClose } = props;
  const columns = api.data?.columns ?? [];
  const sorts = api.view.sorts.filter((s) => columns.some((c) => c.id === s.column));
  const set = (next: TPlusSort[]) => api.setView({ sorts: next });
  return (
    <PlusPopover onClose={onClose} className="w-96">
      <div className="flex flex-col gap-1.5">
        {sorts.length === 0 && <p className="text-caption-md-regular text-tertiary">Ordre d&apos;ajout des lignes.</p>}
        {sorts.map((sort, index) => (
          // oxlint-disable-next-line react/no-array-index-key -- un tri n'a pas d'identifiant ; la liste est courte et éditée sur place
          <div key={`${sort.column}-${index}`} className="flex items-center gap-1.5">
            <select
              aria-label="Colonne"
              className={inputClass}
              value={sort.column}
              onChange={(e) => set(sorts.map((s, i) => (i === index ? { ...s, column: e.target.value } : s)))}
            >
              {columns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Sens"
              className={cn(inputClass, "w-36")}
              value={sort.direction}
              onChange={(e) =>
                set(sorts.map((s, i) => (i === index ? { ...s, direction: e.target.value as "asc" | "desc" } : s)))
              }
            >
              <option value="asc">Croissant</option>
              <option value="desc">Décroissant</option>
            </select>
            <button
              type="button"
              aria-label="Retirer le tri"
              className="rounded-sm p-1 text-tertiary hover:text-danger-primary"
              onClick={() => set(sorts.filter((_, i) => i !== index))}
            >
              <DeleteOutline className="size-3.5" />
            </button>
          </div>
        ))}
        {sorts.length < 5 && columns.length > 0 && (
          <button
            type="button"
            className="self-start text-caption-md-regular text-secondary hover:underline"
            onClick={() => {
              const free = columns.find((c) => !sorts.some((s) => s.column === c.id)) ?? columns[0];
              set([...sorts, { column: free.id, direction: "asc" }]);
            }}
          >
            + Ajouter un tri
          </button>
        )}
      </div>
    </PlusPopover>
  );
}

function FilterValue(props: {
  column: TPlusColumn;
  filter: TPlusFilter;
  people: TPlusPerson[];
  onChange: (value: TPlusValue) => void;
}) {
  const { column, filter, people, onChange } = props;
  const value = filter.value ?? "";
  if (column.type === "select" || column.type === "multi_select") {
    return (
      <select
        aria-label="Valeur"
        className={inputClass}
        value={String(value)}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">—</option>
        {column.options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
    );
  }
  if (column.type === "person") {
    return <PersonFilterValue value={String(value)} people={people} onChange={onChange} />;
  }
  return (
    <input
      aria-label="Valeur"
      className={inputClass}
      type={column.type === "date" ? "date" : column.type === "number" ? "number" : "text"}
      defaultValue={String(value)}
      onBlur={(e) => onChange(e.target.value)}
      onKeyDown={(e) => e.key === "Enter" && onChange((e.target as HTMLInputElement).value)}
    />
  );
}

function PersonFilterValue(props: { value: string; people: TPlusPerson[]; onChange: (value: TPlusValue) => void }) {
  return (
    <select
      aria-label="Personne"
      className={inputClass}
      value={props.value}
      onChange={(e) => props.onChange(e.target.value)}
    >
      <option value="">—</option>
      <option value="me">Moi</option>
      {props.people.map((p) => (
        <option key={p.id} value={p.id}>
          {p.display_name}
        </option>
      ))}
    </select>
  );
}

function FilterPanel(props: { api: TPlusDatabaseApi; onClose: () => void }) {
  const { api, onClose } = props;
  const columns = api.data?.columns ?? [];
  const people = Object.values(api.data?.people ?? {});
  const filters = api.view.filters.filter((f) => columns.some((c) => c.id === f.column));
  const set = (next: TPlusFilter[]) => api.setView({ filters: next });
  const patch = (index: number, change: Partial<TPlusFilter>) =>
    set(filters.map((f, i) => (i === index ? { ...f, ...change } : f)));
  return (
    <PlusPopover onClose={onClose} className="w-[30rem]">
      <div className="flex flex-col gap-1.5">
        {filters.length === 0 && (
          <p className="text-caption-md-regular text-tertiary">Toutes les lignes sont affichées.</p>
        )}
        {filters.map((filter, index) => {
          const column = columns.find((c) => c.id === filter.column) ?? columns[0];
          return (
            // oxlint-disable-next-line react/no-array-index-key -- un filtre n'a pas d'identifiant ; la liste est courte et éditée sur place
            <div key={`${filter.column}-${index}`} className="flex items-center gap-1.5">
              <select
                aria-label="Colonne"
                className={cn(inputClass, "w-36 shrink-0")}
                value={filter.column}
                onChange={(e) => {
                  const next = columns.find((c) => c.id === e.target.value);
                  if (next) patch(index, { column: next.id, operator: OPERATORS[next.type][0], value: null });
                }}
              >
                {columns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <select
                aria-label="Condition"
                className={cn(inputClass, "w-40 shrink-0")}
                value={filter.operator}
                onChange={(e) => patch(index, { operator: e.target.value })}
              >
                {OPERATORS[column.type].map((op) => (
                  <option key={op} value={op}>
                    {operatorLabel(column, op)}
                  </option>
                ))}
              </select>
              {needsValue(filter.operator) ? (
                <FilterValue
                  column={column}
                  filter={filter}
                  people={people}
                  onChange={(value) => patch(index, { value })}
                />
              ) : (
                <span className="flex-1" />
              )}
              <button
                type="button"
                aria-label="Retirer le filtre"
                className="shrink-0 rounded-sm p-1 text-tertiary hover:text-danger-primary"
                onClick={() => set(filters.filter((_, i) => i !== index))}
              >
                <DeleteOutline className="size-3.5" />
              </button>
            </div>
          );
        })}
        {filters.length < 10 && columns.length > 0 && (
          <button
            type="button"
            className="self-start text-caption-md-regular text-secondary hover:underline"
            onClick={() =>
              set([...filters, { column: columns[0].id, operator: OPERATORS[columns[0].type][0], value: null }])
            }
          >
            + Ajouter un filtre
          </button>
        )}
        <p className="text-caption-sm-regular text-tertiary">
          Toutes les conditions doivent être remplies.
          {!api.canEdit && " Tri et filtres ne sont gardés que dans cet onglet."}
        </p>
      </div>
    </PlusPopover>
  );
}

type Props = { api: TPlusDatabaseApi; workspaceSlug: string; onDeleted: () => void };

export function PlusDatabaseToolbar(props: Props) {
  const { api, workspaceSlug, onDeleted } = props;
  const data = api.data;
  const [panel, setPanel] = useState<"sort" | "filter" | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  if (!data) return null;
  const layout = api.view.layout;
  const activeFilters = api.view.filters.length;
  const activeSorts = api.view.sorts.length;

  const importFile = async (file: File | undefined) => {
    if (!file) return;
    const result = await api.importCsv(await file.text());
    if (result) {
      const columns = result.created_columns.length
        ? ` ; nouvelles colonnes : ${result.created_columns.join(", ")}`
        : "";
      setToast({ type: "success", title: `${result.created_rows} ligne(s) importée(s)${columns}` });
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {api.canEdit ? (
          <input
            key={data.name}
            aria-label="Nom de la base"
            className="min-w-0 flex-1 rounded-sm bg-transparent px-1 text-h6-medium text-primary outline-none hover:bg-layer-transparent-hover focus:bg-layer-transparent-hover"
            defaultValue={data.name}
            onBlur={(e) =>
              e.target.value.trim() && e.target.value !== data.name && void api.rename(e.target.value.trim())
            }
            onKeyDown={(e) => {
              e.stopPropagation();
              if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            }}
          />
        ) : (
          <h4 className="min-w-0 flex-1 truncate px-1 text-h6-medium text-primary">{data.name}</h4>
        )}
        <div className="flex items-center rounded-md border border-subtle p-0.5" role="group" aria-label="Disposition">
          {(
            [
              ["table", "Tableau", TableLayoutOutline],
              ["board", "Colonnes", BoardLayoutOutline],
            ] as const
          ).map(([key, label, Icon]) => (
            <button
              key={key}
              type="button"
              aria-pressed={layout === key}
              disabled={!api.canEdit && layout !== key}
              className={cn(chip, { "bg-layer-transparent-selected text-primary": layout === key })}
              onClick={() => api.canEdit && api.setView({ layout: key })}
            >
              <Icon className="size-3.5" />
              {label}
            </button>
          ))}
        </div>
        <div className="relative">
          <button
            type="button"
            className={cn(chip, { "text-accent-primary": activeSorts })}
            onClick={() => setPanel("sort")}
          >
            <SortAscendingOutline className="size-3.5" />
            Trier{activeSorts ? ` (${activeSorts})` : ""}
          </button>
          {panel === "sort" && <SortPanel api={api} onClose={() => setPanel(null)} />}
        </div>
        <div className="relative">
          <button
            type="button"
            className={cn(chip, { "text-accent-primary": activeFilters })}
            onClick={() => setPanel("filter")}
          >
            <FilterOutline className="size-3.5" />
            Filtrer{activeFilters ? ` (${activeFilters})` : ""}
          </button>
          {panel === "filter" && <FilterPanel api={api} onClose={() => setPanel(null)} />}
        </div>
        <Menu>
          <MenuTrigger
            render={
              <button type="button" aria-label="Plus d'actions" className={chip}>
                <MoreHorizontalOutline className="size-3.5" />
              </button>
            }
          />
          <MenuContent>
            <MenuItem
              label="Exporter en CSV"
              description="Lignes affichées, séparateur « ; »"
              render={
                <a
                  href={plusPageDbService.exportUrl(workspaceSlug, data.id)}
                  download
                  aria-label="Exporter en CSV"
                  title="Exporter en CSV"
                />
              }
            />
            {api.canEdit && <MenuItem label="Importer un CSV…" onClick={() => fileRef.current?.click()} />}
            {api.canEdit && <MenuSeparator />}
            {api.canEdit && (
              <MenuItem variant="danger" label="Supprimer la base" onClick={() => setConfirmDelete(true)} />
            )}
          </MenuContent>
        </Menu>
        <input
          ref={fileRef}
          type="file"
          accept=".csv,text/csv"
          className="hidden"
          aria-label="Fichier CSV à importer"
          onChange={(e) => {
            void importFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>
      {confirmDelete && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-danger-strong bg-layer-1 px-3 py-2 text-body-xs-regular text-primary">
          <span className="flex-1">
            Supprimer la base « {data.name} » et ses {data.row_count} ligne(s) ? Cette action est définitive.
          </span>
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label="Annuler"
            onClick={() => setConfirmDelete(false)}
          />
          <Button
            variant="danger"
            size="sm"
            stretch="auto"
            label="Supprimer"
            onClick={async () => {
              try {
                await plusPageDbService.deleteDatabase(workspaceSlug, data.id);
                onDeleted();
              } catch (error) {
                setToast({ type: "error", title: "Base non supprimée", message: (error as Error).message });
              }
            }}
          />
        </div>
      )}
    </div>
  );
}
