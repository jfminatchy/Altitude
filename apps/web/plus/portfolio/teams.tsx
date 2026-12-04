/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.7 : équipes de l'espace. Liste des équipes, puis page d'une équipe : ses projets et leur
 * avancement, les cycles en cours de ces projets, la charge de chaque membre et les tâches ouvertes de l'équipe.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { TeamspacesOutline } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import { PlusCard, PlusProgressBar, formatDate } from "@/plus/pilotage/ui";
import type { TPlusTeam } from "./service";
import { plusPortfolioService } from "./service";
import {
  PlusChecklist,
  PlusEmpty,
  PlusField,
  PlusFormDialog,
  PlusIssueTable,
  PlusPageHeading,
  fail,
  inputClass,
  textToHtml,
  useWorkspaceOptions,
} from "./ui";

const TeamDialog = observer(function TeamDialog(props: {
  workspaceSlug: string;
  team: TPlusTeam | null;
  onClose: () => void;
  onSaved: (team: TPlusTeam) => void;
}) {
  const { team } = props;
  const { members, projects } = useWorkspaceOptions();
  const [name, setName] = useState(team?.name ?? "");
  const [description, setDescription] = useState(team?.description_stripped ?? "");
  const [leadId, setLeadId] = useState(team?.lead_id ?? "");
  const [memberIds, setMemberIds] = useState<string[]>(team?.member_ids ?? []);
  const [projectIds, setProjectIds] = useState<string[]>(team?.project_ids ?? []);
  const save = async () => {
    const data = {
      name,
      description_html: textToHtml(description),
      lead_id: leadId || null,
      member_ids: leadId && !memberIds.includes(leadId) ? [...memberIds, leadId] : memberIds,
      project_ids: projectIds,
    };
    try {
      const saved = team
        ? await plusPortfolioService.updateTeam(props.workspaceSlug, team.id, data)
        : await plusPortfolioService.createTeam(props.workspaceSlug, data);
      setToast({ type: "success", title: team ? "Équipe enregistrée" : `Équipe « ${saved.name} » créée` });
      props.onSaved(saved);
      props.onClose();
    } catch (error) {
      fail("Équipe non enregistrée")(error);
    }
  };
  return (
    <PlusFormDialog title={team ? "Modifier l'équipe" : "Nouvelle équipe"} onClose={props.onClose} onSubmit={save}>
      <PlusField label="Nom de l'équipe">
        <input
          className={inputClass}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Ex. Équipe mobile"
        />
      </PlusField>
      <PlusField label="Description">
        <textarea
          className={`${inputClass} min-h-16`}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </PlusField>
      <PlusField label="Responsable">
        <select className={inputClass} value={leadId} onChange={(e) => setLeadId(e.target.value)}>
          <option value="">— Moi —</option>
          {members.map((m) => (
            <option key={m.id} value={m.id}>
              {m.label}
            </option>
          ))}
        </select>
      </PlusField>
      <PlusChecklist label="Membres" options={members} value={memberIds} onChange={setMemberIds} />
      <PlusChecklist
        label="Projets"
        options={projects}
        value={projectIds}
        onChange={setProjectIds}
        emptyText="Vous n'êtes membre d'aucun projet."
      />
    </PlusFormDialog>
  );
});

export const PlusTeamsPage = observer(function PlusTeamsPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const router = useAppRouter();
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserWorkspaceRoles.ADMIN], EUserPermissionsLevel.WORKSPACE, slug);
  const { memberName } = useWorkspaceOptions();
  const { data: teams, mutate } = useSWR(slug ? `PLUS_TEAMS_${slug}` : null, () => plusPortfolioService.teams(slug));
  const [creating, setCreating] = useState(false);

  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title="Équipes"
        description="Une équipe regroupe des personnes et des projets. Sa page réunit les projets, les cycles en cours, la charge de chacun et les tâches ouvertes de l'équipe."
        action={
          isAdmin ? (
            <Button
              size="sm"
              stretch="auto"
              variant="primary"
              label="Nouvelle équipe"
              onClick={() => setCreating(true)}
            />
          ) : null
        }
      />
      {!teams && (
        <Loader className="h-32 w-full">
          <Loader.Item height="100%" />
        </Loader>
      )}
      {teams && teams.length === 0 && <PlusEmpty>Aucune équipe pour l&apos;instant.</PlusEmpty>}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(teams ?? []).map((team) => (
          <Link
            key={team.id}
            href={`/${slug}/teams/${team.id}/`}
            className="flex flex-col gap-2 rounded-lg border border-subtle bg-layer-1 p-4 hover:border-strong"
          >
            <span className="flex items-center gap-2">
              <TeamspacesOutline className="size-4 text-tertiary" />
              <span className="truncate text-body-sm-semibold text-primary">{team.name}</span>
            </span>
            {team.description_stripped && (
              <span className="line-clamp-2 text-body-xs-regular text-tertiary">{team.description_stripped}</span>
            )}
            <span className="flex gap-3 text-caption-md-regular text-secondary">
              <span>{team.member_ids.length} membre(s)</span>
              <span>{team.project_ids.length} projet(s)</span>
              <span>Responsable : {memberName(team.lead_id)}</span>
            </span>
          </Link>
        ))}
      </div>
      {creating && (
        <TeamDialog
          workspaceSlug={slug}
          team={null}
          onClose={() => setCreating(false)}
          onSaved={(team) => {
            void mutate();
            router.push(`/${slug}/teams/${team.id}/`);
          }}
        />
      )}
    </div>
  );
});

