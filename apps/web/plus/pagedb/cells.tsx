/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : cellules d'une base (affichage et édition en ligne, selon le type de colonne).
 */

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import useSWR from "swr";
import { Avatar } from "@makeplane/propel/components/avatar";
import { StateGroupIcon } from "@plane/blocks/icons";
import type { TStateGroups } from "@plane/types";
import { cn, getFileURL } from "@plane/utils";
import { OPTION_COLORS, formatDate, formatNumber } from "./constants";
import { PlusPopover, inputClass } from "./popover";
import type { TPlusColumn, TPlusDatabase, TPlusOption, TPlusPerson, TPlusValue } from "./service";
import { plusPageDbService } from "./service";
import type { TPlusDatabaseApi } from "./use-database";

const stop = (event: { stopPropagation: () => void }) => event.stopPropagation();

export function OptionPill(props: { option: TPlusOption }) {
  const { option } = props;
  return (
    <span
      className="inline-flex max-w-full items-center truncate rounded-sm px-1.5 py-0.5 text-caption-md-medium"
      style={{ backgroundColor: `${option.color}26`, color: option.color }}
    >
      {option.label}
    </span>
  );
}

export function PersonChip(props: { person?: TPlusPerson }) {
  const { person } = props;
  if (!person) return <span className="text-caption-md-regular text-tertiary">Personne inconnue</span>;
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5">
      <Avatar
        alt={person.display_name}
        fallback={person.display_name?.[0]?.toUpperCase()}
        size="sm"
        src={getFileURL(person.avatar_url ?? "")}
      />
      <span className="truncate text-body-xs-regular text-primary">{person.display_name}</span>
    </span>
  );
}

/** Affichage seul d'une valeur (cellule, carte du tableau en colonnes). */
export function CellValue(props: { column: TPlusColumn; value: TPlusValue; data: TPlusDatabase }): ReactNode {
  const { column, value, data } = props;
  if (value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0))
    return null;
  switch (column.type) {
    case "number":
      return <span className="tabular-nums">{formatNumber(Number(value))}</span>;
    case "date":
      return <span className="tabular-nums">{formatDate(String(value))}</span>;
    case "checkbox":
      return value ? "Oui" : "Non";
    case "select": {
      const option = column.options.find((o) => o.id === value);
      return option ? <OptionPill option={option} /> : null;
    }
    case "multi_select": {
      const ids = value as string[];
      return (
        <span className="flex flex-wrap gap-1">
          {column.options
            .filter((o) => ids.includes(o.id))
            .map((o) => (
              <OptionPill key={o.id} option={o} />
            ))}
        </span>
      );
    }
    case "person":
      return <PersonChip person={data.people[String(value)]} />;
    case "work_item": {
      const item = data.work_items[String(value)];
      if (!item) return <span className="text-caption-md-regular text-tertiary">Tâche inaccessible</span>;
      return (
        <Link href={item.url ?? "#"} className="flex min-w-0 items-center gap-1.5 hover:underline" onClick={stop}>
          {item.state && <StateGroupIcon stateGroup={item.state.group as TStateGroups} color={item.state.color} />}
          <span className="shrink-0 text-caption-md-medium text-tertiary">{item.identifier}</span>
          <span className="truncate">{item.name}</span>
        </Link>
      );
    }
    case "url":
      return (
        <a
          href={String(value)}
          target="_blank"
          rel="noopener noreferrer"
          className="truncate text-accent-primary hover:underline"
          onClick={stop}
        >
          {String(value).replace(/^https?:\/\//, "")}
        </a>
      );
    default:
      return <span className="break-words whitespace-pre-wrap">{String(value)}</span>;
  }
}

/** Saisie libre (texte, nombre, URL) : Entrée ou clic dehors enregistre, Échap annule. */
function TextInput(props: { initial: string; type: string; onSave: (value: string) => void; onCancel: () => void }) {
  const { initial, type, onSave, onCancel } = props;
  const [text, setText] = useState(initial);
  return (
    <input
      // oxlint-disable-next-line jsx-a11y/no-autofocus -- on vient de cliquer sur la cellule pour la modifier
      autoFocus
      type={type}
      step="any"
      className={cn(inputClass, "absolute inset-0 z-10 h-full rounded-none")}
      value={text}
      onChange={(event) => setText(event.target.value)}
      onBlur={() => onSave(text)}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Enter") onSave(text);
        if (event.key === "Escape") onCancel();
      }}
    />
  );
}

