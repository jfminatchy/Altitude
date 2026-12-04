/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.1, 4.2, 4.8 : arborescence du wiki (barre latérale de gauche).
 *
 * Collections, puis pages non classées, puis pages partagées avec moi. Chaque page peut
 * s'ouvrir, se déplier (sous-pages) et recevoir une sous-page.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import {
  AddPageOutline,
  ArchiveOutline,
  ChevronDownOutline,
  ChevronRightOutline,
  CreateFolderOutline,
  FolderLockOutline,
  FolderOutline,
  LockOutline,
  PagesOutline,
  SettingsOutline,
  ShareOutline,
} from "@makeplane/propel/icons";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { setToast } from "@plane/blocks/toast";
import { cn, getPageName } from "@plane/utils";
import { EPageStoreType, usePageStore } from "@/hooks/store";
import { useAppRouter } from "@/hooks/use-app-router";
import { PlusWikiSidebarLinks } from "@/plus/pagesearch/sidebar-links";
import { PlusCollectionDialog } from "./collection-dialog";
import type { TPlusCollection, TPlusTreePage } from "./service";
import { plusWikiService } from "./service";

export const ROOT = "__racine__";

/** Sous-pages par parente (ROOT pour les pages de premier niveau). */
export const childrenByParent = (pages: TPlusTreePage[]) => {
  const map = new Map<string, TPlusTreePage[]>();
  for (const page of pages) {
    const key = page.parent_id ?? ROOT;
    map.set(key, [...(map.get(key) ?? []), page]);
  }
  return map;
};

/** Parentes d'une page dans l'arborescence, de la racine à la parente directe. */
export const ancestorIds = (pages: TPlusTreePage[], pageId: string | undefined) => {
  const byId = new Map(pages.map((p) => [p.id, p]));
  const chain: string[] = [];
  let current = pageId ? byId.get(pageId) : undefined;
  while (current?.parent_id && !chain.includes(current.parent_id) && chain.length < 50) {
    chain.unshift(current.parent_id);
    current = byId.get(current.parent_id);
  }
  return chain;
};

type TNodeProps = {
  page: TPlusTreePage;
  childrenMap: Map<string, TPlusTreePage[]>;
  depth: number;
  workspaceSlug: string;
  activePageId: string | undefined;
  expanded: Set<string>;
  toggle: (id: string) => void;
  onAddChild: (parentId: string) => void;
  canCreate: boolean;
};

