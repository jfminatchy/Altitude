/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 5 (1.11) : état partagé du tracé d'une dépendance dans le Gantt.
 *
 * La poignée d'une barre (gantt-dependency-handle) démarre le tracé ; la couche des flèches
 * (gantt-dependencies) dessine le trait provisoire et crée la dépendance au lâcher.
 */

import { action, makeObservable, observable } from "mobx";

class PlusDependencyDrag {
  /** Tâche d'où part le trait (celle qui bloque), ou null hors tracé. */
  sourceId: string | null = null;
  /** Position du pointeur, en coordonnées de la fenêtre. */
  pointer: { x: number; y: number } = { x: 0, y: 0 };
  /** Barre survolée pendant le tracé (cible possible). */
  hoverId: string | null = null;

  constructor() {
    makeObservable(this, {
      sourceId: observable.ref,
      pointer: observable.ref,
      hoverId: observable.ref,
      start: action,
      move: action,
      stop: action,
    });
  }

  start = (sourceId: string, x: number, y: number) => {
    this.sourceId = sourceId;
    this.pointer = { x, y };
    this.hoverId = null;
  };

  move = (x: number, y: number) => {
    this.pointer = { x, y };
    this.hoverId = blockIdAt(x, y, this.sourceId);
  };

  stop = () => {
    this.sourceId = null;
    this.hoverId = null;
  };
}

/** Identifiant de la barre du Gantt sous le point donné (élément `gantt-block-<id>` de Plane). */
export const blockIdAt = (x: number, y: number, excludeId?: string | null): string | null => {
  const element = document.elementFromPoint(x, y)?.closest<HTMLElement>("[id^='gantt-block-']");
  const id = element?.id.replace("gantt-block-", "") ?? null;
  return id && id !== excludeId ? id : null;
};

export const plusDependencyDrag = new PlusDependencyDrag();
