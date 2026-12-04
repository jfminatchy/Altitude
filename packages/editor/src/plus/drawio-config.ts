/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 (7.8) : nœud « diagramme Draw.io » d'une page, sans rendu (schéma partagé avec le
 * serveur temps réel, pour que la conversion HTML ↔ Yjs garde les diagrammes).
 *
 * Le nœud ne porte que l'identifiant d'une révision du diagramme (table plus_page_diagrams) : le XML et
 * l'image sont servis par api/plus/editor/.
 */

import { mergeAttributes, Node } from "@tiptap/core";

export const PLUS_DRAWIO_NODE = "plusDrawio";
export const PLUS_DRAWIO_TAG = "drawio-component";

export type TPlusDrawioAttributes = {
  id: string | null;
  diagram_id: string | null;
  title: string | null;
};

export const PlusDrawioExtensionConfig = Node.create({
  name: PLUS_DRAWIO_NODE,
  group: "block",
  atom: true,
  selectable: true,
  draggable: true,

  addAttributes() {
    return {
      id: { default: null },
      diagram_id: { default: null },
      title: { default: null },
    };
  },

  parseHTML() {
    return [{ tag: PLUS_DRAWIO_TAG }];
  },

  renderHTML({ HTMLAttributes }) {
    return [PLUS_DRAWIO_TAG, mergeAttributes(HTMLAttributes)];
  },
});
