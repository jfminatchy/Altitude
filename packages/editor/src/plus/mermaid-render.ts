/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : rendu SVG d'un diagramme Mermaid.
 *
 * Mermaid n'est chargé (import dynamique) qu'à l'affichage du premier diagramme : les pages sans
 * diagramme ne le téléchargent pas. `securityLevel: "strict"` et étiquettes en texte SVG : le texte
 * du diagramme ne peut injecter ni HTML ni script (clics et liens javascript désactivés).
 */

type TMermaid = (typeof import("mermaid"))["default"];

let loader: Promise<TMermaid> | null = null;
const loadMermaid = (): Promise<TMermaid> => {
  loader ??= import("mermaid").then((module) => module.default);
  return loader;
};

export type TMermaidResult = { svg: string; error?: undefined } | { svg?: undefined; error: string };

let counter = 0;
// Mermaid a une configuration globale (thème) : les rendus passent l'un après l'autre.
let queue: Promise<unknown> = Promise.resolve();

const errorMessage = (error: unknown): string => {
  const message = error instanceof Error ? error.message : String(error);
  return message.trim() || "Diagramme illisible.";
};

/** Rend le source en SVG, ou renvoie le message d'erreur de Mermaid (syntaxe, diagramme inconnu). */
export const renderMermaid = (source: string, dark: boolean): Promise<TMermaidResult> => {
  const run = queue.then(async (): Promise<TMermaidResult> => {
    let mermaid: TMermaid;
    try {
      mermaid = await loadMermaid();
    } catch (error) {
      loader = null;
      return { error: `Mermaid n'a pas pu être chargé : ${errorMessage(error)}` };
    }
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      theme: dark ? "dark" : "default",
      // Étiquettes en texte SVG, pas en HTML : une balise écrite dans le diagramme reste du texte.
      htmlLabels: false,
      flowchart: { htmlLabels: false },
      // Ces réglages ne peuvent pas être changés par une directive %%{init}%% du diagramme.
      secure: ["secure", "securityLevel", "startOnLoad", "maxTextSize", "theme", "htmlLabels", "flowchart"],
    });
    const id = `plus-mermaid-${++counter}`;
    try {
      await mermaid.parse(source);
      const { svg } = await mermaid.render(id, source);
      return { svg };
    } catch (error) {
      return { error: errorMessage(error) };
    } finally {
      // En cas d'erreur, Mermaid peut laisser son élément de travail dans la page.
      document.getElementById(`d${id}`)?.remove();
      document.getElementById(id)?.remove();
    }
  });
  queue = run.catch(() => undefined);
  return run;
};

/** Thème sombre de l'application (next-themes : data-theme="dark", "dark-contrast"…). */
export const isDarkTheme = (): boolean => {
  const root = document.documentElement;
  return (root.getAttribute("data-theme") ?? "").includes("dark") || root.classList.contains("dark");
};
