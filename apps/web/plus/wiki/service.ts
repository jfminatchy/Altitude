/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 (wiki) : appels à api/plus/wiki/.
 */

import { API_BASE_URL } from "@plane/constants";
import type { TDocumentPayload, TPage, TPageVersion } from "@plane/types";
import { APIService } from "@/services/api.service";

/** Niveaux d'accès : 0 lecture, 1 commentaire (lu comme lecture), 2 modification. */
export type TPlusAccessLevel = 0 | 1 | 2;

/** Une page telle que la renvoie api/plus/wiki/ (TPage de Plane + champs du lot 6). */
export type TPlusWikiPage = TPage & {
  parent_id: string | null;
  collection_id: string | null;
  page_collection_id: string | null;
  is_wiki: boolean;
  current_user_access?: TPlusAccessLevel | null;
  can_manage?: boolean;
  can_share?: boolean;
  shared_access?: TPlusAccessLevel;
};

/** Une ligne de l'arborescence : la page à plat, avec sa parente et sa collection. */
export type TPlusTreePage = {
  id: string;
  name: string;
  parent_id: string | null;
  collection_id: string | null;
  access: number;
  logo_props: TPage["logo_props"];
  archived_at: string | null;
  owned_by: string;
  updated_at: string;
};

export type TPlusCollection = {
  id: string;
  name: string;
  owned_by_id: string;
  access: 0 | 1;
  current_user_access: TPlusAccessLevel | null;
  can_manage: boolean;
  has_pages: boolean;
  logo_props: TPage["logo_props"];
  sort_order: number;
};

export type TPlusCollectionMember = {
  id: string;
  collection: string;
  member: string;
  access: TPlusAccessLevel;
};

export type TPlusWikiTree = {
  pages: TPlusTreePage[];
  collections: TPlusCollection[];
  can_create: boolean;
};

export type TPlusPageShare = {
  id: string;
  page: string;
  member: string;
  member_display_name: string;
  member_email: string;
  member_avatar_url: string | null;
  access: TPlusAccessLevel;
};

export type TPlusBreadcrumb = { id: string; name: string; logo_props: TPage["logo_props"] }[];

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

const data = <T>(res: { data: T } | undefined) => res?.data as T;

