/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 (historique des versions) : chargement et enregistrement d'une page pendant une
 * restauration demandée par l'API.
 *
 * Pas de cookie : le serveur temps réel présente le secret partagé (LIVE_SERVER_SECRET_KEY) et le ticket
 * de la restauration, valable quelques minutes pour cette seule page. L'API enregistre la page au nom de
 * la personne qui restaure (versions, mentions) : voir apps/api/plane_plus/editor/views.py (LiveTicket*).
 */

import type { TDocumentPayload } from "@plane/types";
import { env } from "@/env";
import { PageService } from "@/services/page/extended.service";

// Tickets dont le contenu a bien été enregistré par l'API.
const storedTickets = new Set<string>();

export class PlusTicketPageService extends PageService {
  protected basePath = "/api/plus/editor/live";
  private readonly token: string;

  constructor(token: string) {
    super();
    this.token = token;
    this.setHeader("live-server-secret-key", env.LIVE_SERVER_SECRET_KEY);
    this.setHeader("x-plus-restore-token", token);
  }

  async updateDescriptionBinary(pageId: string, data: TDocumentPayload): Promise<unknown> {
    const response: unknown = await super.updateDescriptionBinary(pageId, data);
    storedTickets.add(this.token);
    return response;
  }

  /** Le contenu a-t-il été enregistré avec ce ticket ? (lu une fois, puis oublié) */
  static consumeStored(token: string): boolean {
    const stored = storedTickets.has(token);
    storedTickets.delete(token);
    return stored;
  }
}
