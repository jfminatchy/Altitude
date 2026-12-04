/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : rendus des blocs « tâche » et « diagramme Draw.io » de l'éditeur de pages ;
 * lot 12 : bloc « base de données » (apps/web/plus/pagedb/).
 *
 * Appelé au chargement de components/pages/editor/page-root.tsx : l'éditeur de document de @plane/editor
 * affiche alors ces blocs dans les pages de projet et du wiki, et dans l'aperçu des versions.
 */

import { createElement } from "react";
import { registerPlusEditorRenderers } from "@plane/editor";
import { PlusDatabaseBlock } from "@/plus/pagedb/database-block";
import { PlusDrawioBlock } from "./drawio-block";
import { PlusWorkItemBlock } from "./work-item-block";

/** Enregistre les rendus (sans effet si c'est déjà fait). */
export const registerPlusEditorBlocks = () =>
  registerPlusEditorRenderers({
    workItem: (props) => createElement(PlusWorkItemBlock, props),
    drawio: (props) => createElement(PlusDrawioBlock, props),
    database: (props) => createElement(PlusDatabaseBlock, props),
  });