function TreeNode(props: TNodeProps) {
  const { page, childrenMap, depth, workspaceSlug, activePageId, expanded, toggle, onAddChild, canCreate } = props;
  const children = childrenMap.get(page.id) ?? [];
  const isOpen = expanded.has(page.id);
  const isActive = page.id === activePageId;
  return (
    <li>
      <div
        className={cn(
          "group flex items-center gap-1 rounded-md py-1 pr-1 text-body-xs-medium text-secondary hover:bg-layer-transparent-hover",
          { "bg-layer-transparent-active text-primary": isActive }
        )}
        style={{ paddingLeft: `${depth * 12 + 4}px` }}
      >
        <button
          type="button"
          aria-label={isOpen ? "Replier" : "Déplier"}
          className={cn("grid size-4 shrink-0 place-items-center text-tertiary", { invisible: children.length === 0 })}
          onClick={() => toggle(page.id)}
        >
          {isOpen ? <ChevronDownOutline className="size-3" /> : <ChevronRightOutline className="size-3" />}
        </button>
        <Link href={`/${workspaceSlug}/wiki/${page.id}`} className="flex min-w-0 flex-1 items-center gap-1.5">
          <span className="grid size-4 shrink-0 place-items-center">
            {page.logo_props?.in_use ? (
              <Logo logo={page.logo_props} size={14} type="lucide" />
            ) : (
              <PagesOutline className="size-3.5 text-tertiary" />
            )}
          </span>
          <span className="truncate">{getPageName(page.name)}</span>
          {page.access === 1 && <LockOutline className="size-3 shrink-0 text-tertiary" aria-label="Page privée" />}
        </Link>
        {canCreate && !page.archived_at && (
          <button
            type="button"
            title="Ajouter une sous-page"
            aria-label="Ajouter une sous-page"
            className="hidden size-5 shrink-0 place-items-center rounded text-tertiary group-hover:grid hover:bg-layer-1"
            onClick={() => onAddChild(page.id)}
          >
            <AddPageOutline className="size-3.5" />
          </button>
        )}
      </div>
      {isOpen && children.length > 0 && (
        <ul>
          {children.map((child) => (
            <TreeNode key={child.id} {...props} page={child} depth={depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

type TSectionProps = {
  title: string;
  icon: React.ReactNode;
  roots: TPlusTreePage[];
  actions?: React.ReactNode;
  emptyText: string;
  nodeProps: Omit<TNodeProps, "page" | "depth">;
};

function Section(props: TSectionProps) {
  const { title, icon, roots, actions, emptyText, nodeProps } = props;
  return (
    <section className="flex flex-col gap-0.5">
      <div className="group flex items-center gap-1.5 px-1 py-1">
        <span className="text-tertiary">{icon}</span>
        <span className="flex-1 truncate text-caption-md-medium text-tertiary">{title}</span>
        {actions}
      </div>
      {roots.length === 0 ? (
        <p className="px-6 py-1 text-caption-sm-regular text-placeholder">{emptyText}</p>
      ) : (
        <ul>
          {roots.map((page) => (
            <TreeNode key={page.id} {...nodeProps} page={page} depth={0} />
          ))}
        </ul>
      )}
    </section>
  );
}

export const PlusWikiSidebar = observer(function PlusWikiSidebar() {
  const { workspaceSlug, pageId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const activePageId = pageId?.toString();
  const router = useAppRouter();
  const { tree, collections, canCreateInWiki, isTreeLoaded, fetchTree, createWikiPage } = usePageStore(
    EPageStoreType.WORKSPACE
  );
  const [manuallyToggled, setManuallyToggled] = useState<Record<string, boolean>>({});
  const [collectionDialog, setCollectionDialog] = useState<{ collection: TPlusCollection | null } | null>(null);
  const [showArchived, setShowArchived] = useState(false);

  useSWR(slug ? `PLUS_WIKI_TREE_${slug}` : null, () => fetchTree(slug), { revalidateOnFocus: true });
  const { data: shared } = useSWR(slug ? `PLUS_WIKI_SHARED_${slug}` : null, () => plusWikiService.sharedWithMe(slug));
  const { data: archived } = useSWR(showArchived && slug ? `PLUS_WIKI_ARCHIVED_${slug}` : null, () =>
    plusWikiService.tree(slug, true)
  );

  const childrenMap = useMemo(() => childrenByParent(tree), [tree]);
  // Les parentes de la page ouverte sont dépliées, sauf si l'utilisateur les a repliées.
  const expanded = useMemo(() => {
    const open = new Set(ancestorIds(tree, activePageId));
    for (const [id, isOpen] of Object.entries(manuallyToggled)) {
      if (isOpen) open.add(id);
      else open.delete(id);
    }
    return open;
  }, [tree, activePageId, manuallyToggled]);

  const toggle = (id: string) => setManuallyToggled((prev) => ({ ...prev, [id]: !expanded.has(id) }));

  const create = async (payload: { parent_id?: string; collection_id?: string }) => {
    try {
      const page = await createWikiPage(slug, payload);
      if (payload.parent_id) setManuallyToggled((prev) => ({ ...prev, [payload.parent_id as string]: true }));
      router.push(`/${slug}/wiki/${page.id}`);
    } catch (error) {
      setToast({ type: "error", title: "Création impossible", message: (error as Error).message });
    }
  };

  const nodeProps = {
    childrenMap,
    workspaceSlug: slug,
    activePageId,
    expanded,
    toggle,
    onAddChild: (parentId: string) => void create({ parent_id: parentId }),
    canCreate: canCreateInWiki,
  };
  const roots = childrenMap.get(ROOT) ?? [];

  if (!isTreeLoaded) {
    return <p className="p-4 text-body-xs-regular text-tertiary">Chargement du wiki…</p>;
  }

  return (
    <nav aria-label="Arborescence du wiki" className="flex flex-col gap-3 p-3">
      <div className="flex items-center gap-1">
        <span className="flex-1 text-body-sm-semibold text-primary">Wiki</span>
        {canCreateInWiki && (
          <>
            <button
              type="button"
              title="Nouvelle collection"
              aria-label="Nouvelle collection"
              className="grid size-6 place-items-center rounded text-secondary hover:bg-layer-transparent-hover"
              onClick={() => setCollectionDialog({ collection: null })}
            >
              <CreateFolderOutline className="size-4" />
            </button>
            <button
              type="button"
              title="Nouvelle page"
              aria-label="Nouvelle page"
              className="grid size-6 place-items-center rounded text-secondary hover:bg-layer-transparent-hover"
              onClick={() => void create({})}
            >
              <AddPageOutline className="size-4" />
            </button>
          </>
        )}
      </div>

      {/* Lot 8 : recherche dans les pages, statistiques et exports */}
      <PlusWikiSidebarLinks workspaceSlug={slug} />

      {collections.map((collection) => (
        <Section
          key={collection.id}
          title={collection.name}
          icon={
            collection.access === 1 ? (
              <FolderLockOutline className="size-3.5" aria-label="Collection privée" />
            ) : (
              <FolderOutline className="size-3.5" />
            )
          }
          roots={roots.filter((p) => p.collection_id === collection.id)}
          emptyText="Aucune page dans cette collection"
          nodeProps={nodeProps}
          actions={
            <span className="hidden items-center gap-0.5 group-hover:flex">
              {collection.current_user_access === 2 && (
                <button
                  type="button"
                  title="Ajouter une page à la collection"
                  aria-label={`Ajouter une page à ${collection.name}`}
                  className="grid size-5 place-items-center rounded hover:bg-layer-transparent-hover"
                  onClick={() => void create({ collection_id: collection.id })}
                >
                  <AddPageOutline className="size-3.5" />
                </button>
              )}
              {collection.can_manage && (
                <button
                  type="button"
                  title="Gérer la collection"
                  aria-label={`Gérer la collection ${collection.name}`}
                  className="grid size-5 place-items-center rounded hover:bg-layer-transparent-hover"
                  onClick={() => setCollectionDialog({ collection })}
                >
                  <SettingsOutline className="size-3.5" />
                </button>
              )}
            </span>
          }
        />
      ))}

      <Section
        title="Pages non classées"
        icon={<PagesOutline className="size-3.5" />}
        roots={roots.filter((p) => !p.collection_id || !collections.some((c) => c.id === p.collection_id))}
        emptyText="Aucune page"
        nodeProps={nodeProps}
      />

      <section className="flex flex-col gap-0.5">
        <div className="flex items-center gap-1.5 px-1 py-1">
          <ShareOutline className="size-3.5 text-tertiary" />
          <span className="text-caption-md-medium text-tertiary">Partagées avec moi</span>
        </div>
        {(shared ?? []).length === 0 ? (
          <p className="px-6 py-1 text-caption-sm-regular text-placeholder">Aucune page partagée avec vous</p>
        ) : (
          <ul>
            {(shared ?? []).map((page) => (
              <li key={page.id}>
                <Link
                  href={`/${slug}/wiki/${page.id}`}
                  className={cn(
                    "flex items-center gap-1.5 rounded-md py-1 pr-1 pl-6 text-body-xs-medium text-secondary hover:bg-layer-transparent-hover",
                    { "bg-layer-transparent-active text-primary": page.id === activePageId }
                  )}
                >
                  <PagesOutline className="size-3.5 shrink-0 text-tertiary" />
                  <span className="truncate">{getPageName(page.name)}</span>
                  <span className="ml-auto shrink-0 text-caption-sm-regular text-placeholder">
                    {page.current_user_access === 2 ? "modification" : "lecture"}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-0.5">
        <button
          type="button"
          className="flex items-center gap-1.5 px-1 py-1 text-left text-caption-md-medium text-tertiary hover:text-secondary"
          onClick={() => setShowArchived((v) => !v)}
          aria-expanded={showArchived}
        >
          <ArchiveOutline className="size-3.5" />
          Archives
        </button>
        {showArchived && (
          <ul>
            {(archived?.pages ?? []).length === 0 ? (
              <li className="px-6 py-1 text-caption-sm-regular text-placeholder">Aucune page archivée</li>
            ) : (
              (archived?.pages ?? []).map((page) => (
                <li key={page.id}>
                  <Link
                    href={`/${slug}/wiki/${page.id}`}
                    className="flex items-center gap-1.5 rounded-md py-1 pr-1 pl-6 text-body-xs-medium text-tertiary hover:bg-layer-transparent-hover"
                  >
                    <PagesOutline className="size-3.5 shrink-0" />
                    <span className="truncate">{getPageName(page.name)}</span>
                  </Link>
                </li>
              ))
            )}
          </ul>
        )}
      </section>

      {collectionDialog && (
        <PlusCollectionDialog
          workspaceSlug={slug}
          collection={collectionDialog.collection}
          onClose={() => setCollectionDialog(null)}
          onChanged={() => fetchTree(slug)}
        />
      )}
    </nav>
  );
});
