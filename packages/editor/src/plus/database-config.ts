/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 12 (4.13) : nœud « base de données » d'une page, sans rendu (schéma partagé avec
 * le serveur temps réel, pour que la conversion HTML ↔ Yjs garde les bases).
 *
 * Le nœud ne porte que l'identifiant de la base (tables plus_page_database*) : colonnes, lignes et
 * valeurs sont servies par api/plus/pagedb/, hors du document Yjs (pas de conflit de fusion quand
 * plusieurs personnes modifient la base en même temps).
 */

import { mergeAttributes, Node } from "@tiptap/core";

export const PLUS_DATABASE_NODE = "plusDatabase";
export const PLUS_DATABASE_TAG = "database-component";

export type TPlusDatabaseAttributes = {
  id: string | null;
  database_id: string | null;
};

export const PlusDatabaseExtensionConfig = Node.create({
  name: PLUS_DATABASE_NODE,
  group: "block",
  atom: true,
  selectable: true,
  draggable: true,

  addAttributes() {
    return {
      id: { default: null },
      database_id: { default: null },
    };
  },

  parseHTML() {
    return [{ tag: PLUS_DATABASE_TAG }];
  },

  renderHTML({ HTMLAttributes }) {
    return [PLUS_DATABASE_TAG, mergeAttributes(HTMLAttributes)];
  },
});
