/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.7 : recherche dans le contenu des pages (/<espace>/wiki/search?q=…).
 *
 * Pages du wiki et pages des projets dont on est membre, selon les droits de lecture (pages
 * privées, collections privées, partages). Classement par pertinence (titre avant contenu),
 * extrait avec les mots trouvés surlignés. Insensible aux accents ; « proc » trouve « procédure ».
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { PagesOutline, SearchOutline } from "@makeplane/propel/icons";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { cn } from "@plane/utils";
import { PageHead } from "@/components/core/page-title";
import { useProject } from "@/hooks/store/use-project";
import { useWorkspace } from "@/hooks/store/use-workspace";
import useDebounce from "@/hooks/use-debounce";
import { formatAgo, plural } from "./format";
import { PlusHighlight } from "./highlight";
import type { TPlusSearchScope } from "./service";
import { plusPageHref, plusPageSearchService } from "./service";

const SCOPES: { key: TPlusSearchScope; label: string }[] = [
  { key: "all", label: "Tout" },
  { key: "wiki", label: "Wiki" },
  { key: "projects", label: "Projets" },
];

export const PlusPageSearch = observer(function PlusPageSearch() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const searchParams = useSearchParams();
  const { currentWorkspace } = useWorkspace();
  const { joinedProjectIds, getProjectById } = useProject();
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [scope, setScope] = useState<TPlusSearchScope>("all");
  const [projectId, setProjectId] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [limit, setLimit] = useState(20);
  const debounced = useDebounce(query.trim(), 300);

  // Une nouvelle recherche repart des 20 premiers résultats.
  useEffect(() => setLimit(20), [debounced, scope, projectId, includeArchived]);
  // Un lien vers /wiki/search?q=… (barre latérale du wiki) remplace la recherche en cours.
  const urlQuery = searchParams.get("q") ?? "";
  useEffect(() => setQuery(urlQuery), [urlQuery]);

  const { data, error, isLoading } = useSWR(
    slug && debounced ? ["PLUS_PAGE_SEARCH", slug, debounced, scope, projectId, includeArchived, limit] : null,
    () =>
      plusPageSearchService.search(slug, {
        q: debounced,
        scope: projectId ? "all" : scope,
        ...(projectId ? { project_id: projectId } : {}),
        include_archived: includeArchived,
        limit,
      }),
    { keepPreviousData: true }
  );

  return (
    <div className="h-full overflow-y-auto">
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Rechercher dans les pages` : undefined} />
      <div className="mx-auto flex max-w-4xl flex-col gap-5 px-6 py-8">
        <header className="flex flex-col gap-1">
          <h1 className="text-h4-semibold text-primary">Rechercher dans les pages</h1>
          <p className="text-body-sm-regular text-secondary">
            Titre et contenu des pages du wiki et de vos projets, sans tenir compte des accents ni des majuscules.
          </p>
        </header>

        <div className="flex flex-col gap-3">
          <label className="flex items-center gap-2 rounded-md border border-strong bg-layer-1 px-3 py-2 focus-within:border-accent-strong">
            <SearchOutline className="size-4 shrink-0 text-tertiary" />
            <input
              // oxlint-disable-next-line jsx-a11y/no-autofocus — la page ne sert qu'à chercher
              autoFocus
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Rechercher un mot, une expression…"
              aria-label="Rechercher dans les pages"
              className="w-full bg-transparent text-body-sm-regular text-primary outline-none placeholder:text-placeholder"
            />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex gap-1" role="group" aria-label="Où chercher">
              {SCOPES.map((option) => (
                <button
                  key={option.key}
                  type="button"
                  aria-pressed={!projectId && scope === option.key}
                  onClick={() => {
                    setScope(option.key);
                    setProjectId("");
                  }}
                  className={cn(
                    "rounded-md px-2.5 py-1 text-body-xs-medium text-secondary hover:bg-layer-transparent-hover",
                    { "bg-layer-transparent-active text-primary": !projectId && scope === option.key }
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <select
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              aria-label="Projet"
              className="rounded-md border border-subtle bg-layer-1 px-2 py-1 text-body-xs-regular text-secondary"
            >
              <option value="">Tous les projets</option>
              {joinedProjectIds.map((id) => (
                <option key={id} value={id}>
                  {getProjectById(id)?.name}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-1.5 text-body-xs-regular text-secondary">
              <input type="checkbox" checked={includeArchived} onChange={(e) => setIncludeArchived(e.target.checked)} />
              Inclure les pages archivées
            </label>
          </div>
        </div>

        {!debounced ? (
          <p className="text-body-sm-regular text-tertiary">
            Saisissez un ou plusieurs mots : toutes les pages qui les contiennent s&apos;affichent, les plus pertinentes
            en premier.
          </p>
        ) : error ? (
          <p className="text-body-sm-regular text-danger-primary">{(error as Error).message}</p>
        ) : !data && isLoading ? (
          <Loader className="flex flex-col gap-3">
            <Loader.Item height="72px" />
            <Loader.Item height="72px" />
            <Loader.Item height="72px" />
          </Loader>
        ) : data && data.count === 0 ? (
          <p className="text-body-sm-regular text-tertiary">Aucune page ne contient « {debounced} ».</p>
        ) : data ? (
          <section className="flex flex-col gap-3" aria-live="polite">
            <p className="text-body-xs-medium text-tertiary">{plural(data.count, "page trouvée", "pages trouvées")}</p>
            <ul className="flex flex-col gap-2">
              {data.results.map((hit) => (
                <li key={hit.id}>
                  <Link
                    href={plusPageHref(slug, hit)}
                    className="flex flex-col gap-1 rounded-md border border-subtle bg-layer-1 px-4 py-3 hover:bg-layer-1-hover"
                  >
                    <span className="flex items-center gap-2">
                      <PagesOutline className="size-4 shrink-0 text-tertiary" />
                      <PlusHighlight parts={hit.name_parts} className="truncate text-body-sm-semibold text-primary" />
                      <span className="ml-auto shrink-0 rounded-sm bg-layer-3 px-1.5 py-0.5 text-caption-sm-medium text-secondary">
                        {hit.is_wiki ? "Wiki" : (hit.project_identifier ?? "Projet")}
                      </span>
                      {hit.archived_at && (
                        <span className="shrink-0 rounded-sm bg-layer-3 px-1.5 py-0.5 text-caption-sm-medium text-tertiary">
                          Archivée
                        </span>
                      )}
                    </span>
                    {hit.headline_parts.length > 0 && (
                      <PlusHighlight
                        parts={hit.headline_parts}
                        className="line-clamp-2 text-body-xs-regular text-secondary"
                      />
                    )}
                    <span className="text-caption-sm-regular text-tertiary">Modifiée {formatAgo(hit.updated_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
            {data.results.length < data.count && limit < 50 && (
              <Button
                stretch="auto"
                variant="secondary"
                size="sm"
                label="Plus de résultats"
                onClick={() => setLimit(50)}
              />
            )}
            {data.results.length < data.count && limit >= 50 && (
              <p className="text-caption-md-regular text-tertiary">
                Les 50 premières pages sont affichées : précisez la recherche pour trouver les autres.
              </p>
            )}
          </section>
        ) : null}
      </div>
    </div>
  );
});
