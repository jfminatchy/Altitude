/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.5, 2.6, 4.3 : Réglages de l'espace > Modèles (route déclarée dans app/routes/extended.ts).
 *
 * La page est rattachée au cadre commun des réglages et affiche elle-même la barre latérale de
 * l'espace : le cadre des réglages de l'espace filtre les pages sur une liste fixe de Plane.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
import { mutate as globalMutate } from "swr";
import { Button } from "@makeplane/propel/components/button";
import { TemplatesOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { CreateProjectModal } from "@/components/project/create-project-modal";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { WorkspaceSettingsSidebarRoot } from "@/components/settings/workspace/sidebar";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { inputClass } from "../template-dialog";
import { plusTemplateService } from "../service";
import { PlusSettingsHeader } from "../settings-header";
import { PlusTemplatesList, swrKey } from "../templates-list";

const SaveProjectAsTemplate = observer(function SaveProjectAsTemplate(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { joinedProjectIds, getProjectById } = useProject();
  const [projectId, setProjectId] = useState("");
  const [name, setName] = useState("");
  const [withItems, setWithItems] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const save = async () => {
    if (!projectId) return;
    setIsSaving(true);
    try {
      const project = getProjectById(projectId);
      const template = await plusTemplateService.saveProjectAsTemplate(
        workspaceSlug,
        projectId,
        name.trim() || project?.name || "Modèle de projet",
        withItems
      );
      await globalMutate(swrKey(workspaceSlug, null, "project"));
      setToast({ type: "success", title: `Modèle « ${template.name} » créé` });
      setName("");
      setProjectId("");
    } catch (error) {
      setToast({ type: "error", title: "Modèle non créé", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-1 p-4">
      <p className="text-body-sm-medium text-primary">Enregistrer un projet comme modèle</p>
      <p className="text-body-xs-regular text-tertiary">
        Reprend ses états, libellés, modules, fuseau horaire et fonctions activées ; ses tâches si vous le demandez.
      </p>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-[1fr_1fr_auto]">
        <select
          aria-label="Projet à enregistrer comme modèle"
          className={inputClass}
          value={projectId}
          onChange={(e) => setProjectId(e.target.value)}
        >
          <option value="">Choisir un projet…</option>
          {joinedProjectIds.map((id) => (
            <option key={id} value={id}>
              {getProjectById(id)?.name}
            </option>
          ))}
        </select>
        <input
          aria-label="Nom du modèle"
          className={inputClass}
          value={name}
          placeholder="Nom du modèle (par défaut : celui du projet)"
          onChange={(e) => setName(e.target.value)}
        />
        <Button
          stretch="auto"
          variant="primary"
          size="md"
          label={isSaving ? "Enregistrement…" : "Enregistrer"}
          loading={isSaving}
          disabled={!projectId}
          onClick={() => void save()}
        />
      </div>
      <label className="flex items-center gap-2 text-body-sm-regular text-primary">
        <input type="checkbox" checked={withItems} onChange={(e) => setWithItems(e.target.checked)} />
        Reprendre aussi les tâches (sans responsables ni dates), comme tâches de départ
      </label>
    </div>
  );
});

function PlusWorkspaceTemplatesPage() {
  const { workspaceSlug = "" } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const [projectTemplateId, setProjectTemplateId] = useState<string | null>(null);
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const isMember = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );

  return (
    <div className="inset-y-0 flex h-full w-full flex-row">
      <div className="relative flex size-full">
        <div className="hidden h-full md:block">
          <WorkspaceSettingsSidebarRoot />
        </div>
        {workspaceUserInfo && !isMember ? (
          <NotAuthorizedView section="settings" className="h-auto" />
        ) : (
          <SettingsContentWrapper header={<PlusSettingsHeader label="Modèles" icon={TemplatesOutline} />}>
            <PageHead title="Modèles" />
            <section className="w-full">
              <SettingsHeading
                title="Modèles de l'espace de travail"
                description="Proposés dans tous les projets de l'espace. Chaque projet peut aussi avoir ses propres modèles (Réglages du projet > Modèles)."
              />
              <div className="mt-6 flex flex-col gap-10">
                <PlusTemplatesList
                  workspaceSlug={workspaceSlug}
                  projectId={null}
                  type="project"
                  title="Modèles de projets"
                  description="Proposés dans la fenêtre « Nouveau projet » : états, libellés, fonctions, modules et tâches de départ."
                  canManage={isAdmin}
                  onUseProjectTemplate={(t) => setProjectTemplateId(t.id)}
                />
                {isAdmin && <SaveProjectAsTemplate workspaceSlug={workspaceSlug} />}
                <PlusTemplatesList
                  workspaceSlug={workspaceSlug}
                  projectId={null}
                  type="work_item"
                  title="Modèles de tâches"
                  description="Proposés dans la fenêtre « Nouvelle tâche » de tous les projets. États et libellés désignés par leur nom."
                  canManage={isAdmin}
                />
                <PlusTemplatesList
                  workspaceSlug={workspaceSlug}
                  projectId={null}
                  type="page"
                  title="Modèles de pages"
                  description="Proposés par le bouton « Depuis un modèle » de la liste des pages de tous les projets."
                  canManage={isAdmin}
                />
              </div>
            </section>
          </SettingsContentWrapper>
        )}
      </div>
      <CreateProjectModal
        isOpen={!!projectTemplateId}
        onClose={() => setProjectTemplateId(null)}
        workspaceSlug={workspaceSlug}
        templateId={projectTemplateId ?? undefined}
      />
    </div>
  );
}

export default observer(PlusWorkspaceTemplatesPage);
