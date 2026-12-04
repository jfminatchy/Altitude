/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : nœud « diagramme Mermaid » d'une page, sans rendu (schéma partagé avec le serveur temps
 * réel, pour que la conversion HTML ↔ Yjs garde les diagrammes).
 *
 * Le source du diagramme est le texte du nœud, comme un bloc de code : il se modifie à plusieurs en
 * direct. En HTML, le nœud reste un bloc de code standard, lisible par l'API et les outils :
 *   <pre data-type="mermaid"><code class="language-mermaid">flowchart LR …</code></pre>
 * Un bloc de code `language-mermaid` venu de l'API (sans data-type) devient aussi ce nœud.
 */

import { mergeAttributes, Node } from "@tiptap/core";

export const PLUS_MERMAID_NODE = "plusMermaid";
export const PLUS_MERMAID_LANGUAGE = "mermaid";

/** Modèle inséré par la commande « / » (le bloc s'ouvre alors en mode « Source »). */
export const PLUS_MERMAID_SAMPLE = `flowchart LR
  A[Début] --> B{Validé ?}
  B -->|Oui| C[Publier]
  B -->|Non| D[Corriger]
  D --> B`;

/** Le bloc <pre> contient-il un diagramme Mermaid ? */
export const isMermaidPre = (element: HTMLElement): boolean => {
  if (element.getAttribute("data-type") === PLUS_MERMAID_LANGUAGE) return true;
  const code = element.firstElementChild;
  if (!code || code.tagName.toLowerCase() !== "code") return false;
  return code.classList.contains(`language-${PLUS_MERMAID_LANGUAGE}`);
};

export const PlusMermaidExtensionConfig = Node.create({
  name: PLUS_MERMAID_NODE,
  group: "block",
  content: "text*",
  marks: "",
  code: true,
  defining: true,

  parseHTML() {
    return [
      {
        tag: "pre",
        preserveWhitespace: "full",
        // Avant le bloc de code de Plane (priorité 50), qui prend tous les autres <pre>.
        priority: 60,
        getAttrs: (element) => (isMermaidPre(element) ? {} : false),
      },
    ];
  },

  renderHTML({ HTMLAttributes }) {
    return [
      "pre",
      mergeAttributes(HTMLAttributes, { "data-type": PLUS_MERMAID_LANGUAGE }),
      ["code", { class: `language-${PLUS_MERMAID_LANGUAGE}` }, 0],
    ];
  },
});
