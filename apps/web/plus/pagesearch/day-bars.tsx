/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.12 : histogramme simple des lecteurs par jour.
 */

import { Tooltip } from "@makeplane/propel/components/tooltip";
import type { TPlusDayCount } from "./service";

const DAY = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" });
const LONG_DAY = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" });

const parse = (value: string) => new Date(`${value}T12:00:00`);

export function PlusDayBars(props: { days: TPlusDayCount[]; height?: number; label?: string }) {
  const { days, height = 120, label = "lecteur" } = props;
  const max = Math.max(1, ...days.map((d) => d.readers));
  const first = days[0];
  const last = days[days.length - 1];
  return (
    <figure className="flex flex-col gap-1">
      <div className="flex items-end gap-[2px]" style={{ height }} role="img" aria-label={`${label}s par jour`}>
        {days.map((day) => (
          <Tooltip
            key={day.date}
            label={`${LONG_DAY.format(parse(day.date))} : ${day.readers} ${label}${day.readers > 1 ? "s" : ""}`}
          >
            <div className="flex h-full min-w-0 flex-1 items-end">
              <div
                className={day.readers ? "w-full rounded-t-sm bg-accent-primary" : "w-full rounded-t-sm bg-layer-3"}
                style={{ height: day.readers ? `${Math.max(6, (day.readers / max) * 100)}%` : 2 }}
              />
            </div>
          </Tooltip>
        ))}
      </div>
      {first && last && (
        <figcaption className="flex justify-between text-caption-sm-regular text-tertiary">
          <span>{DAY.format(parse(first.date))}</span>
          <span>{DAY.format(parse(last.date))}</span>
        </figcaption>
      )}
    </figure>
  );
}
