/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 : page « Temps passé » de l'espace (/<espace>/time).
 * Onglets : Mon temps (3.1, 3.2) · Par projet (3.1) · Validation (3.2) · Exports (3.6).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { Tab, Tabs, TabsList, TabsPanel } from "@makeplane/propel/components/tabs";
import { Loader } from "@plane/blocks/skeleton";
import { PlusApprovals } from "./approvals";
import { PlusMyTimesheet } from "./my-timesheet";
import { PlusProjectTimesheet } from "./project-timesheet";
import { plusWorklogService } from "./service";
import { PlusTimeExports } from "./time-exports";

const TABS = ["mine", "project", "approvals", "exports"] as const;
type TTab = (typeof TABS)[number];

export const PlusTimePage = observer(function PlusTimePage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const searchParams = useSearchParams();
  const initial = searchParams.get("tab") as TTab | null;
  const [tab, setTab] = useState<TTab>(initial && TABS.includes(initial) ? initial : "mine");
  const { data: access, mutate } = useSWR(slug ? `PLUS_TIME_ACCESS_${slug}` : null, () =>
    plusWorklogService.access(slug)
  );

  if (!access) {
    return (
      <Loader className="flex flex-col gap-3 p-6">
        <Loader.Item height="40px" />
        <Loader.Item height="240px" />
      </Loader>
    );
  }
  const isAdmin = access.projects.some((p) => p.is_admin);
  const changeTab = (value: TTab) => {
    setTab(value);
    // Garde l'onglet dans l'adresse (lien partageable), sans recharger la page.
    const url = new URL(window.location.href);
    url.searchParams.set("tab", value);
    window.history.replaceState(window.history.state, "", url);
  };

  return (
    <div className="flex h-full w-full flex-col gap-4 overflow-y-auto px-6 py-5">
      <Tabs variant="underline" value={tab} onValueChange={(value) => changeTab(value as TTab)}>
        <TabsList>
          <Tab value="mine" label="Mon temps" />
          {isAdmin && <Tab value="project" label="Par projet" />}
          {isAdmin && (
            <Tab
              value="approvals"
              label={access.pending_approvals ? `Validation (${access.pending_approvals})` : "Validation"}
            />
          )}
          <Tab value="exports" label="Exports" />
        </TabsList>
        <div className="pt-5">
          <TabsPanel value="mine">
            <PlusMyTimesheet workspaceSlug={slug} />
          </TabsPanel>
          {isAdmin && (
            <TabsPanel value="project">
              <PlusProjectTimesheet workspaceSlug={slug} access={access} />
            </TabsPanel>
          )}
          {isAdmin && (
            <TabsPanel value="approvals">
              <PlusApprovals workspaceSlug={slug} onChange={() => void mutate()} />
            </TabsPanel>
          )}
          <TabsPanel value="exports">
            <PlusTimeExports workspaceSlug={slug} access={access} />
          </TabsPanel>
        </div>
      </Tabs>
    </div>
  );
});
