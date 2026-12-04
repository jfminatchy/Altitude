/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 2 : entrées « Modèles » et « Tâches récurrentes » des barres latérales de réglages.
 * Branché dans components/settings/project/sidebar/item-categories.tsx et
 * components/settings/workspace/sidebar/item-categories.tsx ; routes dans app/routes/extended.ts.
 */

import { observer } from "mobx-react";
import { usePathname } from "next/navigation";
import { useParams } from "react-router";
import { List } from "@makeplane/propel/components/list";
import { RecurringWorkItemsOutline, TemplatesOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { SettingsSidebarItem } from "@/components/settings/sidebar/item";
import { SettingsSidebarSectionHeading } from "@/components/settings/sidebar/section-heading";
import { useUserPermissions } from "@/hooks/store/user";

const SECTION = "Modèles et récurrence";

export const PlusProjectSettingsNav = observer(function PlusProjectSettingsNav(props: { projectId: string }) {
  const { projectId } = props;
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  const canSee = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  if (!canSee) return null;
  const base = `/${workspaceSlug}/settings/projects/${projectId}`;
  const items = [
    { key: "templates", label: "Modèles", href: `${base}/templates/`, icon: TemplatesOutline },
    { key: "recurring", label: "Tâches récurrentes", href: `${base}/recurring/`, icon: RecurringWorkItemsOutline },
  ];

  return (
    <div className="shrink-0 py-3 last:pb-0">
      <SettingsSidebarSectionHeading>{SECTION}</SettingsSidebarSectionHeading>
      <List gap="px" role="toolbar" aria-label={SECTION}>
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

export const PlusWorkspaceSettingsNav = observer(function PlusWorkspaceSettingsNav() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  const canSee = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );
  if (!canSee) return null;
  const href = `/${workspaceSlug}/settings/templates/`;

  return (
    <div className="shrink-0 py-3 last:pb-0">
      <SettingsSidebarSectionHeading>{SECTION}</SettingsSidebarSectionHeading>
      <List gap="px" role="toolbar" aria-label={SECTION}>
        <SettingsSidebarItem
          as="link"
          href={href}
          isActive={pathname.startsWith(href)}
          icon={TemplatesOutline}
          label="Modèles"
        />
      </List>
    </div>
  );
});
