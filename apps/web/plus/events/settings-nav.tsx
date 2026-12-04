/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 11 : entrées des barres latérales de réglages.
 * - Espace : « Journal d'audit » (administrateurs de l'espace).
 * - Projet : « Règles automatiques » et « GitHub » (administrateurs du projet ; les membres voient les règles).
 * Branché dans components/settings/{workspace,project}/sidebar/item-categories.tsx ; routes dans app/routes/extended.ts.
 */

import { observer } from "mobx-react";
import { usePathname } from "next/navigation";
import { useParams } from "react-router";
import { List } from "@makeplane/propel/components/list";
import { AuditLogsOutline, AutomationsOutline, IntegrationsOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { SettingsSidebarItem } from "@/components/settings/sidebar/item";
import { SettingsSidebarSectionHeading } from "@/components/settings/sidebar/section-heading";
import { useUserPermissions } from "@/hooks/store/user";

export const PlusEventsWorkspaceSettingsNav = observer(function PlusEventsWorkspaceSettingsNav() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  if (!allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug)) return null;
  const href = `/${workspaceSlug}/settings/audit/`;
  const section = "Sécurité";

  return (
    <div className="shrink-0 py-3 last:pb-0">
      <SettingsSidebarSectionHeading>{section}</SettingsSidebarSectionHeading>
      <List gap="px" role="toolbar" aria-label={section}>
        <SettingsSidebarItem
          as="link"
          href={href}
          isActive={pathname.startsWith(href)}
          icon={AuditLogsOutline}
          label="Journal d'audit"
        />
      </List>
    </div>
  );
});

export const PlusEventsProjectSettingsNav = observer(function PlusEventsProjectSettingsNav(props: {
  projectId: string;
}) {
  const { projectId } = props;
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  const isMember = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  if (!isMember) return null;
  const base = `/${workspaceSlug}/settings/projects/${projectId}`;
  const section = "Automatisation et intégrations";
  const items = [
    { key: "rules", label: "Règles automatiques", href: `${base}/rules/`, icon: AutomationsOutline, show: true },
    { key: "github", label: "GitHub", href: `${base}/github/`, icon: IntegrationsOutline, show: isAdmin },
  ].filter((item) => item.show);

  return (
    <div className="shrink-0 py-3 last:pb-0">
      <SettingsSidebarSectionHeading>{section}</SettingsSidebarSectionHeading>
      <List gap="px" role="toolbar" aria-label={section}>
        {items.map((item) => (
          <SettingsSidebarItem
            key={item.key}
            as="link"
            href={item.href}
            isActive={pathname.startsWith(item.href)}
            icon={item.icon}
            label={item.label}
          />
        ))}
      </List>
    </div>
  );
});
