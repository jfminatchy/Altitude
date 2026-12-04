/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { AppError } from "@/lib/errors";
import type { HocusPocusServerContext, TDocumentTypes } from "@/types";
// services
import { ProjectPageService } from "./project-page.service";
import { PlusWikiPageService } from "@/plus/wiki-page.service";

export const getPageService = (documentType: TDocumentTypes, context: HocusPocusServerContext) => {
  if (documentType === "project_page") {
    return new ProjectPageService({
      workspaceSlug: context.workspaceSlug,
      projectId: context.projectId,
      cookie: context.cookie,
    });
  }

  // plane-plus : pages du wiki et pages partagées (lot 6)
  if (documentType === "workspace_page") {
    return new PlusWikiPageService({ workspaceSlug: context.workspaceSlug, cookie: context.cookie });
  }

  throw new AppError(`Invalid document type ${documentType} provided.`);
};