export class PlusWikiService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private ws(workspaceSlug: string) {
    return `/api/plus/wiki/workspaces/${workspaceSlug}`;
  }

  private page(workspaceSlug: string, pageId: string) {
    return `${this.ws(workspaceSlug)}/pages/${pageId}`;
  }

  // --- Arborescences et listes ---

  async tree(workspaceSlug: string, archived = false): Promise<TPlusWikiTree> {
    return this.get(`${this.ws(workspaceSlug)}/tree/`, { params: { archived } })
      .then(data<TPlusWikiTree>)
      .catch(unwrapError);
  }

  async sharedWithMe(workspaceSlug: string): Promise<TPlusWikiPage[]> {
    return this.get(`${this.ws(workspaceSlug)}/shared-pages/`)
      .then(data<TPlusWikiPage[]>)
      .catch(unwrapError);
  }

  async projectTree(workspaceSlug: string, projectId: string): Promise<TPlusTreePage[]> {
    return this.get(`${this.ws(workspaceSlug)}/projects/${projectId}/page-tree/`)
      .then(data<TPlusTreePage[]>)
      .catch(unwrapError);
  }

  // --- Pages ---

  async create(workspaceSlug: string, payload: Partial<TPlusWikiPage>): Promise<TPlusWikiPage> {
    return this.post(`${this.ws(workspaceSlug)}/pages/`, payload)
      .then(data<TPlusWikiPage>)
      .catch(unwrapError);
  }

  async fetchById(workspaceSlug: string, pageId: string): Promise<TPlusWikiPage> {
    return this.get(`${this.page(workspaceSlug, pageId)}/`)
      .then(data<TPlusWikiPage>)
      .catch(unwrapError);
  }

  async update(workspaceSlug: string, pageId: string, payload: Partial<TPage>): Promise<TPlusWikiPage> {
    return this.patch(`${this.page(workspaceSlug, pageId)}/`, payload)
      .then(data<TPlusWikiPage>)
      .catch(unwrapError);
  }

  async remove(workspaceSlug: string, pageId: string): Promise<void> {
    return this.delete(`${this.page(workspaceSlug, pageId)}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async archive(workspaceSlug: string, pageId: string): Promise<{ archived_at: string }> {
    return this.post(`${this.page(workspaceSlug, pageId)}/archive/`)
      .then(data<{ archived_at: string }>)
      .catch(unwrapError);
  }

  async restore(workspaceSlug: string, pageId: string): Promise<void> {
    return this.delete(`${this.page(workspaceSlug, pageId)}/archive/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async move(workspaceSlug: string, pageId: string, parentId: string | null): Promise<TPlusWikiPage> {
    return this.post(`${this.page(workspaceSlug, pageId)}/move/`, { parent_id: parentId })
      .then(data<TPlusWikiPage>)
      .catch(unwrapError);
  }

  async setCollection(workspaceSlug: string, pageId: string, collectionId: string | null): Promise<TPlusWikiPage> {
    return this.post(`${this.page(workspaceSlug, pageId)}/collection/`, { collection_id: collectionId })
      .then(data<TPlusWikiPage>)
      .catch(unwrapError);
  }

  async breadcrumb(workspaceSlug: string, pageId: string): Promise<TPlusBreadcrumb> {
    return this.get(`${this.page(workspaceSlug, pageId)}/breadcrumb/`)
      .then(data<TPlusBreadcrumb>)
      .catch(unwrapError);
  }

  async children(workspaceSlug: string, pageId: string): Promise<TPlusWikiPage[]> {
    return this.get(`${this.page(workspaceSlug, pageId)}/children/`)
      .then(data<TPlusWikiPage[]>)
      .catch(unwrapError);
  }

  async fetchDescriptionBinary(workspaceSlug: string, pageId: string): Promise<ArrayBuffer> {
    return this.get(`${this.page(workspaceSlug, pageId)}/description/`, {
      headers: { "Content-Type": "application/octet-stream" },
      responseType: "arraybuffer",
    })
      .then(data<ArrayBuffer>)
      .catch(unwrapError);
  }

  async updateDescription(workspaceSlug: string, pageId: string, payload: TDocumentPayload): Promise<void> {
    return this.patch(`${this.page(workspaceSlug, pageId)}/description/`, payload)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async fetchVersions(workspaceSlug: string, pageId: string): Promise<TPageVersion[]> {
    return this.get(`${this.page(workspaceSlug, pageId)}/versions/`)
      .then(data<TPageVersion[]>)
      .catch(unwrapError);
  }

  async fetchVersion(workspaceSlug: string, pageId: string, versionId: string): Promise<TPageVersion> {
    return this.get(`${this.page(workspaceSlug, pageId)}/versions/${versionId}/`)
      .then(data<TPageVersion>)
      .catch(unwrapError);
  }

  // --- Partages ---

  async shares(workspaceSlug: string, pageId: string): Promise<TPlusPageShare[]> {
    return this.get(`${this.page(workspaceSlug, pageId)}/shares/`)
      .then(data<TPlusPageShare[]>)
      .catch(unwrapError);
  }

  async share(
    workspaceSlug: string,
    pageId: string,
    member: string,
    access: TPlusAccessLevel
  ): Promise<TPlusPageShare> {
    return this.post(`${this.page(workspaceSlug, pageId)}/shares/`, { member, access })
      .then(data<TPlusPageShare>)
      .catch(unwrapError);
  }

  async updateShare(
    workspaceSlug: string,
    pageId: string,
    shareId: string,
    access: TPlusAccessLevel
  ): Promise<TPlusPageShare> {
    return this.patch(`${this.page(workspaceSlug, pageId)}/shares/${shareId}/`, { access })
      .then(data<TPlusPageShare>)
      .catch(unwrapError);
  }

  async unshare(workspaceSlug: string, pageId: string, shareId: string): Promise<void> {
    return this.delete(`${this.page(workspaceSlug, pageId)}/shares/${shareId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  // --- Collections ---

  async createCollection(workspaceSlug: string, payload: { name: string; access: 0 | 1 }): Promise<TPlusCollection> {
    return this.post(`${this.ws(workspaceSlug)}/collections/`, payload)
      .then(data<TPlusCollection>)
      .catch(unwrapError);
  }

  async updateCollection(
    workspaceSlug: string,
    collectionId: string,
    payload: Partial<Pick<TPlusCollection, "name" | "sort_order">>
  ): Promise<TPlusCollection> {
    return this.patch(`${this.ws(workspaceSlug)}/collections/${collectionId}/`, payload)
      .then(data<TPlusCollection>)
      .catch(unwrapError);
  }

  async deleteCollection(workspaceSlug: string, collectionId: string, archivePages: boolean): Promise<void> {
    return this.delete(`${this.ws(workspaceSlug)}/collections/${collectionId}/`, undefined, {
      params: { archive_pages: archivePages },
    })
      .then(() => undefined)
      .catch(unwrapError);
  }

  async collectionMembers(workspaceSlug: string, collectionId: string): Promise<TPlusCollectionMember[]> {
    return this.get(`${this.ws(workspaceSlug)}/collections/${collectionId}/members/`)
      .then(data<TPlusCollectionMember[]>)
      .catch(unwrapError);
  }

  async addCollectionMember(
    workspaceSlug: string,
    collectionId: string,
    member: string,
    access: TPlusAccessLevel
  ): Promise<TPlusCollectionMember> {
    return this.post(`${this.ws(workspaceSlug)}/collections/${collectionId}/members/`, { member, access })
      .then(data<TPlusCollectionMember>)
      .catch(unwrapError);
  }

  async updateCollectionMember(
    workspaceSlug: string,
    collectionId: string,
    memberId: string,
    access: TPlusAccessLevel
  ): Promise<TPlusCollectionMember> {
    return this.patch(`${this.ws(workspaceSlug)}/collections/${collectionId}/members/${memberId}/`, { access })
      .then(data<TPlusCollectionMember>)
      .catch(unwrapError);
  }

  async removeCollectionMember(workspaceSlug: string, collectionId: string, memberId: string): Promise<void> {
    return this.delete(`${this.ws(workspaceSlug)}/collections/${collectionId}/members/${memberId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }
}

export const plusWikiService = new PlusWikiService();