function ChoicePicker(props: {
  column: TPlusColumn;
  value: TPlusValue;
  api: TPlusDatabaseApi;
  onChange: (value: TPlusValue) => void;
}) {
  const { column, value, api, onChange } = props;
  const [search, setSearch] = useState("");
  const multi = column.type === "multi_select";
  const selected = multi ? ((value as string[]) ?? []) : value ? [String(value)] : [];
  const shown = column.options.filter((o) => o.label.toLowerCase().includes(search.trim().toLowerCase()));
  const exists = column.options.some((o) => o.label.toLowerCase() === search.trim().toLowerCase());

  const toggle = (id: string) => {
    if (!multi) return onChange(selected.includes(id) ? null : id);
    onChange(selected.includes(id) ? selected.filter((s) => s !== id) : [...selected, id]);
  };

  const create = async () => {
    const label = search.trim();
    const color = OPTION_COLORS[column.options.length % OPTION_COLORS.length];
    const updated = await api.updateColumn(column.id, { options: [...column.options, { label, color }] });
    const option = updated?.options.find((o) => o.label === label);
    setSearch("");
    if (option) onChange(multi ? [...selected, option.id] : option.id);
  };

  return (
    <div className="flex flex-col gap-1">
      <input
        // oxlint-disable-next-line jsx-a11y/no-autofocus -- choix ouvert par un clic
        autoFocus
        className={inputClass}
        placeholder="Chercher ou créer un choix"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && search.trim() && !exists) void create();
        }}
      />
      <ul className="flex max-h-56 flex-col overflow-y-auto">
        {shown.map((option) => (
          <li key={option.id}>
            <button
              type="button"
              className="flex w-full items-center gap-2 rounded-sm px-1.5 py-1 text-left hover:bg-layer-transparent-hover"
              onClick={() => toggle(option.id)}
            >
              {multi && <input type="checkbox" readOnly checked={selected.includes(option.id)} tabIndex={-1} />}
              <OptionPill option={option} />
              {!multi && selected.includes(option.id) && (
                <span className="ml-auto text-caption-sm-regular text-tertiary">choisi</span>
              )}
            </button>
          </li>
        ))}
        {search.trim() && !exists && (
          <li>
            <button
              type="button"
              className="w-full rounded-sm px-1.5 py-1 text-left text-body-xs-regular text-secondary hover:bg-layer-transparent-hover"
              onClick={() => void create()}
            >
              Créer « {search.trim()} »
            </button>
          </li>
        )}
      </ul>
      {selected.length > 0 && (
        <button
          type="button"
          className="self-start text-caption-md-regular text-tertiary hover:underline"
          onClick={() => onChange(null)}
        >
          Vider
        </button>
      )}
    </div>
  );
}

