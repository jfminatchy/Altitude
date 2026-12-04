/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 (historique des versions) : restauration d'une version demandée par l'API, et
 * écriture du contenu d'une page par l'API (PUT / PATCH des routes de pages, SDK et MCP).
 *
 * POST /live/plus/pages/:pageId/replace-content/ (en-tête live-server-secret-key)
 * Ouvre le document par une connexion directe (chargé s'il ne l'est pas), remplace son corps dans une
 * transaction (et son titre si `title` est donné ; `replace_body: false` garde le corps), puis
 * l'enregistre aussitôt par l'API avec le ticket. Un corps donné en HTML seulement est converti par
 * getBinaryDataFromDocumentEditorHTMLString, comme à l'ouverture d'une page qui n'a pas encore de binaire. Les personnes qui
 * éditent la page reçoivent la restauration en direct ; leur prochain enregistrement la contient.
 */

import type { Hocuspocus } from "@hocuspocus/server";
import type { Request, Response } from "express";
import { z } from "zod";
import { Controller, Middleware, Post } from "@plane/decorators";
import { getBinaryDataFromDocumentEditorHTMLString } from "@plane/editor/server";
import { logger } from "@plane/logger";
import { requireSecretKey } from "@/lib/auth-middleware";
import type { HocusPocusServerContext } from "@/types";
import { replaceDocumentContent } from "./replace-content";
import { PlusTicketPageService } from "./ticket-page.service";

export const restoreSchema = z.object({
  token: z.string().min(16),
  document_type: z.enum(["project_page", "workspace_page"]),
  workspace_slug: z.string().min(1),
  project_id: z.string().nullable().optional(),
  user_id: z.string().min(1),
  description_binary: z.string().default(""),
  description_html: z.string().default("<p></p>"),
  replace_body: z.boolean().default(true),
  title: z.string().max(255).optional(),
});

const PAGE_ID = /^[0-9a-f-]{36}$/i;

@Controller("/plus")
export class PlusRestoreController {
  [key: string]: unknown;
  private readonly hocusPocusServer: Hocuspocus;

  constructor(hocusPocusServer: Hocuspocus) {
    this.hocusPocusServer = hocusPocusServer;
  }

  @Post("/pages/:pageId/replace-content")
  @Middleware(requireSecretKey)
  async replaceContent(req: Request, res: Response) {
    const pageId = String(req.params.pageId ?? "");
    const parsed = restoreSchema.safeParse(req.body);
    if (!PAGE_ID.test(pageId) || !parsed.success) {
      return res.status(400).json({ message: "Requête de remplacement du contenu invalide." });
    }
    const body = parsed.data;
    let source: Uint8Array | undefined;
    if (body.replace_body) {
      source = body.description_binary
        ? new Uint8Array(Buffer.from(body.description_binary, "base64"))
        : getBinaryDataFromDocumentEditorHTMLString(body.description_html);
    }

    const context: HocusPocusServerContext = {
      documentType: body.document_type,
      workspaceSlug: body.workspace_slug,
      projectId: body.project_id ?? null,
      cookie: "",
      userId: body.user_id,
      plusRestoreToken: body.token,
    };
    try {
      const connection = await this.hocusPocusServer.openDirectConnection(pageId, context);
      try {
        await connection.transact((document) => replaceDocumentContent(document, { body: source, title: body.title }));
      } finally {
        await connection.disconnect();
      }
    } catch (error) {
      logger.error("PLUS_RESTORE: échec du remplacement du contenu", { pageId, error });
      return res.status(500).json({ message: "Le contenu n'a pas pu être remplacé." });
    }
    return res.status(200).json({ stored: PlusTicketPageService.consumeStored(body.token) });
  }
}
