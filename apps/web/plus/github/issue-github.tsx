/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 7.4 : propriété « GitHub » du détail d'une tâche (page et aperçu) : pull requests,
 * branches et commits liés. Affichée seulement si un dépôt est relié au projet.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
import { GitBranchOutline, GitCommitOutline, GitMergeOutline, GitPullRequestOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import type { TPlusGithubReference } from "./service";
import { plusGithubService } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

const PR_STATE: Record<string, { label: string; className: string }> = {
  open: { label: "Ouverte", className: "bg-success-subtle text-success-primary" },
  merged: { label: "Fusionnée", className: "bg-accent-subtle text-accent-primary" },
  closed: { label: "Fermée", className: "bg-danger-subtle text-danger-primary" },
};

function ReferenceIcon(props: { reference: TPlusGithubReference }) {
  const { reference } = props;
  const className = "size-3.5 shrink-0 text-secondary";
  if (reference.kind === "branch") return <GitBranchOutline className={className} />;
  if (reference.kind === "commit") return <GitCommitOutline className={className} />;
  if (reference.state === "merged") return <GitMergeOutline className={className} />;
  return <GitPullRequestOutline className={className} />;
}

const label = (r: TPlusGithubReference) => {
  if (r.kind === "pull_request") return `#${r.ref} ${r.title}`;
  if (r.kind === "commit") return `${r.ref.slice(0, 7)} ${r.title}`;
  return r.ref;
};

export const PlusIssueGithub = observer(function PlusIssueGithub(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  // Invités : la route répond 403 ; la ligne ne s'affiche pas et on ne réessaie pas.
  const { data } = useSWR(
    `PLUS_ISSUE_GITHUB_${issueId}`,
    () => plusGithubService.workItem(workspaceSlug, projectId, issueId),
    { shouldRetryOnError: false }
  );
  if (!data || (!data.repository_linked && data.references.length === 0)) return null;

  return (
    <SidebarPropertyListItem icon={GitPullRequestOutline} label="GitHub">
      <div className="flex min-h-8 w-full flex-col gap-1 px-2 py-1" data-testid="plus-issue-github">
        {data.references.length === 0 ? (
          <span className="text-body-xs-regular text-tertiary">
            Aucun lien : citez l&apos;identifiant de la tâche dans un commit, une branche ou une pull request.
          </span>
        ) : (
          data.references.slice(0, 8).map((reference) => (
            <a
              key={reference.id}
              href={reference.url || undefined}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-w-0 items-center gap-1.5 text-body-xs-regular text-primary hover:underline"
              title={`${reference.repository}${reference.author ? ` · ${reference.author}` : ""}`}
            >
              <ReferenceIcon reference={reference} />
              <span className="truncate">{label(reference)}</span>
              {reference.kind === "pull_request" && PR_STATE[reference.state] && (
                <span
                  className={cn(
                    "shrink-0 rounded-sm px-1 py-0.5 text-caption-sm-medium",
                    PR_STATE[reference.state].className
                  )}
                >
                  {PR_STATE[reference.state].label}
                </span>
              )}
            </a>
          ))
        )}
      </div>
    </SidebarPropertyListItem>
  );
});
