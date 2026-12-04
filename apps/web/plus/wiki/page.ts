/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 : une page ouverte depuis le wiki (page du wiki, ou page partagée avec moi).
 *
 * Même classe de base que les pages de projet de Plane (BasePage), avec les appels de
 * api/plus/wiki/ et les droits calculés par le serveur (current_user_access, can_manage, can_share).
 */

import { computed, makeObservable, observable, runInAction } from "mobx";
import type { RootStore } from "@/store/root.store";
import { BasePage } from "@/store/pages/base-page";
import type { TPageInstance } from "@/store/pages/base-page";
import type { TPlusAccessLevel, TPlusWikiPage } from "./service";
import { plusWikiService } from "./service";

export const EDIT_LEVEL: TPlusAccessLevel = 2;

export type TPlusWikiPageInstance = TPageInstance & {
  parent_id: string | null;
  collection_id: string | null;
  is_wiki: boolean;
  current_user_access: TPlusAccessLevel | null;
  can_manage: boolean;
  can_share: boolean;
  mutatePlusProperties: (page: Partial<TPlusWikiPage>) => void;
};

export class PlusWikiPage extends BasePage implements TPlusWikiPageInstance {
  parent_id: string | null = null;
  collection_id: string | null = null;
  is_wiki = true;
  current_user_access: TPlusAccessLevel | null = null;
  can_manage = false;
  can_share = false;

  constructor(store: RootStore, page: TPlusWikiPage) {
    const workspaceSlug = () => store.router.workspaceSlug ?? "";
    const pageId = page.id ?? "";
    super(store, page, {
      update: async (payload) => await plusWikiService.update(workspaceSlug(), pageId, payload),
      updateDescription: async (document) => await plusWikiService.updateDescription(workspaceSlug(), pageId, document),
      updateAccess: async (payload) => {
        await plusWikiService.update(workspaceSlug(), pageId, payload);
      },
      lock: async () => {
        await plusWikiService.update(workspaceSlug(), pageId, { is_locked: true });
      },
      unlock: async () => {
        await plusWikiService.update(workspaceSlug(), pageId, { is_locked: false });
      },
      archive: async () => await plusWikiService.archive(workspaceSlug(), pageId),
      restore: async () => await plusWikiService.restore(workspaceSlug(), pageId),
      duplicate: async () => {
        throw new Error("La copie d'une page n'est pas encore disponible dans le wiki.");
      },
    });
    this.mutatePlusProperties(page);
    makeObservable(this, {
      parent_id: observable.ref,
      collection_id: observable.ref,
      is_wiki: observable.ref,
      current_user_access: observable.ref,
      can_manage: observable.ref,
      can_share: observable.ref,
      canCurrentUserAccessPage: computed,
      canCurrentUserEditPage: computed,
      canCurrentUserDuplicatePage: computed,
      canCurrentUserLockPage: computed,
      canCurrentUserChangeAccess: computed,
      canCurrentUserArchivePage: computed,
      canCurrentUserDeletePage: computed,
      canCurrentUserFavoritePage: computed,
      canCurrentUserMovePage: computed,
      isContentEditable: computed,
    });
  }

  mutatePlusProperties = (page: Partial<TPlusWikiPage>) => {
    runInAction(() => {
      if (page.parent_id !== undefined) this.parent_id = page.parent_id;
      if (page.collection_id !== undefined) this.collection_id = page.collection_id;
      if (page.is_wiki !== undefined) this.is_wiki = page.is_wiki;
      if (page.current_user_access !== undefined) this.current_user_access = page.current_user_access ?? null;
      if (page.can_manage !== undefined) this.can_manage = page.can_manage;
      if (page.can_share !== undefined) this.can_share = page.can_share;
    });
  };

  get canCurrentUserAccessPage() {
    return this.current_user_access !== null;
  }

  get canCurrentUserEditPage() {
    return this.current_user_access === EDIT_LEVEL;
  }

  get canCurrentUserDuplicatePage() {
    return false;
  }

  get canCurrentUserLockPage() {
    return this.can_manage;
  }

  get canCurrentUserChangeAccess() {
    return this.can_manage;
  }

  get canCurrentUserArchivePage() {
    return this.can_manage;
  }

  get canCurrentUserDeletePage() {
    return this.can_manage;
  }

  get canCurrentUserFavoritePage() {
    return false;
  }

  get canCurrentUserMovePage() {
    return false;
  }

  get isContentEditable() {
    return !this.archived_at && !this.is_locked && this.canCurrentUserEditPage;
  }

  getRedirectionLink = () => `/${this.rootStore.router.workspaceSlug}/wiki/${this.id}`;
}
