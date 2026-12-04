/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.1 : feuille de temps d'un projet (une ligne par personne), pour ses administrateurs.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Loader } from "@plane/blocks/skeleton";
import type { TPlusTimeAccess } from "./service";
import { plusWorklogService } from "./service";
import { StatusBadge, WeekNav, WeekTable, thisMonday } from "./week-nav";

type Props = { workspaceSlug: string; access: TPlusTimeAccess };

const selectClass = "rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary";

export const PlusProjectTimesheet = observer(function PlusProjectTimesheet(props: Props) {
  const { workspaceSlug, access } = props;
  const adminProjects = access.projects.filter((p) => p.is_admin);
  const [projectId, setProjectId] = useState(adminProjects[0]?.id ?? "");
  const [week, setWeek] = useState(thisMonday());
  const { data } = useSWR(projectId ? `PLUS_PROJECT_TIMESHEET_${projectId}_${week}` : null, () =>
    plusWorklogService.projectTimesheet(workspaceSlug, projectId, week)
  );

  if (adminProjects.length === 0) {
    return (
      <p className="text-body-sm-regular text-tertiary">
        La feuille de temps d&apos;un projet est réservée à ses administrateurs.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <WeekNav week={week} onChange={setWeek}>
        <select
          className={selectClass}
          value={projectId}
          onChange={(e) => setProjectId(e.target.value)}
          aria-label="Projet"
        >
          {adminProjects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </WeekNav>
      {!data ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="200px" />
        </Loader>
      ) : (
        <WeekTable
          days={data.days}
          dayTotals={data.day_totals}
          total={data.total}
          firstColumn="Personne"
          extraColumn="Validation"
          empty="Personne n'a saisi de temps sur ce projet cette semaine."
          rows={data.rows.map((row) => ({
            key: row.user_id,
            label: row.user_name,
            minutes: row.minutes,
            total: row.total,
            extra: <StatusBadge status={row.submission?.status} />,
          }))}
        />
      )}
    </div>
  );
});
