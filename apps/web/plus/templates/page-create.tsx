/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.3 : « Depuis un modèle » à côté du bouton « Add page » de la liste des pages.
 * Branché dans app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/pages/(list)/header.tsx.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { setToast } from "@plane/blocks/toast";
import { useAppRouter } from "@/hooks/use-app-router";
import { plusTemplateService } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
};

export const PlusPageTemplateMenu = observer(function PlusPageTemplateMenu(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const [isCreating, setIsCreating] = useState(false);
  const { data: templates } = useSWR(workspaceSlug && projectId ? `PLUS_PAGE_TEMPLATES_${projectId}` : null, () =>
    plusTemplateService.listProjectTemplates(workspaceSlug, projectId, "page", true)
  );
  const published = (templates ?? []).filter((t) => t.is_published);
  if (published.length === 0) return null;

  const create = async (templateId: string) => {
    setIsCreating(true);
    try {
      const page = await plusTemplateService.usePageTemplate(workspaceSlug, projectId, templateId);
      router.push(`/${workspaceSlug}/projects/${projectId}/pages/${page.id}`);
    } catch (error) {
      setToast({ type: "error", title: "Page non créée", message: (error as Error).message });
    } finally {
      setIsCreating(false);
    }
  };

  return (
    <Menu>
      <MenuTrigger
        render={
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label={isCreating ? "Création…" : "Depuis un modèle"}
            loading={isCreating}
          />
        }
      />
      <MenuContent>
        {published.map((t) => (
          <MenuItem
            key={t.id}
            label={t.name}
            description={t.short_description || (t.project ? undefined : "Modèle de l'espace de travail")}
            onClick={() => void create(t.id)}
          />
        ))}
      </MenuContent>
    </Menu>
  );
});
