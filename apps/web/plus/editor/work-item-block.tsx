/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.5 : bloc « tâche » d'une page.
 *
 * Bloc vide (inséré par la commande « / Tâche ») : recherche par identifiant (PRJ-12) ou par titre.
 * Bloc rempli : état, priorité et responsables de la tâche, relus toutes les 30 secondes et au retour
 * sur l'onglet. Une tâche que la personne ne peut pas lire s'affiche comme inaccessible.
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Avatar } from "@makeplane/propel/components/avatar";
import { PriorityIcon, StateGroupIcon } from "@plane/blocks/icons";
import type { TPlusNodeViewProps, TPlusWorkItemAttributes } from "@plane/editor";
import type { TStateGroups } from "@plane/types";
import { cn, getFileURL } from "@plane/utils";
import type { TPlusWorkItemSummary } from "./service";
import { plusEditorService } from "./service";

export const PRIORITY_LABELS: Record<TPlusWorkItemSummary["priority"], string> = {
  urgent: "Urgent",
  high: "Élevé",
  medium: "Moyen",
  low: "Faible",
  none: "Aucun",
};

const REFRESH_MS = 30_000;

function WorkItemSearch(props: { workspaceSlug: string; onPick: (item: TPlusWorkItemSummary) => void }) {
  const { workspaceSlug, onPick } = props;
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const { data, isLoading } = useSWR(`PLUS_WORK_ITEM_SEARCH_${workspaceSlug}_${debounced}`, () =>
    plusEditorService.searchWorkItems(workspaceSlug, debounced)
  );

  return (
    <div className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-1 p-3" contentEditable={false}>
      <input
        // oxlint-disable-next-line jsx-a11y/no-autofocus -- le bloc vient d'être inséré pour choisir une tâche
        autoFocus
        className="w-full rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular outline-none focus:border-accent-strong"
        placeholder="Rechercher une tâche : identifiant (PRJ-12) ou mot du titre"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onKeyDown={(event) => event.stopPropagation()}
      />
      <ul className="flex max-h-60 flex-col overflow-y-auto">
        {isLoading && <li className="px-2 py-1 text-body-xs-regular text-tertiary">Recherche…</li>}
        {!isLoading && data?.length === 0 && (
          <li className="px-2 py-1 text-body-xs-regular text-tertiary">Aucune tâche trouvée.</li>
        )}
        {data?.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left hover:bg-layer-transparent-hover"
              onClick={() => onPick(item)}
            >
              {item.state && <StateGroupIcon stateGroup={item.state.group as TStateGroups} color={item.state.color} />}
              <span className="shrink-0 text-caption-md-medium text-tertiary">{item.identifier}</span>
              <span className="truncate text-body-sm-regular text-primary">{item.name}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function WorkItemCard(props: { item: TPlusWorkItemSummary }) {
  const { item } = props;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <Link href={item.url} className="flex min-w-0 items-center gap-2 hover:underline">
        <span className="shrink-0 text-caption-md-medium text-tertiary">{item.identifier}</span>
        <span className={cn("truncate text-body-sm-medium text-primary", { "line-through": item.archived })}>
          {item.name}
        </span>
      </Link>
      <span className="ml-auto flex items-center gap-3">
        {item.state && (
          <span className="flex items-center gap-1 text-caption-md-regular text-secondary">
            <StateGroupIcon stateGroup={item.state.group as TStateGroups} color={item.state.color} />
            {item.state.name}
          </span>
        )}
        <span className="flex items-center gap-1 text-caption-md-regular text-secondary">
          <PriorityIcon priority={item.priority} />
          {PRIORITY_LABELS[item.priority]}
        </span>
        <span className="flex items-center gap-1" aria-label="Responsables">
          {item.assignees.length === 0 && <span className="text-caption-md-regular text-tertiary">Non assignée</span>}
          {item.assignees.map((user) => (
            <span key={user.id} title={user.display_name}>
              <Avatar
                alt={user.display_name}
                fallback={user.display_name?.[0]?.toUpperCase()}
                size="sm"
                src={getFileURL(user.avatar_url ?? "")}
              />
            </span>
          ))}
        </span>
      </span>
    </div>
  );
}

export function PlusWorkItemBlock(props: TPlusNodeViewProps<TPlusWorkItemAttributes>) {
  const { attrs, editable, selected, updateAttributes, deleteNode } = props;
  const { workspaceSlug: slugParam } = useParams();
  const workspaceSlug = attrs.workspace_identifier || slugParam?.toString() || "";
  const issueId = attrs.entity_identifier;

  const { data, error } = useSWR(
    issueId ? `PLUS_WORK_ITEM_SUMMARY_${issueId}` : null,
    () => plusEditorService.workItemSummary(workspaceSlug, issueId ?? ""),
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true }
  );

  if (!issueId) {
    if (!editable) return null;
    return (
      <div className="my-2">
        <WorkItemSearch
          workspaceSlug={workspaceSlug}
          onPick={(item) =>
            updateAttributes({
              entity_identifier: item.id,
              project_identifier: item.project_id,
              workspace_identifier: item.workspace_slug,
              entity_name: "issue",
            })
          }
        />
        <button
          type="button"
          className="mt-1 text-caption-md-regular text-tertiary hover:underline"
          onClick={deleteNode}
        >
          Annuler
        </button>
      </div>
    );
  }

  return (
    <div
      contentEditable={false}
      className={cn("my-2 rounded-md border border-subtle bg-layer-1 px-3 py-2", {
        "border-accent-strong": selected,
      })}
    >
      {data ? (
        <WorkItemCard item={data} />
      ) : error ? (
        <span className="text-body-xs-regular text-tertiary">
          Tâche inaccessible : elle a été supprimée, ou vous n&apos;êtes pas membre de son projet.
        </span>
      ) : (
        <span className="text-body-xs-regular text-tertiary">Chargement de la tâche…</span>
      )}
    </div>
  );
}
