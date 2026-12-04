/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { CollaborationController } from "./collaboration.controller";
import { DocumentController } from "./document.controller";
import { HealthController } from "./health.controller";
import { PdfExportController } from "./pdf-export.controller";
// plane-plus : restauration d'une version de page par l'API (lot 7)
import { PlusRestoreController } from "@/plus/restore.controller";

export const CONTROLLERS = [
  CollaborationController,
  DocumentController,
  HealthController,
  PdfExportController,
  PlusRestoreController,
];
