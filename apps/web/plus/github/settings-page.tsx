/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 7.4 : Réglages du projet > GitHub (route déclarée dans app/routes/extended.ts).
 * Relier un dépôt, copier l'adresse et le secret du webhook, choisir l'état appliqué à la fusion d'une
 * pull request, consulter les derniers appels reçus.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { IntegrationsOutline } from "@makeplane/propel/icons";
import { API_BASE_URL, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn, copyTextToClipboard } from "@plane/utils";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusSettingsHeader } from "@/plus/templates/settings-header";
import type { TPlusGithubRepository } from "./service";
import { plusGithubService } from "./service";

const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";
const DATE_TIME = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });
const DELIVERY_STATUS = {
  processed: { label: "Traité", className: "bg-success-subtle text-success-primary" },
  ignored: { label: "Ignoré", className: "bg-layer-3 text-tertiary" },
  error: { label: "Erreur", className: "bg-danger-subtle text-danger-primary" },
};

const hookUrl = (repo: TPlusGithubRepository) => {
  const origin = API_BASE_URL || (typeof window !== "undefined" ? window.location.origin : "");
  return `${origin}${repo.webhook_path}`;
};

function CopyField(props: { label: string; value: string; secret?: boolean }) {
  const { label, value, secret } = props;
  const [shown, setShown] = useState(!secret);
  return (
    <div className="flex flex-col gap-1">
      <span className="text-body-xs-medium text-secondary">{label}</span>
      <div className="flex items-center gap-2">
        <code className="flex-1 truncate rounded-sm bg-layer-2 px-2 py-1.5 text-body-xs-regular text-primary">
          {shown ? value : "•".repeat(24)}
        </code>
        {secret && (
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label={shown ? "Masquer" : "Afficher"}
            onClick={() => setShown(!shown)}
          />
        )}
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          label="Copier"
          onClick={() =>
            void copyTextToClipboard(value).then(() => setToast({ type: "success", title: `${label} copié` }))
          }
        />
      </div>
    </div>
  );
}

const Deliveries = observer(function Deliveries(props: {
  workspaceSlug: string;
  projectId: string;
  repositoryId: string;
}) {
  const { workspaceSlug, projectId, repositoryId } = props;
  const { data } = useSWR(`PLUS_GITHUB_DELIVERIES_${repositoryId}`, () =>
    plusGithubService.deliveries(workspaceSlug, projectId, repositoryId)
  );
  if (!data) return <Loader.Item height="60px" />;
  if (data.length === 0)
    return (
      <p className="text-body-xs-regular text-tertiary">
        Aucun appel reçu. Après avoir créé le webhook dans GitHub, l&apos;appel de test (« ping ») apparaît ici.
      </p>
    );
  return (
    <ul className="flex flex-col divide-y divide-subtle text-body-xs-regular">
      {data.slice(0, 8).map((d) => (
        <li key={d.id} className="flex flex-wrap items-center gap-2 py-1.5">
          <span className={cn("rounded-sm px-1.5 py-0.5 text-caption-sm-medium", DELIVERY_STATUS[d.status].className)}>
            {DELIVERY_STATUS[d.status].label}
          </span>
          <span className="text-primary">
            {d.event}
            {d.action ? ` · ${d.action}` : ""}
          </span>
          <span className="text-secondary">{d.message}</span>
          <span className="ml-auto text-tertiary">{DATE_TIME.format(new Date(d.received_at))}</span>
        </li>
      ))}
    </ul>
  );
});

