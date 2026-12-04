/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : blocs « tâche » (4.5) et « diagramme Draw.io » (7.8) de l'éditeur de pages ;
 * lot 12 : bloc « base de données » (4.13) ; bloc « diagramme Mermaid ».
 *
 * Le bloc « tâche » réutilise le nœud de Plane `issue-embed-component` (déjà dans le schéma du serveur
 * temps réel) ; seul son rendu manquait dans la version open source.
 */

import { textblockTypeInputRule } from "@tiptap/core";
import type { AnyExtension } from "@tiptap/core";
import { Plugin, PluginKey, TextSelection } from "@tiptap/pm/state";
import { NodeViewWrapper, ReactNodeViewRenderer } from "@tiptap/react";
import type { NodeViewProps } from "@tiptap/react";
import { AddWorkItemOutline, HierarchyOutline, StackLayersTwoOutline, TableOutline } from "@makeplane/propel/icons";
// plane imports
import { CORE_EXTENSIONS } from "@/constants/extension";
import type { TSlashCommandAdditionalOption } from "@/extensions";
import { WorkItemEmbedExtensionConfig } from "@/extensions/work-item-embed/extension-config";
import type { CommandProps } from "@/types";
// local imports
import { PLUS_DATABASE_NODE, PlusDatabaseExtensionConfig } from "./database-config";
import type { TPlusDatabaseAttributes } from "./database-config";
import { PLUS_DRAWIO_NODE, PlusDrawioExtensionConfig } from "./drawio-config";
import type { TPlusDrawioAttributes } from "./drawio-config";
import { PlusMermaidBlock } from "./mermaid-block";
import {
  PLUS_MERMAID_LANGUAGE,
  PLUS_MERMAID_NODE,
  PLUS_MERMAID_SAMPLE,
  PlusMermaidExtensionConfig,
} from "./mermaid-config";
import { getPlusEditorRenderers, markFreshPlusDatabaseBlock } from "./registry";
import type { TPlusNodeViewProps, TPlusWorkItemAttributes } from "./registry";

const newId = () => globalThis.crypto.randomUUID();

const toViewProps = <T,>(props: NodeViewProps): TPlusNodeViewProps<T> => ({
  attrs: props.node.attrs as T,
  editable: props.editor.isEditable,
  selected: props.selected,
  updateAttributes: (attributes) => props.updateAttributes(attributes as Record<string, unknown>),
  deleteNode: props.deleteNode,
});

function Fallback(props: { label: string }) {
  return (
    <div className="my-2 rounded-md border border-subtle px-3 py-2 text-body-xs-regular text-secondary">
      {props.label}
    </div>
  );
}

export const PlusWorkItemEmbedExtension = WorkItemEmbedExtensionConfig.extend({
  addNodeView() {
    return ReactNodeViewRenderer((props: NodeViewProps) => {
      const render = getPlusEditorRenderers().workItem;
      return (
        <NodeViewWrapper data-drag-handle="">
          {render ? render(toViewProps<TPlusWorkItemAttributes>(props)) : <Fallback label="Tâche" />}
        </NodeViewWrapper>
      );
    });
  },
});

export const PlusDrawioExtension = PlusDrawioExtensionConfig.extend({
  addNodeView() {
    return ReactNodeViewRenderer((props: NodeViewProps) => {
      const render = getPlusEditorRenderers().drawio;
      return (
        <NodeViewWrapper data-drag-handle="">
          {render ? render(toViewProps<TPlusDrawioAttributes>(props)) : <Fallback label="Diagramme Draw.io" />}
        </NodeViewWrapper>
      );
    });
  },
});

export const PlusDatabaseExtension = PlusDatabaseExtensionConfig.extend({
  addNodeView() {
    return ReactNodeViewRenderer(
      (props: NodeViewProps) => {
        const render = getPlusEditorRenderers().database;
        return (
          <NodeViewWrapper>
            {render ? render(toViewProps<TPlusDatabaseAttributes>(props)) : <Fallback label="Base de données" />}
          </NodeViewWrapper>
        );
      },
      {
        // La base a ses propres clics, saisies et glisser-déposer (cartes du tableau en colonnes) :
        // l'éditeur de la page ignore les événements qui viennent de l'intérieur du bloc. Le bloc
        // se déplace par la poignée latérale de l'éditeur.
        stopEvent: () => true,
      }
    );
  },
});

