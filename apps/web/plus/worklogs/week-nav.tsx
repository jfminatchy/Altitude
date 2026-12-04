/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 : navigation de semaine en semaine, et tableau d'une semaine.
 */

import type { ReactNode } from "react";
import { Button } from "@makeplane/propel/components/button";
import { cn } from "@plane/utils";
import type { TPlusSubmissionStatus } from "./service";
import {
  STATUS_LABELS,
  STATUS_STYLES,
  addDays,
  formatDay,
  formatMinutes,
  formatWeek,
  mondayOf,
  toISODate,
} from "./helpers";

export const thisMonday = () => toISODate(mondayOf(new Date()));

export function WeekNav(props: { week: string; onChange: (week: string) => void; children?: ReactNode }) {
  const { week, onChange, children } = props;
  const current = thisMonday();
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-2">
        <Button
          stretch="auto"
          variant="secondary"
          size="sm"
          label="‹ Précédente"
          onClick={() => onChange(addDays(week, -7))}
        />
        <Button
          stretch="auto"
          variant="secondary"
          size="sm"
          label="Cette semaine"
          onClick={() => onChange(current)}
          disabled={week === current}
        />
        <Button
          stretch="auto"
          variant="secondary"
          size="sm"
          label="Suivante ›"
          onClick={() => onChange(addDays(week, 7))}
          disabled={week >= current}
        />
        <span className="ml-2 text-body-sm-medium text-primary">{formatWeek(week)}</span>
      </div>
      {children}
    </div>
  );
}

export function StatusBadge(props: { status: TPlusSubmissionStatus | undefined | null }) {
  const status = props.status ?? "draft";
  return (
    <span className={cn("rounded-sm px-2 py-0.5 text-caption-md-medium whitespace-nowrap", STATUS_STYLES[status])}>
      {STATUS_LABELS[status]}
    </span>
  );
}

export type TWeekRow = { key: string; label: ReactNode; minutes: number[]; total: number; extra?: ReactNode };

/** Tableau lundi → dimanche : une ligne par tâche ou par personne, totaux en pied. */
export function WeekTable(props: {
  days: string[];
  rows: TWeekRow[];
  dayTotals: number[];
  total: number;
  firstColumn: string;
  extraColumn?: string;
  empty: string;
}) {
  const { days, rows, dayTotals, total, firstColumn, extraColumn, empty } = props;
  if (rows.length === 0) {
    return (
      <div className="rounded-md border border-subtle bg-layer-1 px-4 py-10 text-center text-body-sm-regular text-tertiary">
        {empty}
      </div>
    );
  }
  const cell = "px-3 py-2 text-right tabular-nums";
  return (
    <div className="overflow-x-auto rounded-md border border-subtle">
      <table className="w-full min-w-[720px] border-collapse text-body-xs-regular">
        <thead className="bg-layer-2 text-tertiary">
          <tr>
            <th className="px-3 py-2 text-left font-medium">{firstColumn}</th>
            {days.map((day) => (
              <th key={day} className={cn(cell, "font-medium capitalize")}>
                {formatDay(day)}
              </th>
            ))}
            <th className={cn(cell, "font-medium")}>Total</th>
            {extraColumn && <th className="px-3 py-2 text-left font-medium">{extraColumn}</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-subtle-1 bg-layer-1 text-primary">
          {rows.map((row) => (
            <tr key={row.key}>
              <td className="max-w-80 px-3 py-2">{row.label}</td>
              {days.map((day, i) => (
                <td key={day} className={cn(cell, { "text-placeholder": !row.minutes[i] })}>
                  {formatMinutes(row.minutes[i], "·")}
                </td>
              ))}
              <td className={cn(cell, "font-semibold")}>{formatMinutes(row.total, "0")}</td>
              {extraColumn && <td className="px-3 py-2">{row.extra}</td>}
            </tr>
          ))}
        </tbody>
        <tfoot className="bg-layer-2 font-semibold text-primary">
          <tr>
            <td className="px-3 py-2">Total</td>
            {days.map((day, i) => (
              <td key={day} className={cell}>
                {formatMinutes(dayTotals[i], "·")}
              </td>
            ))}
            <td className={cell}>{formatMinutes(total, "0")}</td>
            {extraColumn && <td />}
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
