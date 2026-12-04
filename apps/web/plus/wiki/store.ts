/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 : store des pages ouvertes depuis le wiki.
 *
 * Il offre les mêmes méthodes que le store des pages de projet (IProjectPageStore), pour que
 * les composants de Plane (PageRoot, menus, fenêtre de suppression…) fonctionnent avec
 * EPageStoreType.WORKSPACE, plus l'arborescence et les collections du wiki.
 * Branché dans hooks/store/use-page-store.ts.
 */

import { set, unset } from "lodash-es";
import { action, computed, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
import type { TPage, TPageFilters, TPageNavigationTabs } from "@plane/types";
import type { IProjectPageStore } from "@/store/pages/project-page.store";
import type { RootStore } from "@/store/root.store";
import type { TPlusWikiPageInstance } from "./page";
import { PlusWikiPage } from "./page";
import type { TPlusCollection, TPlusTreePage, TPlusWikiPage } from "./service";
import { plusWikiService } from "./service";

export interface IPlusWikiPageStore extends IProjectPageStore {
  data: Record<string, TPlusWikiPageInstance>;
  tree: TPlusTreePage[];
  collections: TPlusCollection[];
  canCreateInWiki: boolean;
  isTreeLoaded: boolean;
  getPageById: (pageId: string) => TPlusWikiPageInstance | undefined;
  fetchTree: (workspaceSlug: string) => Promise<void>;
  createWikiPage: (
    workspaceSlug: string,
    payload: { name?: string; parent_id?: string | null; collection_id?: string | null; access?: number }
  ) => Promise<TPlusWikiPage>;
}

type TLoader = "init-loader" | "mutation-loader" | undefined;

export class PlusWikiPageStore implements IPlusWikiPageStore {
  loader: TLoader = undefined;
  data: Record<string, PlusWikiPage> = {};
  error: { title: string; description: string } | undefined = undefined;
  filters: TPageFilters = { searchQuery: "", sortKey: "updated_at", sortBy: "desc" };
  tree: TPlusTreePage[] = [];
  collections: TPlusCollection[] = [];
  canCreateInWiki = false;
  isTreeLoaded = false;

  constructor(private store: RootStore) {
    makeObservable(this, {
      loader: observable.ref,
      data: observable,
      error: observable,
      filters: observable,
      tree: observable.ref,
      collections: observable.ref,
      canCreateInWiki: observable.ref,
      isTreeLoaded: observable.ref,
      isAnyPageAvailable: computed,
      canCurrentUserCreatePage: computed,
      fetchTree: action,
      fetchPageDetails: action,
      createPage: action,
      removePage: action,
    });
  }

  get isAnyPageAvailable() {
    return this.tree.length > 0;
  }

  get canCurrentUserCreatePage() {
    return this.canCreateInWiki;
  }

  getCurrentProjectPageIdsByTab = (_pageType: TPageNavigationTabs) => undefined;

  getCurrentProjectPageIds = (_projectId: string) => [];

  getCurrentProjectFilteredPageIdsByTab = (_pageType: TPageNavigationTabs) => undefined;

  getPageById = computedFn((pageId: string) => this.data?.[pageId] || undefined);

  updateFilters = <T extends keyof TPageFilters>(filterKey: T, filterValue: TPageFilters[T]) => {
    runInAction(() => set(this.filters, [filterKey], filterValue));
  };

  clearAllFilters = () => runInAction(() => set(this.filters, ["filters"], {}));

  /** Le wiki n'a pas de liste par projet : l'arborescence (fetchTree) la remplace. */
  fetchPagesList = async () => undefined;

  fetchTree = async (workspaceSlug: string) => {
    const result = await plusWikiService.tree(workspaceSlug);
    runInAction(() => {
      this.tree = result.pages;
      this.collections = result.collections;
      this.canCreateInWiki = result.can_create;
      this.isTreeLoaded = true;
    });
  };

  private upsert(page: TPlusWikiPage) {
    if (!page?.id) return;
    const existing = this.data[page.id];
    if (existing) {
      existing.mutateProperties(page, false);
      existing.mutatePlusProperties(page);
    } else {
      set(this.data, [page.id], new PlusWikiPage(this.store, page));
    }
  }

  fetchPageDetails = async (workspaceSlug: string, _projectId: string, pageId: string) => {
    runInAction(() => {
      this.loader = this.data[pageId] ? "mutation-loader" : "init-loader";
      this.error = undefined;
    });
    try {
      const page = await plusWikiService.fetchById(workspaceSlug, pageId);
      runInAction(() => {
        this.upsert(page);
        this.loader = undefined;
      });
      return page as TPage;
    } catch (error) {
      runInAction(() => {
        this.loader = undefined;
        this.error = { title: "Page introuvable", description: (error as Error).message };
      });
      throw error;
    }
  };

  createWikiPage = async (
    workspaceSlug: string,
    payload: { name?: string; parent_id?: string | null; collection_id?: string | null; access?: number }
  ) => {
    const page = await plusWikiService.create(workspaceSlug, { name: "", ...payload } as Partial<TPlusWikiPage>);
    runInAction(() => this.upsert(page));
    await this.fetchTree(workspaceSlug);
    return page;
  };

  createPage = async (pageData: Partial<TPage>) => {
    const workspaceSlug = this.store.router.workspaceSlug;
    if (!workspaceSlug) return undefined;
    return (await this.createWikiPage(workspaceSlug, { name: pageData.name ?? "" })) as TPage;
  };

  removePage = async ({ pageId }: { pageId: string; shouldSync?: boolean }) => {
    const workspaceSlug = this.store.router.workspaceSlug;
    if (!workspaceSlug) return;
    await plusWikiService.remove(workspaceSlug, pageId);
    runInAction(() => unset(this.data, [pageId]));
    await this.fetchTree(workspaceSlug);
  };

  movePage = async () => {
    throw new Error("Utilisez « Ranger sous… » pour déplacer une page du wiki.");
  };
}

// Un store par racine de Plane (la racine est recréée à la déconnexion).
const stores = new WeakMap<RootStore, PlusWikiPageStore>();

export const getPlusWikiPageStore = (root: RootStore): PlusWikiPageStore => {
  let store = stores.get(root);
  if (!store) {
    store = new PlusWikiPageStore(root);
    stores.set(root, store);
  }
  return store;
};