export const PlusMermaidExtension = PlusMermaidExtensionConfig.extend({
  // Avant le bloc de code de Plane : « ```mermaid » crée ce bloc, pas un bloc de code.
  priority: 110,

  addNodeView() {
    return ReactNodeViewRenderer(PlusMermaidBlock);
  },

  addInputRules() {
    return [
      textblockTypeInputRule({ find: /^```mermaid[\s\n]$/, type: this.type }),
      textblockTypeInputRule({ find: /^~~~mermaid[\s\n]$/, type: this.type }),
    ];
  },

  addKeyboardShortcuts() {
    return {
      // Sortir du bloc : un paragraphe après le diagramme.
      "Mod-Enter": ({ editor }) => {
        const { $from } = editor.state.selection;
        if ($from.parent.type !== this.type) return false;
        const after = $from.after();
        return editor
          .chain()
          .insertContentAt(after, { type: "paragraph" })
          .setTextSelection(after + 1)
          .run();
      },
    };
  },

  addProseMirrorPlugins() {
    const mermaidType = this.type;
    return [
      // Un bloc de code dont la langue devient « mermaid » (collage, autre éditeur) devient un diagramme.
      new Plugin({
        key: new PluginKey("plusMermaidFromCodeBlock"),
        appendTransaction: (transactions, _oldState, newState) => {
          if (!transactions.some((transaction) => transaction.docChanged)) return null;
          const tr = newState.tr;
          newState.doc.descendants((node, position) => {
            if (node.type.name === CORE_EXTENSIONS.CODE_BLOCK && node.attrs.language === PLUS_MERMAID_LANGUAGE) {
              tr.setNodeMarkup(position, mermaidType, {});
            }
          });
          return tr.docChanged ? tr : null;
        },
      }),
    ];
  },
});

/** Extensions à ajouter à l'éditeur de document (pages). */
export const getPlusDocumentExtensions = (): AnyExtension[] => [
  PlusWorkItemEmbedExtension,
  PlusDrawioExtension,
  PlusMermaidExtension,
  PlusDatabaseExtension,
];

/** Commandes « / » : insérer une tâche, insérer un diagramme. */
export const getPlusSlashCommandOptions = (): TSlashCommandAdditionalOption[] => {
  const renderers = getPlusEditorRenderers();
  const options: TSlashCommandAdditionalOption[] = [];
  if (renderers.workItem) {
    options.push({
      commandKey: "issue-embed",
      key: "plus-work-item",
      title: "Tâche",
      description: "Intégrer une tâche (état, priorité, responsables en direct)",
      searchTerms: ["tache", "tâche", "work item", "issue", "ticket"],
      icon: <AddWorkItemOutline className="size-3.5" />,
      command: ({ editor, range }: CommandProps) => {
        const chain = editor.chain().focus();
        if (range) chain.deleteRange(range);
        chain.insertContent({ type: CORE_EXTENSIONS.WORK_ITEM_EMBED, attrs: { id: newId() } }).run();
      },
      section: "general",
      pushAfter: "image",
    });
  }
  if (renderers.drawio) {
    options.push({
      commandKey: "plus-drawio",
      key: "plus-drawio",
      title: "Diagramme Draw.io",
      description: "Dessiner un schéma avec diagrams.net",
      searchTerms: ["drawio", "draw.io", "diagramme", "schema", "schéma", "diagrams.net"],
      icon: <StackLayersTwoOutline className="size-3.5" />,
      command: ({ editor, range }: CommandProps) => {
        const chain = editor.chain().focus();
        if (range) chain.deleteRange(range);
        chain.insertContent({ type: PLUS_DRAWIO_NODE, attrs: { id: newId() } }).run();
      },
      section: "general",
      pushAfter: "issue-embed",
    });
  }
  options.push({
    commandKey: "plus-mermaid",
    key: "plus-mermaid",
    title: "Diagramme Mermaid",
    description: "Schéma décrit en texte : flowchart, séquence, Gantt…",
    searchTerms: ["mermaid", "diagramme", "schema", "schéma", "flowchart", "sequence", "séquence", "gantt"],
    icon: <HierarchyOutline className="size-3.5" />,
    command: ({ editor, range }: CommandProps) => {
      const chain = editor.chain().focus();
      if (range) chain.deleteRange(range);
      chain
        .insertContent({ type: PLUS_MERMAID_NODE, content: [{ type: "text", text: PLUS_MERMAID_SAMPLE }] })
        .command(({ tr }) => {
          // Curseur à la fin du source du bloc inséré, qui s'ouvre en mode « Source ».
          let end = -1;
          tr.doc.nodesBetween(0, tr.selection.from, (node, position) => {
            if (node.type.name === PLUS_MERMAID_NODE) end = position + node.nodeSize - 1;
          });
          if (end >= 0) tr.setSelection(TextSelection.create(tr.doc, end));
          return true;
        })
        .run();
    },
    section: "general",
    pushAfter: renderers.drawio ? "plus-drawio" : "code",
  });
  if (renderers.database) {
    options.push({
      commandKey: "plus-database",
      key: "plus-database",
      title: "Base de données",
      description: "Tableau typé : colonnes, tri, filtres, vue en colonnes",
      searchTerms: ["base", "base de données", "database", "tableau", "table", "notion", "kanban"],
      icon: <TableOutline className="size-3.5" />,
      command: ({ editor, range }: CommandProps) => {
        const id = newId();
        markFreshPlusDatabaseBlock(id);
        const chain = editor.chain().focus();
        if (range) chain.deleteRange(range);
        chain.insertContent({ type: PLUS_DATABASE_NODE, attrs: { id } }).run();
      },
      section: "general",
      pushAfter: "plus-mermaid",
    });
  }
  return options;
};
