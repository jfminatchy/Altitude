/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.12 et 1.13 : en-têtes (fil d'Ariane) des vues d'ensemble du projet et du module.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { ModuleOutline, OverviewOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { useProjectCrumbProps } from "@/components/breadcrumbs/use-project-crumb-props";
import { useModule } from "@/hooks/store/use-module";
import { useProject } from "@/hooks/store/use-project";

export const PlusProjectOverviewHeader = observer(function PlusProjectOverviewHeader() {
  const { workspaceSlug, projectId } = useParams();
  const projectCrumb = useProjectCrumbProps(workspaceSlug?.toString(), projectId?.toString());
  const { loader } = useProject();
  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs
            workspaceSlug={workspaceSlug?.toString()}
            projectId={projectId?.toString()}
            {...projectCrumb}
          />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Vue d'ensemble"
                href={`/${workspaceSlug}/projects/${projectId}/overview`}
                icon={<OverviewOutline className="h-4 w-4 text-tertiary" />}
                isLast
              />
            }
            isLast
          />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});

export const PlusModuleOverviewHeader = observer(function PlusModuleOverviewHeader() {
  const { workspaceSlug, projectId, moduleId } = useParams();
  const projectCrumb = useProjectCrumbProps(workspaceSlug?.toString(), projectId?.toString());
  const { loader } = useProject();
  const { getModuleById } = useModule();
  const module = moduleId ? getModuleById(moduleId.toString()) : undefined;
  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs
            workspaceSlug={workspaceSlug?.toString()}
            projectId={projectId?.toString()}
            {...projectCrumb}
          />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Modules"
                href={`/${workspaceSlug}/projects/${projectId}/modules`}
                icon={<ModuleOutline className="h-4 w-4 text-tertiary" />}
              />
            }
          />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label={module?.name ?? "Module"}
                href={`/${workspaceSlug}/projects/${projectId}/modules/${moduleId}`}
              />
            }
          />
          <Breadcrumbs.Item component={<BreadcrumbLink label="Vue d'ensemble" isLast />} isLast />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});
