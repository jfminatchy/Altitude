/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.3 : « Enregistrer comme modèle » dans le menu « … » d'une page de projet.
 * Branché dans components/pages/dropdowns/actions.tsx.
 */

import { useParams } from "next/navigation";
import { TemplatesOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { setToast } from "@plane/blocks/toast";
import { useUserPermissions } from "@/hooks/store/user";
import { plusTemplateService } from "./service";

type TPageLike = { id?: string; archived_at?: string | null };

export const usePlusPageMenuItems = <T extends TContextMenuItem>(page: TPageLike): T[] => {
  const { workspaceSlug, projectId } = useParams();
  const { allowPermissions } = useUserPermissions();
  const slug = workspaceSlug?.toString() ?? "";
  const project = projectId?.toString() ?? "";
  const isProjectAdmin =
    !!project && allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, slug, project);
  if (!isProjectAdmin || !page.id || page.archived_at) return [];

  const save = async () => {
    try {
      const template = await plusTemplateService.savePageAsTemplate(slug, project, page.id as string);
      setToast({
        type: "success",
        title: `Modèle « ${template.name} » créé`,
        message: "Proposé par « Depuis un modèle » dans la liste des pages.",
      });
    } catch (error) {
      setToast({ type: "error", title: "Modèle non créé", message: (error as Error).message });
    }
  };

  // La clé n'appartient pas à la liste des actions de Plane : l'élément est ajouté après elles.
  return [
    {
      key: "plus-save-as-template",
      title: "Enregistrer comme modèle",
      icon: TemplatesOutline,
      action: () => void save(),
    },
  ] as unknown as T[];
};
