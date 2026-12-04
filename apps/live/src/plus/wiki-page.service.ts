/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 (wiki) : chargement et enregistrement des pages ouvertes depuis le wiki.
 *
 * Mêmes appels que ProjectPageService (pages/<id>/, pages/<id>/description/, pages/<id>/mentions/),
 * servis par api/plus/wiki/ avec les droits du lot 6 : pages du wiki, pages partagées avec des
 * personnes précises (y compris des pages privées de projet).
 */

import { AppError } from "@/lib/errors";
import { PageService } from "@/services/page/extended.service";

type Params = {
  workspaceSlug: string | null;
  cookie: string | null;
};

export class PlusWikiPageService extends PageService {
  protected basePath: string;

  constructor(params: Params) {
    super();
    const { workspaceSlug, cookie } = params;
    if (!workspaceSlug) throw new AppError("Missing required fields.");
    if (!cookie) throw new AppError("Cookie is required.");
    this.setHeader("Cookie", cookie);
    this.basePath = `/api/plus/wiki/workspaces/${encodeURIComponent(workspaceSlug)}`;
  }
}
