/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : le serveur temps réel garde les diagrammes Mermaid d'une page.
 *
 * Une page créée ou modifiée par l'API arrive en HTML : le bloc de code `language-mermaid` doit devenir
 * un bloc « diagramme Mermaid » du document Yjs, et ressortir en bloc de code lisible par l'API.
 */

import { describe, expect, it } from "vitest";
import {
  getAllDocumentFormatsFromDocumentEditorBinaryData,
  getBinaryDataFromDocumentEditorHTMLString,
} from "@plane/editor/server";

// HTML tel que l'API l'envoie (validate_html_content échappe « > » et « < » dans le texte).
const FLOWCHART = "flowchart LR\n  A[Demande] --&gt; B{Validée ?}\n  B --&gt;|Oui| C[Livraison]";
const SEQUENCE = "sequenceDiagram\n  Client-&gt;&gt;API: PUT /pages\n  API--&gt;&gt;Client: 200";

type TNode = { type?: string; attrs?: Record<string, unknown>; content?: { text?: string }[] };

const convert = (html: string) =>
  getAllDocumentFormatsFromDocumentEditorBinaryData(getBinaryDataFromDocumentEditorHTMLString(html), true);

describe("bloc diagramme Mermaid", () => {
  it("un bloc de code language-mermaid venu de l'API devient un diagramme, et le reste au retour", () => {
    const { contentHTML, contentJSON } = convert(
      `<p>Avant</p><pre><code class="language-mermaid">${FLOWCHART}</code></pre>` +
        `<pre><code class="language-mermaid">${SEQUENCE}</code></pre><pre><code class="language-js">let a;</code></pre>`
    );
    const nodes = ((contentJSON as { content?: TNode[] }).content ?? []).map((n) => n.type);
    expect(nodes).toEqual(["paragraph", "plusMermaid", "plusMermaid", "codeBlock"]);
    const flowchart = (contentJSON as { content: TNode[] }).content[1];
    expect(flowchart.content?.[0]?.text).toBe("flowchart LR\n  A[Demande] --> B{Validée ?}\n  B -->|Oui| C[Livraison]");
    expect(contentHTML).toContain(`<pre data-type="mermaid"><code class="language-mermaid">${FLOWCHART}</code></pre>`);
    expect(contentHTML).toContain(`<code class="language-mermaid">${SEQUENCE}</code>`);
    expect(contentHTML).toContain('<code class="language-js">let a;</code>');
  });

  it("relit son propre HTML à l'identique", () => {
    const first = convert(`<pre data-type="mermaid"><code class="language-mermaid">${FLOWCHART}</code></pre>`);
    const second = convert(first.contentHTML);
    expect(second.contentHTML).toBe(first.contentHTML);
    expect(second.contentJSON).toEqual(first.contentJSON);
  });
});