const RepositoryCard = observer(function RepositoryCard(props: {
  workspaceSlug: string;
  projectId: string;
  repo: TPlusGithubRepository;
  onChanged: () => void;
}) {
  const { workspaceSlug, projectId, repo, onChanged } = props;
  const { getProjectStates } = useProjectState();
  const states = getProjectStates(projectId) ?? [];
  const [token, setToken] = useState("");

  const update = async (data: Parameters<typeof plusGithubService.update>[3], message: string) => {
    try {
      await plusGithubService.update(workspaceSlug, projectId, repo.id, data);
      onChanged();
      setToast({ type: "success", title: message });
    } catch (error) {
      setToast({ type: "error", title: "Réglage non enregistré", message: (error as Error).message });
    }
  };

  const check = async () => {
    try {
      const result = await plusGithubService.check(workspaceSlug, projectId, repo.id);
      setToast({ type: result.ok ? "success" : "error", title: result.message });
    } catch (error) {
      setToast({ type: "error", title: "Vérification impossible", message: (error as Error).message });
    }
  };

  const unlink = async () => {
    if (!window.confirm(`Délier ${repo.repository} ? Les liens déjà affichés dans les tâches seront retirés.`)) return;
    try {
      await plusGithubService.unlink(workspaceSlug, projectId, repo.id);
      onChanged();
    } catch (error) {
      setToast({ type: "error", title: "Dépôt non délié", message: (error as Error).message });
    }
  };

  return (
    <div
      className="flex flex-col gap-4 rounded-md border border-subtle bg-layer-1 p-4"
      data-testid="plus-github-repository"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-0.5">
          <p className="text-body-md-medium text-primary">{repo.repository}</p>
          <p className="text-body-xs-regular text-tertiary">
            {repo.reference_count} lien(s) avec des tâches
            {repo.last_delivery_at ? ` · dernier appel le ${DATE_TIME.format(new Date(repo.last_delivery_at))}` : ""}
          </p>
        </div>
        <Switch
          size="md"
          checked={repo.is_active}
          onCheckedChange={(checked) =>
            void update({ is_active: checked }, checked ? "Liaison réactivée" : "Liaison suspendue")
          }
          aria-label="Liaison active"
        />
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <CopyField label="Adresse du webhook (Payload URL)" value={hookUrl(repo)} />
        <CopyField label="Secret" value={repo.webhook_secret} secret />
      </div>
      <p className="text-body-xs-regular text-tertiary">
        Dans GitHub : Settings &gt; Webhooks &gt; Add webhook. Content type : application/json. Événements : « Let me
        select individual events » puis Pushes, Pull requests, Branch or tag creation et deletion. Les commits, branches
        et pull requests qui citent une tâche (ex. {`«`} WEB-12 {`»`}) y sont liés.
      </p>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <label className="flex flex-col gap-1">
          <span className="text-body-xs-medium text-secondary">
            État des tâches quand la pull request est fusionnée
          </span>
          <select
            className={inputClass}
            value={repo.merged_state_id ?? ""}
            onChange={(e) => void update({ merged_state_id: e.target.value || null }, "État de fusion enregistré")}
          >
            <option value="">Ne pas changer l&apos;état</option>
            {states.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-body-xs-medium text-secondary">
            Jeton d&apos;accès (facultatif, pour vérifier le dépôt) {repo.has_token ? "· enregistré" : ""}
          </span>
          <div className="flex gap-2">
            <input
              className={inputClass}
              type="password"
              value={token}
              placeholder={repo.has_token ? "Remplacer le jeton" : "ghp_…"}
              onChange={(e) => setToken(e.target.value)}
            />
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label="Enregistrer"
              disabled={!token}
              onClick={() => void update({ token }, "Jeton enregistré").then(() => setToken(""))}
            />
          </div>
        </label>
      </div>
      <div className="flex flex-col gap-2">
        <p className="text-body-xs-medium text-secondary">Derniers appels reçus</p>
        <Deliveries workspaceSlug={workspaceSlug} projectId={projectId} repositoryId={repo.id} />
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {repo.has_token && (
          <Button variant="secondary" size="sm" stretch="auto" label="Vérifier le dépôt" onClick={() => void check()} />
        )}
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          label="Nouveau secret"
          onClick={() => void update({ regenerate_secret: true }, "Nouveau secret : reportez-le dans GitHub")}
        />
        <Button variant="secondary" size="sm" stretch="auto" label="Délier" onClick={() => void unlink()} />
      </div>
    </div>
  );
});

function PlusGithubPage() {
  const { workspaceSlug = "", projectId = "" } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentProjectDetails } = useProject();
  const { getProjectStates, fetchProjectStates } = useProjectState();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const key = `PLUS_GITHUB_REPOSITORIES_${projectId}`;
  const { data, mutate } = useSWR(isAdmin ? key : null, () => {
    void fetchProjectStates(workspaceSlug, projectId);
    return plusGithubService.repositories(workspaceSlug, projectId);
  });
  const [repository, setRepository] = useState("");
  const [mergedState, setMergedState] = useState("");
  const [isLinking, setIsLinking] = useState(false);

  if (workspaceUserInfo && !isAdmin) {
    return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;
  }

  const link = async () => {
    setIsLinking(true);
    try {
      const repo = await plusGithubService.link(workspaceSlug, projectId, {
        repository,
        merged_state_id: mergedState || null,
      });
      await mutate();
      setRepository("");
      setToast({
        type: "success",
        title: `${repo.repository} relié`,
        message: "Créez maintenant le webhook dans GitHub.",
      });
    } catch (error) {
      setToast({ type: "error", title: "Dépôt non relié", message: (error as Error).message });
    } finally {
      setIsLinking(false);
    }
  };

  return (
    <SettingsContentWrapper header={<PlusSettingsHeader label="GitHub" icon={IntegrationsOutline} />}>
      <PageHead title={currentProjectDetails?.name ? `${currentProjectDetails.name} - GitHub` : undefined} />
      <section className="w-full">
        <SettingsHeading
          title="GitHub"
          description="Reliez un dépôt GitHub (ou GitHub Enterprise) : les commits, branches et pull requests qui citent une tâche par son identifiant apparaissent dans le détail de la tâche, et une pull request fusionnée peut faire avancer ses tâches. Aucun accès au code n'est demandé."
        />
        <div className="mt-6 flex flex-col gap-6">
          <div className="flex flex-col gap-2 rounded-md border border-subtle p-4">
            <p className="text-body-sm-medium text-primary">Relier un dépôt</p>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-[2fr_1.5fr_auto]">
              <input
                className={inputClass}
                aria-label="Dépôt GitHub"
                value={repository}
                placeholder="propriétaire/dépôt ou https://github.com/propriétaire/dépôt"
                onChange={(e) => setRepository(e.target.value)}
              />
              <select
                className={inputClass}
                aria-label="État à la fusion"
                value={mergedState}
                onChange={(e) => setMergedState(e.target.value)}
              >
                <option value="">À la fusion : ne pas changer l&apos;état</option>
                {(getProjectStates(projectId) ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    À la fusion : {s.name}
                  </option>
                ))}
              </select>
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label="Relier"
                loading={isLinking}
                disabled={!repository.trim()}
                onClick={() => void link()}
              />
            </div>
          </div>
          {!data ? (
            <Loader.Item height="200px" />
          ) : data.length === 0 ? (
            <p className="text-center text-body-sm-regular text-tertiary">Aucun dépôt relié à ce projet.</p>
          ) : (
            data.map((repo) => (
              <RepositoryCard
                key={repo.id}
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                repo={repo}
                onChanged={() => void mutate()}
              />
            ))
          )}
        </div>
      </section>
    </SettingsContentWrapper>
  );
}

export default observer(PlusGithubPage);
