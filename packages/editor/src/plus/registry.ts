/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : rendus des blocs ajoutés à l'éditeur de pages.
 *
 * Le front (apps/web/plus/editor/register.ts) enregistre une fois ses composants React ; l'éditeur de
 * document les utilise partout (page en édition, aperçu d'une version). Sans enregistrement, les blocs
 * ne sont pas proposés et ceux déjà présents s'affichent comme un simple encadré.
 */

import type { ReactNode } from "react";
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
};

let renderers: TPlusEditorRenderers = {};

export const registerPlusEditorRenderers = (value: TPlusEditorRenderers) => {
  renderers = { ...renderers, ...value };
};

export const getPlusEditorRenderers = (): TPlusEditorRenderers => renderers;
