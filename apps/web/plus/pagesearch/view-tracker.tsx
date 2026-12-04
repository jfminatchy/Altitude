/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.12 : enregistre la consultation d'une page à son ouverture (une par personne et par
 * jour, le serveur dédoublonne). Placé dans le cadre des pages de projet et du wiki : lit `pageId`
 * dans l'adresse et ne rend rien.
 */

import { useEffect } from "react";
import { useParams } from "next/navigation";
import { plusPageSearchService } from "./service";

// Pages déjà signalées pendant cette session de l'onglet (évite un appel à chaque navigation).
const sent = new Set<string>();

export function PlusPageViewTracker() {
  const { workspaceSlug, pageId } = useParams();
  const slug = workspaceSlug?.toString();
  const id = pageId?.toString();

  useEffect(() => {
    if (!slug || !id) return;
    const key = `${slug}/${id}/${new Date().toDateString()}`;
    if (sent.has(key)) return;
    sent.add(key);
    // Une statistique ne doit jamais gêner l'ouverture de la page : les erreurs sont ignorées.
    plusPageSearchService.recordView(slug, id).catch(() => sent.delete(key));
  }, [slug, id]);

  return null;
}
