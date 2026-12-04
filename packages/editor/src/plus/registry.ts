/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : rendus des blocs ajoutés à l'éditeur de pages.
 *
 * Le front (apps/web/plus/editor/register.ts) enregistre une fois ses composants React ; l'éditeur de
 * document les utilise partout (page en édition, aperçu d'une version). Sans enregistrement, les blocs
 * ne sont pas proposés et ceux déjà présents s'affichent comme un simple encadré.
 */

import type { ReactNode } from "react";
import type { TPlusDatabaseAttributes } from "./database-config";
import type { TPlusDrawioAttributes } from "./drawio-config";

export type TPlusNodeViewProps<TAttributes> = {
  attrs: TAttributes;
  editable: boolean;
  selected: boolean;
  updateAttributes: (attributes: Partial<TAttributes>) => void;
  deleteNode: () => void;
};

export type TPlusWorkItemAttributes = {
  id: string | undefined;
  entity_identifier: string | undefined;
  project_identifier: string | undefined;
  workspace_identifier: string | undefined;
  entity_name: string | undefined;
};

export type TPlusEditorRenderers = {
  workItem?: (props: TPlusNodeViewProps<TPlusWorkItemAttributes>) => ReactNode;
  drawio?: (props: TPlusNodeViewProps<TPlusDrawioAttributes>) => ReactNode;
  database?: (props: TPlusNodeViewProps<TPlusDatabaseAttributes>) => ReactNode;
};

let renderers: TPlusEditorRenderers = {};

export const registerPlusEditorRenderers = (value: TPlusEditorRenderers) => {
  renderers = { ...renderers, ...value };
};

export const getPlusEditorRenderers = (): TPlusEditorRenderers => renderers;

// Lot 12 : blocs « base de données » insérés par la commande « / » dans CET onglet. Seul ce bloc crée
// sa base à l'affichage ; les autres personnes qui éditent la page voient le bloc vide sans rien créer.
const freshDatabaseBlocks = new Set<string>();

export const markFreshPlusDatabaseBlock = (blockId: string) => freshDatabaseBlocks.add(blockId);

/** Vrai une seule fois pour un bloc inséré par la commande « / » dans cet onglet. */
export const takeFreshPlusDatabaseBlock = (blockId: string | null | undefined): boolean =>
  !!blockId && freshDatabaseBlocks.delete(blockId);