function SearchPicker<T extends { id: string }>(props: {
  placeholder: string;
  fetcher: (search: string) => Promise<T[]>;
  cacheKey: string;
  render: (item: T) => ReactNode;
  onPick: (item: T | null) => void;
}) {
  const { placeholder, fetcher, cacheKey, render, onPick } = props;
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const { data, isLoading } = useSWR(`${cacheKey}_${debounced}`, () => fetcher(debounced));
  return (
    <div className="flex flex-col gap-1">
      <input
        // oxlint-disable-next-line jsx-a11y/no-autofocus -- choix ouvert par un clic
        autoFocus
        className={inputClass}
        placeholder={placeholder}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      <ul className="flex max-h-56 flex-col overflow-y-auto">
        {isLoading && <li className="px-1.5 py-1 text-caption-md-regular text-tertiary">Recherche…</li>}
        {!isLoading && data?.length === 0 && (
          <li className="px-1.5 py-1 text-caption-md-regular text-tertiary">Aucun résultat.</li>
        )}
        {data?.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className="flex w-full items-center gap-2 rounded-sm px-1.5 py-1 text-left text-body-xs-regular hover:bg-layer-transparent-hover"
              onClick={() => onPick(item)}
            >
              {render(item)}
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="self-start text-caption-md-regular text-tertiary hover:underline"
        onClick={() => onPick(null)}
      >
        Vider
      </button>
    </div>
  );
}

type CellProps = {
  column: TPlusColumn;
  rowId: string;
  value: TPlusValue;
  api: TPlusDatabaseApi;
  workspaceSlug: string;
  className?: string;
};

/** Une cellule modifiable (si l'on peut modifier la base) : clic pour éditer. */
export function PlusCell(props: CellProps) {
  const { column, rowId, value, api, workspaceSlug, className } = props;
  const data = api.data;
  const [editing, setEditing] = useState(false);
  if (!data) return null;
  const editable = api.canEdit;
  const save = (next: TPlusValue) => {
    setEditing(false);
    if (JSON.stringify(next ?? null) !== JSON.stringify(value ?? null)) api.setCell(rowId, column.id, next);
  };
  const close = () => setEditing(false);

  if (column.type === "checkbox") {
    return (
      <div className={cn("flex h-full items-center px-2", className)}>
        <input
          type="checkbox"
          aria-label={column.name}
          checked={value === true}
          disabled={!editable}
          onChange={(event) => save(event.target.checked)}
        />
      </div>
    );
  }

  let editor: ReactNode = null;
  if (editing) {
    if (column.type === "text" || column.type === "number" || column.type === "url") {
      const initial = value === null || value === undefined ? "" : String(value);
      editor = (
        <TextInput
          initial={initial}
          type={column.type === "number" ? "number" : "text"}
          onCancel={close}
          onSave={(text) => save(text.trim() === "" ? null : column.type === "number" ? Number(text) : text)}
        />
      );
    } else if (column.type === "date") {
      editor = (
        <input
          // oxlint-disable-next-line jsx-a11y/no-autofocus -- on vient de cliquer sur la cellule pour la modifier
          autoFocus
          type="date"
          className={cn(inputClass, "absolute inset-0 z-10 h-full rounded-none")}
          defaultValue={value ? String(value) : ""}
          onBlur={(event) => save(event.target.value || null)}
          onKeyDown={(event) => {
            event.stopPropagation();
            if (event.key === "Enter") save((event.target as HTMLInputElement).value || null);
            if (event.key === "Escape") close();
          }}
        />
      );
    } else {
      let content: ReactNode;
      if (column.type === "select" || column.type === "multi_select") {
        content = (
          <ChoicePicker
            column={column}
            value={value}
            api={api}
            onChange={(next) => (column.type === "select" ? save(next) : api.setCell(rowId, column.id, next))}
          />
        );
      } else if (column.type === "person") {
        content = (
          <SearchPicker
            placeholder="Chercher un membre de l'espace"
            cacheKey={`PLUS_PAGEDB_PEOPLE_${data.id}`}
            fetcher={(search) => plusPageDbService.people(workspaceSlug, data.id, search)}
            render={(person) => <PersonChip person={person} />}
            onPick={(person) => save(person?.id ?? null)}
          />
        );
      } else {
        content = (
          <SearchPicker
            placeholder="Chercher une tâche : PRJ-12 ou mot du titre"
            cacheKey={`PLUS_PAGEDB_ITEMS_${data.id}`}
            fetcher={(search) => plusPageDbService.workItems(workspaceSlug, data.id, search)}
            render={(item) => (
              <>
                <span className="shrink-0 text-caption-md-medium text-tertiary">{item.identifier}</span>
                <span className="truncate">{item.name}</span>
              </>
            )}
            onPick={(item) => save(item?.id ?? null)}
          />
        );
      }
      editor = (
        <PlusPopover onClose={close} className="w-72">
          {content}
        </PlusPopover>
      );
    }
  }

  return (
    <div className={cn("relative h-full", className)}>
      {/* oxlint-disable-next-line jsx-a11y/no-static-element-interactions -- rôle « button » quand la cellule est modifiable ; elle peut contenir un lien */}
      <div
        role={editable ? "button" : undefined}
        tabIndex={editable ? 0 : undefined}
        className={cn("flex h-full min-h-8 items-center overflow-hidden px-2 py-1 text-body-xs-regular text-primary", {
          "cursor-pointer hover:bg-layer-transparent-hover": editable,
          "justify-end": column.type === "number",
        })}
        onClick={() => editable && setEditing(true)}
        onKeyDown={(event) => {
          event.stopPropagation();
          if (editable && event.key === "Enter") setEditing(true);
        }}
      >
        <CellValue column={column} value={value} data={data} />
      </div>
      {editor}
    </div>
  );
}
