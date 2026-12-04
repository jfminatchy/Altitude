/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : affichage d'un bloc « diagramme Mermaid » dans l'éditeur de pages.
 *
 * Deux modes quand la page est modifiable : « Aperçu » (le diagramme) et « Source » (le texte, avec
 * l'aperçu dessous). En lecture seule (page verrouillée, droits en lecture, aperçu d'une version) :
 * le diagramme seul. Le source reste le contenu du nœud (NodeViewContent), toujours monté pour que
 * l'édition à plusieurs fonctionne ; il est seulement masqué en mode aperçu.
 */

import { NodeViewContent, NodeViewWrapper } from "@tiptap/react";
import type { NodeViewProps } from "@tiptap/react";
import { useEffect, useState } from "react";
import { PLUS_MERMAID_SAMPLE } from "./mermaid-config";
import { isDarkTheme, renderMermaid } from "./mermaid-render";
import type { TMermaidResult } from "./mermaid-render";

type TMode = "preview" | "source";

const RENDER_DELAY_MS = 300;

/** Suit le thème clair ou sombre de l'application. */
const useDarkTheme = (): boolean => {
  const [dark, setDark] = useState(isDarkTheme);
  useEffect(() => {
    const observer = new MutationObserver(() => setDark(isDarkTheme()));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
    return () => observer.disconnect();
  }, []);
  return dark;
};

function Diagram(props: { source: string; dark: boolean; onEdit?: () => void }) {
  const { source, dark, onEdit } = props;
  const [result, setResult] = useState<TMermaidResult | null>(null);

  useEffect(() => {
    if (!source.trim()) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      void (async () => {
        const value = await renderMermaid(source, dark);
        if (!cancelled) setResult(value);
      })();
    }, RENDER_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [source, dark]);

  if (!source.trim()) {
    return <p className="text-body-xs-regular text-tertiary">Diagramme vide : écrivez son source Mermaid.</p>;
  }
  if (result === null) {
    return <p className="text-body-xs-regular text-tertiary">Affichage du diagramme…</p>;
  }
  if (result.error !== undefined) {
    return (
      <div role="alert" className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2">
        <p className="text-body-xs-medium text-danger-primary">Le diagramme Mermaid contient une erreur.</p>
        <pre className="mt-1 text-caption-sm-regular whitespace-pre-wrap text-secondary">{result.error}</pre>
      </div>
    );
  }
  return (
    <div
      className="flex justify-center overflow-x-auto [&_svg]:h-auto [&_svg]:max-w-full"
      onDoubleClick={onEdit}
      // SVG produit par Mermaid en securityLevel "strict" (voir mermaid-render.ts).
      dangerouslySetInnerHTML={{ __html: result.svg }}
    />
  );
}

const tabClass = (active: boolean) =>
  `rounded px-2 py-0.5 text-caption-sm-medium ${active ? "bg-layer-1 text-primary" : "text-tertiary hover:text-secondary"}`;

export function PlusMermaidBlock(props: NodeViewProps) {
  const { editor, node, getPos } = props;
  const editable = editor.isEditable;
  const source = node.textContent;
  const dark = useDarkTheme();
  const [mode, setMode] = useState<TMode>(() =>
    editable && (!source.trim() || source === PLUS_MERMAID_SAMPLE) ? "source" : "preview"
  );
  const showSource = editable && mode === "source";

  // Le curseur qui entre dans le bloc (flèches, clic sur « Source ») ouvre le source.
  useEffect(() => {
    if (!editable) return;
    const onSelection = () => {
      const position = typeof getPos === "function" ? getPos() : undefined;
      if (typeof position !== "number") return;
      const { from, to } = editor.state.selection;
      if (from > position && to < position + node.nodeSize) setMode("source");
    };
    // Bloc inséré par la commande « / » : le curseur y est déjà.
    onSelection();
    editor.on("selectionUpdate", onSelection);
    return () => {
      editor.off("selectionUpdate", onSelection);
    };
  }, [editor, editable, getPos, node.nodeSize]);

  const openSource = () => {
    setMode("source");
    const position = typeof getPos === "function" ? getPos() : undefined;
    if (typeof position === "number")
      editor
        .chain()
        .focus()
        .setTextSelection(position + 1)
        .run();
  };

  return (
    <NodeViewWrapper className="plus-mermaid-block my-2 rounded-lg border border-subtle bg-layer-2" data-mode={mode}>
      {editable && (
        <div contentEditable={false} className="flex items-center gap-1 border-b border-subtle px-2 py-1 select-none">
          <span className="mr-auto text-caption-sm-medium text-tertiary">Mermaid</span>
          <button type="button" className={tabClass(mode === "preview")} onClick={() => setMode("preview")}>
            Aperçu
          </button>
          <button type="button" className={tabClass(mode === "source")} onClick={openSource}>
            Source
          </button>
        </div>
      )}
      <pre className={showSource ? "m-0 rounded-none bg-layer-3 p-3 text-primary" : "hidden"}>
        <NodeViewContent<"code"> as="code" className="whitespace-pre-wrap" spellCheck={false} />
      </pre>
      <div contentEditable={false} className="p-3">
        <Diagram source={source} dark={dark} onEdit={editable ? openSource : undefined} />
      </div>
    </NodeViewWrapper>
  );
}
