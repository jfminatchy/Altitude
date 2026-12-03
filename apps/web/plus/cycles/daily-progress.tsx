/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.5 : avancement jour par jour d'un cycle (diagramme de flux cumulé).
 * Chaque bande montre combien de tâches du cycle étaient dans chaque groupe d'état ce jour-là ;
 * le haut de la pile est le périmètre du cycle, ce qui rend visibles les ajouts en cours de route.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
import { STATE_GROUPS } from "@plane/constants";
import { AreaChart } from "@plane/blocks/charts/area-chart";
import { Loader } from "@plane/blocks/skeleton";
import type { TChartData } from "@plane/types";
import { renderFormattedDateWithoutYear } from "@plane/utils";
import { plusCycleService } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  cycleId: string;
};

// Du bas vers le haut de la pile : le terminé en bas, ce qui reste à faire au-dessus.
const BANDS = [
  { key: "completed", label: "Terminées" },
  { key: "cancelled", label: "Annulées" },
  { key: "started", label: "En cours" },
  { key: "unstarted", label: "À faire" },
  { key: "backlog", label: "Backlog" },
] as const;

export const PlusCycleDailyProgress = observer(function PlusCycleDailyProgress(props: Props) {
  const { workspaceSlug, projectId, cycleId } = props;
  const { data, error } = useSWR(`PLUS_CYCLE_DAILY_PROGRESS_${cycleId}`, () =>
    plusCycleService.dailyProgress(workspaceSlug, projectId, cycleId)
  );

  if (error) return null;

  return (
    <section className="flex flex-col gap-3 pt-6">
      <div className="flex flex-col gap-1">
        <h4 className="text-body-sm-medium text-primary">Avancement jour par jour</h4>
        <p className="text-caption-md-regular text-tertiary">
          Tâches du cycle par groupe d&apos;état, relevées chaque jour.
        </p>
      </div>
      {!data ? (
        <Loader>
          <Loader.Item height="220px" />
        </Loader>
      ) : data.days.length < 2 ? (
        <p className="text-body-xs-regular text-tertiary">
          Le graphique apparaît après deux jours de relevés.
          {data.days.length === 1 ? ` Aujourd'hui : ${data.days[0].completed}/${data.days[0].total} terminée(s).` : ""}
        </p>
      ) : (
        <AreaChart
          data={data.days.map(
            (day): TChartData<string, string> => ({
              name: renderFormattedDateWithoutYear(day.date),
              completed: day.completed,
              cancelled: day.cancelled,
              started: day.started,
              unstarted: day.unstarted,
              backlog: day.backlog,
            })
          )}
          areas={BANDS.map((band) => ({
            key: band.key,
            label: band.label,
            stackId: "cumulative-flow",
            strokeColor: STATE_GROUPS[band.key].color,
            fill: STATE_GROUPS[band.key].color,
            fillOpacity: 0.35,
            strokeOpacity: 1,
            showDot: false,
            smoothCurves: false,
          }))}
          xAxis={{ key: "name", label: "Date" }}
          yAxis={{ key: "completed", label: "Tâches" }}
          margin={{ bottom: 30 }}
          className="h-[300px] w-full"
        />
      )}
      {data && data.days.length >= 2 && (
        <ul className="flex flex-wrap justify-center gap-x-4 gap-y-1">
          {BANDS.map((band) => (
            <li key={band.key} className="flex items-center gap-1.5 text-caption-md-regular text-secondary">
              <span className="size-2 rounded-full" style={{ backgroundColor: STATE_GROUPS[band.key].color }} />
              {band.label}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
});
