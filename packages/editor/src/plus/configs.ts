/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : nœuds ajoutés au schéma des pages, sans rendu (aussi pour le serveur temps réel).
 * Un nouveau bloc s'ajoute ici, sans retoucher extensions/core-without-props.ts.
 */

import { PlusDatabaseExtensionConfig } from "./database-config";
import { PlusDrawioExtensionConfig } from "./drawio-config";
import { PlusMermaidExtensionConfig } from "./mermaid-config";

export const PlusDocumentExtensionConfigs = [
  PlusDrawioExtensionConfig,
  PlusMermaidExtensionConfig,
  PlusDatabaseExtensionConfig,
];
