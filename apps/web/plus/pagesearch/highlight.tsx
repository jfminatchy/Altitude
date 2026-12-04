/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.7 : texte avec les mots trouvés surlignés (morceaux renvoyés par le serveur).
 */

import { cn } from "@plane/utils";
import type { TPlusHighlightPart } from "./service";

/** Chaque morceau avec sa position dans le texte : une clé stable pour React. */
const withOffsets = (parts: TPlusHighlightPart[]) => {
  let offset = 0;
  return parts.map((part) => {
    const item = { part, offset: `${offset}` };
    offset += part.text.length;
    return item;
  });
};

export function PlusHighlight(props: { parts: TPlusHighlightPart[]; className?: string }) {
  const { parts, className } = props;
  return (
    <span className={className}>
      {withOffsets(parts).map(({ part, offset }) =>
        part.match ? (
          <mark key={offset} className={cn("rounded-sm bg-warning-subtle px-0.5 text-primary")}>
            {part.text}
          </mark>
        ) : (
          <span key={offset}>{part.text}</span>
        )
      )}
    </span>
  );
}