export const PlusTeamPage = observer(function PlusTeamPage() {
  const { workspaceSlug, teamId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const id = teamId?.toString() ?? "";
  const router = useAppRouter();
  const { memberName } = useWorkspaceOptions();
  const { data, mutate, error } = useSWR(slug && id ? `PLUS_TEAM_${id}` : null, () =>
    plusPortfolioService.team(slug, id)
  );
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);

  if (error) return <PlusEmpty>{(error as Error).message}</PlusEmpty>;
  if (!data)
    return (
      <Loader className="m-6 h-64">
        <Loader.Item height="100%" />
      </Loader>
    );
  const { teamspace: team } = data;

  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title={team.name}
        description={team.description_stripped || `Responsable : ${memberName(team.lead_id)}`}
        action={
          data.can_manage ? (
            <div className="flex gap-2">
              <Button size="sm" stretch="auto" variant="secondary" label="Modifier" onClick={() => setEditing(true)} />
              <Button
                size="sm"
                stretch="auto"
                variant="secondary"
                label="Supprimer"
                onClick={() => setDeleting(true)}
              />
            </div>
          ) : null
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <PlusCard title="Avancement de l'équipe" className="lg:col-span-2">
          <PlusProgressBar progress={data.progress} />
          <span className="text-body-xs-regular text-secondary">
            {data.overdue_count > 0 ? `${data.overdue_count} tâche(s) en retard` : "Aucune tâche en retard"}
          </span>
        </PlusCard>
        <PlusCard title={`Membres (${team.member_ids.length})`}>
          <span className="text-body-xs-regular text-tertiary">Responsable : {memberName(team.lead_id)}</span>
        </PlusCard>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <PlusCard title={`Projets (${data.projects.length})`}>
          {data.projects.length === 0 && (
            <p className="text-body-xs-regular text-placeholder">Aucun projet visible dans cette équipe.</p>
          )}
          {data.projects.map((project) => (
            <div key={project.id} className="flex flex-col gap-1">
              <Link
                href={`/${slug}/projects/${project.id}/issues/`}
                className="text-body-xs-medium text-primary hover:underline"
              >
                {project.name} <span className="text-tertiary">({project.identifier})</span>
              </Link>
              <PlusProgressBar progress={project.progress} showLegend={false} />
            </div>
          ))}
        </PlusCard>
        <PlusCard title={`Cycles en cours (${data.cycles.length})`}>
          {data.cycles.length === 0 && (
            <p className="text-body-xs-regular text-placeholder">
              Aucun cycle en cours dans les projets de l&apos;équipe.
            </p>
          )}
          {data.cycles.map((cycle) => (
            <div key={cycle.id} className="flex flex-col gap-1">
              <Link
                href={`/${slug}/projects/${cycle.project_id}/cycles/${cycle.id}/`}
                className="text-body-xs-medium text-primary hover:underline"
              >
                {cycle.name} <span className="text-tertiary">· {cycle.project_name}</span>
              </Link>
              <span className="text-caption-md-regular text-tertiary">
                {formatDate(cycle.start_date)} → {formatDate(cycle.end_date)}
              </span>
              <PlusProgressBar progress={cycle.progress} showLegend={false} />
            </div>
          ))}
        </PlusCard>
      </div>
      <PlusCard title="Charge des membres">
        <table className="w-full text-body-xs-regular">
          <thead>
            <tr className="text-left text-tertiary">
              <th className="py-1 font-medium">Membre</th>
              <th className="py-1 font-medium">Ouvertes</th>
              <th className="py-1 font-medium">En cours</th>
              <th className="py-1 font-medium">En retard</th>
              <th className="py-1 font-medium">Terminées (30 j)</th>
              <th className="w-1/3 py-1 font-medium" />
            </tr>
          </thead>
          <tbody>
            {data.workload.map((row) => {
              const max = Math.max(1, ...data.workload.map((r) => r.open));
              return (
                <tr key={row.member_id} className="border-t border-subtle">
                  <td className="py-1.5 text-primary">{row.display_name}</td>
                  <td className="py-1.5 text-secondary">{row.open}</td>
                  <td className="py-1.5 text-secondary">{row.started}</td>
                  <td className={row.overdue ? "py-1.5 font-medium text-danger-primary" : "py-1.5 text-secondary"}>
                    {row.overdue}
                  </td>
                  <td className="py-1.5 text-secondary">{row.completed_30d}</td>
                  <td className="py-1.5">
                    <div className="h-2 rounded-full bg-layer-3" aria-hidden>
                      <div
                        className="h-2 rounded-full bg-accent-primary"
                        style={{ width: `${(100 * row.open) / max}%` }}
                      />
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </PlusCard>
      <PlusCard title="Tâches ouvertes de l'équipe">
        <PlusIssueTable
          workspaceSlug={slug}
          rows={data.work_items}
          emptyText="Aucune tâche ouverte assignée aux membres de l'équipe."
        />
      </PlusCard>
      {editing && (
        <TeamDialog workspaceSlug={slug} team={team} onClose={() => setEditing(false)} onSaved={() => void mutate()} />
      )}
      {deleting && (
        <ConfirmDialog
          isOpen
          handleClose={() => setDeleting(false)}
          handleSubmit={async () => {
            try {
              await plusPortfolioService.deleteTeam(slug, team.id);
              router.push(`/${slug}/teams/`);
            } catch (err) {
              fail("Suppression impossible")(err);
            }
          }}
          isSubmitting={false}
          variant="danger"
          title={`Supprimer l'équipe « ${team.name} » ?`}
          content="Les projets et les tâches ne sont pas supprimés."
        />
      )}
    </div>
  );
});
