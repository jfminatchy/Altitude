/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 2 : en-tête (fil d'Ariane) des pages de réglages ajoutées.
 */

import type { FC } from "react";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import type { ISvgIcons } from "@plane/blocks/icons";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { SettingsPageHeader } from "@/components/settings/page-header";

export function PlusSettingsHeader(props: { label: string; icon: FC<ISvgIcons> }) {
  const { label, icon: Icon } = props;
  return (
    <SettingsPageHeader
      leftItem={
        <div className="flex items-center gap-2">
          <Breadcrumbs>
            <Breadcrumbs.Item
              component={<BreadcrumbLink label={label} icon={<Icon className="size-4 text-tertiary" />} />}
            />
          </Breadcrumbs>
        </div>
      }
    />
  );
}
