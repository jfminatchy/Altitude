/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.8 : sous-pages sous chaque page de la liste des pages d'un projet.
 *
 * La liste de Plane ne montre que les pages de premier niveau ; ce bloc, placé sous chaque
 * ligne (components/pages/list/block.tsx), déplie leurs sous-pages en arbre.
 */

import { useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { ChevronDownOutline, ChevronRightOutline, LockOutline, PagesOutline } from "@makeplane/propel/icons";
import { getPageName } from "@plane/utils";
import { childrenByParent } from "./sidebar";
import type { TPlusTreePage } from "./service";
import { plusWikiService } from "./service";

type TNodeProps = {
  page: TPlusTreePage;
  map: Map<string, TPlusTreePage[]>;
  depth: number;
  hrefFor: (id: string) => string;
};

function SubPageNode({ page, map, depth, hrefFor }: TNodeProps) {
  const [isOpen, setIsOpen] = useState(false);
  const children = map.get(page.id) ?? [];
  return (
    <li>
      <div className="flex items-center gap-1.5 py-1" style={{ paddingLeft: `${depth * 16 + 36}px` }}>
        <button
          type="button"
          aria-label={isOpen ? "Replier" : "Déplier"}
          className={children.length ? "grid size-4 place-items-center text-tertiary" : "invisible size-4"}
          onClick={() => setIsOpen((v) => !v)}
        >
          {isOpen ? <ChevronDownOutline className="size-3" /> : <ChevronRightOutline className="size-3" />}
        </button>
        <PagesOutline className="size-3.5 shrink-0 text-tertiary" />
        <Link href={hrefFor(page.id)} className="truncate text-body-xs-medium text-secondary hover:text-primary">
          {getPageName(page.name)}
        </Link>
        {page.access === 1 && <LockOutline className="size-3 shrink-0 text-tertiary" aria-label="Page privée" />}
      </div>
      {isOpen && children.length > 0 && (
        <ul>
          {children.map((child) => (
            <SubPageNode key={child.id} page={child} map={map} depth={depth + 1} hrefFor={hrefFor} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function PlusProjectSubPages({ pageId }: { pageId: string }) {
  const { workspaceSlug, projectId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const project = projectId?.toString() ?? "";
  const [isOpen, setIsOpen] = useState(false);
  const { data } = useSWR(slug && project ? `PLUS_PROJECT_PAGE_TREE_${project}` : null, () =>
    plusWikiService.projectTree(slug, project)
  );
  const map = useMemo(() => childrenByParent(data ?? []), [data]);
  const children = map.get(pageId) ?? [];
  if (children.length === 0) return null;
  const hrefFor = (id: string) => `/${slug}/projects/${project}/pages/${id}`;
  return (
    <div className="border-b border-subtle pb-1">
      <button
        type="button"
        className="flex items-center gap-1 py-1 pl-9 text-caption-sm-regular text-tertiary hover:text-secondary"
        onClick={() => setIsOpen((v) => !v)}
        aria-expanded={isOpen}
      >
        {isOpen ? <ChevronDownOutline className="size-3" /> : <ChevronRightOutline className="size-3" />}
        {children.length} sous-page{children.length > 1 ? "s" : ""}
      </button>
      {isOpen && (
        <ul>
          {children.map((child) => (
            <SubPageNode key={child.id} page={child} map={map} depth={0} hrefFor={hrefFor} />
          ))}
        </ul>
      )}
    </div>
  );
}
