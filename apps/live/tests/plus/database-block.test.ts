/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 12 : le serveur temps réel garde les blocs « base de données » d'une page.
 *
 * Sans le nœud dans son schéma, la conversion HTML ↔ Yjs (chargement d'une page, enregistrement)
 * retirerait le bloc du document.
 */

import { describe, expect, it } from "vitest";
import {
  getAllDocumentFormatsFromDocumentEditorBinaryData,
  getBinaryDataFromDocumentEditorHTMLString,
} from "@plane/editor/server";

const DATABASE_ID = "0f3b2c1e-5a6d-4e7f-8a9b-0c1d2e3f4a5b";

describe("bloc base de données", () => {
  it("survit à l'aller-retour HTML → Yjs → HTML", () => {
    const html =
      "<p>Avant</p>" +
      `<database-component id="bloc-1" database_id="${DATABASE_ID}"></database-component>` +
      "<p>Après</p>";
    const binary = getBinaryDataFromDocumentEditorHTMLString(html);
    const { contentHTML, contentJSON } = getAllDocumentFormatsFromDocumentEditorBinaryData(binary, true);
    expect(contentHTML).toContain(`database_id="${DATABASE_ID}"`);
    expect(contentHTML).toContain("<database-component");
    const json = contentJSON as { content?: { type?: string; attrs?: Record<string, unknown> }[] };
    const node = (json.content ?? []).find((n) => n.type === "plusDatabase");
    expect(node?.attrs).toMatchObject({ id: "bloc-1", database_id: DATABASE_ID });
  });
});
