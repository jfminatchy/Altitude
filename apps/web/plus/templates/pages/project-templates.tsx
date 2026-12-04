/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.5 et 4.3 : Réglages du projet > Modèles (route déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { useParams } from "react-router";
import { TemplatesOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusSettingsHeader } from "../settings-header";
import { PlusTemplatesList } from "../templates-list";

function PlusProjectTemplatesPage() {
  const { workspaceSlug = "", projectId = "" } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentProjectDetails } = useProject();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const isMember = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );

  if (workspaceUserInfo && !isMember) {
    return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<PlusSettingsHeader label="Modèles" icon={TemplatesOutline} />}>
      <PageHead title={currentProjectDetails?.name ? `${currentProjectDetails.name} - Modèles` : undefined} />
      <section className="w-full">
        <SettingsHeading
          title="Modèles"
          description="Des tâches et des pages types, prêtes à l'emploi. Les modèles de l'espace de travail sont aussi proposés dans ce projet."
        />
        <div className="mt-6 flex flex-col gap-10">
          <PlusTemplatesList
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            type="work_item"
            title="Modèles de tâches"
            description="Proposés dans la fenêtre « Nouvelle tâche » (choix « Modèle ») et pour les tâches récurrentes."
            canManage={isAdmin}
          />
          <PlusTemplatesList
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            type="page"
            title="Modèles de pages"
            description="Proposés par le bouton « Depuis un modèle » de la liste des pages."
            canManage={isAdmin}
          />
          {isAdmin && (
            <p className="text-body-xs-regular text-tertiary">
              Astuce : pour un modèle mis en forme, partez d&apos;une tâche existante (menu « … » &gt; « Enregistrer
              comme modèle »).
            </p>
          )}
        </div>
      </section>
    </SettingsContentWrapper>
  );
}

export default observer(PlusProjectTemplatesPage);
