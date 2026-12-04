/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.7 : la recherche de Plane (Ctrl+K, « Power K ») cherche aussi dans le contenu des
 * pages, et trouve les pages du wiki (la recherche de Plane ne lit que le titre des pages de projet).
 *
 * Branché dans components/power-k/ui/modal/search-menu.tsx (appel), search-results-map.tsx
 * (affichage de l'extrait sous le nom de la page) et search-results.tsx (filtre de la palette).
 */

import type { IWorkspacePageSearchResult, IWorkspaceSearchResults } from "@plane/types";
import type { WorkspaceService } from "@/services/workspace.service";
import { PlusHighlight } from "./highlight";
import type { TPlusHighlightPart } from "./service";
import { plusPageSearchService } from "./service";

type TPlusPowerKPage = IWorkspacePageSearchResult & {
  plus_headline_parts?: TPlusHighlightPart[];
  /** La recherche saisie : ajoutée à la valeur de l'élément pour le filtre de la palette (search-results.tsx). */
  plus_search?: string;
};

type TSearchParams = Parameters<WorkspaceService["searchWorkspace"]>[1];

/** Recherche de Plane, dont les pages sont remplacées par la recherche plein texte (mêmes droits). */
export const plusSearchWorkspace = async (
  service: WorkspaceService,
  workspaceSlug: string,
  params: TSearchParams
): Promise<IWorkspaceSearchResults> => {
  const projectOnly = !params.workspace_search && !!params.project_id;
  const [plane, plus] = await Promise.all([
    service.searchWorkspace(workspaceSlug, params),
    plusPageSearchService
      .search(workspaceSlug, {
        q: params.search,
        limit: 10,
        ...(projectOnly ? { project_id: params.project_id } : {}),
      })
      .catch(() => null),
  ]);
  if (!plus) return plane;
  const found = new Set(plus.results.map((hit) => hit.id));
  const pages: TPlusPowerKPage[] = [
    ...plus.results.map((hit) => ({
      id: hit.id,
      name: hit.name,
      workspace__slug: hit.workspace__slug,
      project_ids: hit.project_ids,
      project__identifiers: hit.project__identifiers,
      plus_headline_parts: hit.headline_parts,
      plus_search: params.search,
    })),
    ...(plane.results.page ?? []).filter((page) => !found.has(page.id)),
  ];
  return { ...plane, results: { ...plane.results, page: pages } };
};

/** Nom de la page dans la palette, avec l'extrait trouvé dans son contenu. */
export function PlusPowerKPageName(props: { page: TPlusPowerKPage }) {
  const { page } = props;
  const parts = page.plus_headline_parts ?? [];
  return (
    <span className="flex min-w-0 flex-col">
      <span className="flex min-w-0 items-center gap-1">
        <span className="shrink-0 text-caption-sm-regular text-tertiary">
          {page.project__identifiers?.[0] ?? (page.project_ids?.length ? "" : "Wiki")}
        </span>
        <span className="truncate">{page.name}</span>
      </span>
      {parts.some((part) => part.match) && (
        <PlusHighlight parts={parts} className="truncate text-caption-sm-regular text-tertiary" />
      )}
    </span>
  );
}
