/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 : choisir un membre de l'espace et un niveau d'accès (partages, membres de collection).
 */

import { useState } from "react";
import { sortBy } from "lodash-es";
import { observer } from "mobx-react";
import { useMember } from "@/hooks/store/use-member";
import type { TPlusAccessLevel } from "./service";

export const ACCESS_OPTIONS: { value: TPlusAccessLevel; label: string }[] = [
  { value: 0, label: "Lecture" },
  { value: 2, label: "Modification" },
];

type Props = {
  excludedUserIds: string[];
  /** Limite le choix à ces personnes (ex. membres du projet d'une page de projet). */
  allowedUserIds?: string[];
  onAdd: (userId: string, level: TPlusAccessLevel) => Promise<void>;
  addLabel: string;
};

export const PlusMemberPicker = observer(function PlusMemberPicker(props: Props) {
  const { excludedUserIds, allowedUserIds, onAdd, addLabel } = props;
  const [userId, setUserId] = useState("");
  const [level, setLevel] = useState<TPlusAccessLevel>(0);
  const [isAdding, setIsAdding] = useState(false);
  const {
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();

  const candidates = sortBy(
    (workspaceMemberIds ?? [])
      .filter((id) => !excludedUserIds.includes(id))
      .filter((id) => !allowedUserIds || allowedUserIds.includes(id))
      .map((id) => ({ id, name: getWorkspaceMemberDetails(id)?.member?.display_name ?? "" }))
      .filter((m) => m.name),
    (m) => m.name.toLocaleLowerCase()
  );

  return (
    <div className="flex items-center gap-2">
      <select
        className="min-w-0 flex-1 rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-xs-regular text-primary"
        value={userId}
        aria-label="Personne"
        onChange={(e) => setUserId(e.target.value)}
      >
        <option value="">Choisir une personne…</option>
        {candidates.map((m) => (
          <option key={m.id} value={m.id}>
            {m.name}
          </option>
        ))}
      </select>
      <select
        className="rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-xs-regular text-primary"
        value={level}
        aria-label="Niveau d'accès"
        onChange={(e) => setLevel(Number(e.target.value) as TPlusAccessLevel)}
      >
        {ACCESS_OPTIONS.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      <button
        type="button"
        disabled={!userId || isAdding}
        className="rounded-md bg-accent-primary px-2.5 py-1.5 text-body-xs-medium text-on-color disabled:opacity-50"
        onClick={async () => {
          setIsAdding(true);
          try {
            await onAdd(userId, level);
            setUserId("");
          } finally {
            setIsAdding(false);
          }
        }}
      >
        {addLabel}
      </button>
    </div>
  );
});
