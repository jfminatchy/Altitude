/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : bloc « diagramme Mermaid » (schéma, HTML, conversion depuis un bloc de code, rendu).
 */

import { Editor, generateHTML, generateJSON } from "@tiptap/core";
import { StarterKit } from "@tiptap/starter-kit";
import { afterEach, describe, expect, it } from "vitest";
import { CodeBlock } from "@/extensions/code/code-block";
import { PlusMermaidExtension } from "../extensions";
import { PLUS_MERMAID_NODE, PlusMermaidExtensionConfig } from "../mermaid-config";
import { renderMermaid } from "../mermaid-render";

const SOURCE = "flowchart LR\n  A[Début] --> B{Validé ?}\n  B -->|Oui| C";
// HTML tel que l'API le produit (texte échappé). L'analyseur HTML de happy-dom duplique un « --> » brut.
const escaped = (text: string) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const base = StarterKit.configure({ codeBlock: false });
const schemaExtensions = [base, CodeBlock, PlusMermaidExtensionConfig];

describe("PlusMermaidExtensionConfig (schéma partagé avec le serveur temps réel)", () => {
  it("lit un bloc de code language-mermaid venu de l'API, et garde les autres blocs de code", () => {
    const html = `<pre><code class="language-mermaid">${escaped(SOURCE)}</code></pre><pre><code class="language-js">let a;</code></pre>`;
    const json = generateJSON(html, schemaExtensions);
    expect(json.content[0].type).toBe(PLUS_MERMAID_NODE);
    expect(json.content[0].content[0].text).toBe(SOURCE);
    expect(json.content[1].type).toBe("codeBlock");
    expect(json.content[1].attrs.language).toBe("js");
  });

  it("produit un bloc de code lisible par l'API, relu à l'identique", () => {
    const json = generateJSON(`<pre data-type="mermaid"><code>${escaped(SOURCE)}</code></pre>`, schemaExtensions);
    const html = generateHTML(json, schemaExtensions);
    expect(html).toBe(`<pre data-type="mermaid"><code class="language-mermaid">${escaped(SOURCE)}</code></pre>`);
    expect(generateJSON(html, schemaExtensions)).toEqual(json);
  });

  it("n'interprète pas le source comme du HTML", () => {
    const json = generateJSON(
      '<pre><code class="language-mermaid">flowchart LR\n  A["&lt;img src=x onerror=alert(1)&gt;"]</code></pre>',
      schemaExtensions
    );
    expect(json.content[0].content[0].text).toContain("<img src=x onerror=alert(1)>");
    expect(generateHTML(json, schemaExtensions)).not.toContain("<img");
  });
});

describe("PlusMermaidExtension (éditeur)", () => {
  let editor: Editor | undefined;
  afterEach(() => editor?.destroy());

  const createEditor = (content: object | string) => {
    editor = new Editor({
      // Sans la vue React : on vérifie le schéma, les règles et la conversion.
      extensions: [base, CodeBlock, PlusMermaidExtension.extend({ addNodeView: null })],
      content,
    });
    return editor;
  };

  it("transforme un bloc de code dont la langue devient « mermaid »", () => {
    const instance = createEditor("<p>texte</p>");
    instance.commands.setContent(
      {
        type: "doc",
        content: [{ type: "codeBlock", attrs: { language: "mermaid" }, content: [{ type: "text", text: SOURCE }] }],
      },
      { emitUpdate: true }
    );
    instance.commands.insertContentAt(instance.state.doc.content.size, "<p>suite</p>");
    const first = instance.state.doc.firstChild;
    expect(first?.type.name).toBe(PLUS_MERMAID_NODE);
    expect(first?.textContent).toBe(SOURCE);
  });

  it("garde un bloc de code ordinaire", () => {
    const instance = createEditor('<pre><code class="language-python">print(1)</code></pre>');
    instance.commands.insertContentAt(instance.state.doc.content.size, "<p>suite</p>");
    expect(instance.state.doc.firstChild?.type.name).toBe("codeBlock");
  });
});

describe("renderMermaid", () => {
  it("renvoie un message lisible pour une erreur de syntaxe, sans lever d'exception", async () => {
    const result = await renderMermaid("flowchart LR\n  A -->", false);
    expect(result.svg).toBeUndefined();
    expect(result.error).toMatch(/error|erreur/i);
  });
});
