/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.1 et 3.2 : « Mon temps », la feuille de temps de la semaine et sa soumission.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { formatMinutes } from "./helpers";
import { plusWorklogService } from "./service";
import { StatusBadge, WeekNav, WeekTable, thisMonday } from "./week-nav";

type Props = { workspaceSlug: string };

export const PlusMyTimesheet = observer(function PlusMyTimesheet(props: Props) {
  const { workspaceSlug } = props;
  const [week, setWeek] = useState(thisMonday());
  const [busy, setBusy] = useState<string | null>(null);
  const { data, mutate } = useSWR(`PLUS_MY_TIMESHEET_${workspaceSlug}_${week}`, () =>
    plusWorklogService.timesheet(workspaceSlug, week)
  );

  const act = async (key: string, action: () => Promise<unknown>, success: string) => {
    setBusy(key);
    try {
      await action();
      await mutate();
      setToast({ type: "success", title: success });
    } catch (error) {
      setToast({ type: "error", title: "Action impossible", message: (error as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const submittable = data?.projects.filter(
    (p) => !p.submission || ["draft", "rejected"].includes(p.submission.status)
  );

  return (
    <div className="flex flex-col gap-5">
      <WeekNav week={week} onChange={setWeek}>
        {data && data.total > 0 && (submittable?.length ?? 0) > 0 && (
          <Button
            stretch="auto"
            variant="primary"
            size="sm"
            label="Soumettre la semaine"
            loading={busy === "all"}
            onClick={() =>
              void act(
                "all",
                () => plusWorklogService.submitWeek(workspaceSlug, week),
                "Semaine soumise pour validation"
              )
            }
          />
        )}
      </WeekNav>

      {!data ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="200px" />
        </Loader>
      ) : (
        <>
          <WeekTable
            days={data.days}
            dayTotals={data.day_totals}
            total={data.total}
            firstColumn="Tâche"
            empty="Aucun temps saisi cette semaine. Saisissez du temps depuis le détail d'une tâche (propriété « Temps passé »)."
            rows={data.rows.map((row) => ({
              key: row.issue_id,
              minutes: row.minutes,
              total: row.total,
              label: (
                <Link
                  href={`/${workspaceSlug}/browse/${row.project_identifier}-${row.sequence_id}/`}
                  className="flex min-w-0 gap-2 hover:underline"
                >
                  <span className="shrink-0 text-tertiary">
                    {row.project_identifier}-{row.sequence_id}
                  </span>
                  <span className="truncate">{row.issue_name}</span>
                </Link>
              ),
            }))}
          />

          {data.projects.length > 0 && (
            <section className="flex flex-col gap-2">
              <h3 className="text-body-sm-semibold text-primary">Validation par projet</h3>
              <ul className="flex flex-col divide-y divide-subtle-1 rounded-md border border-subtle bg-layer-1">
                {data.projects.map((project) => {
                  const status = project.submission?.status ?? "draft";
                  return (
                    <li
                      key={project.project_id}
                      className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                    >
                      <div className="flex min-w-0 flex-col gap-1">
                        <span className="text-body-xs-medium text-primary">
                          {project.project_name}{" "}
                          <span className="text-tertiary">· {formatMinutes(project.total, "0 min")}</span>
                        </span>
                        {status === "rejected" && project.submission?.reason && (
                          <span className="text-caption-md-regular text-danger-primary">
                            Refusée par {project.submission.decided_by_name} : {project.submission.reason}
                          </span>
                        )}
                        {status === "approved" && (
                          <span className="text-caption-md-regular text-tertiary">
                            Validée par {project.submission?.decided_by_name} — le temps n&apos;est plus modifiable.
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={status} />
                        {(status === "draft" || status === "rejected") && project.total > 0 && (
                          <Button
                            stretch="auto"
                            variant="secondary"
                            size="sm"
                            label="Soumettre"
                            loading={busy === project.project_id}
                            onClick={() =>
                              void act(
                                project.project_id,
                                () => plusWorklogService.submitWeek(workspaceSlug, week, project.project_id),
                                `Semaine soumise sur ${project.project_name}`
                              )
                            }
                          />
                        )}
                        {status === "submitted" && (
                          <Button
                            stretch="auto"
                            variant="ghost"
                            size="sm"
                            label="Retirer"
                            loading={busy === project.project_id}
                            onClick={() =>
                              void act(
                                project.project_id,
                                () => plusWorklogService.withdrawWeek(workspaceSlug, week, project.project_id),
                                "Semaine retirée de la validation"
                              )
                            }
                          />
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
              <p className="text-caption-md-regular text-tertiary">
                Une semaine soumise ou validée ne peut plus être modifiée. Retirez-la tant qu&apos;elle n&apos;est pas
                traitée ; une semaine refusée redevient modifiable.
              </p>
            </section>
          )}
        </>
      )}
    </div>
  );
});
