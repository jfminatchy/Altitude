/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : restauration d'une version par le serveur temps réel.
 */

import { describe, expect, it, vi } from "vitest";
import * as Y from "yjs";

vi.mock("@/env", () => ({ env: { LIVE_SERVER_SECRET_KEY: "secret", API_BASE_URL: "http://api.test" } }));

import { replaceDocumentBody } from "@/plus/replace-content";
import { PlusTicketPageService } from "@/plus/ticket-page.service";
import { getPageService } from "@/services/page/handler";
import type { HocusPocusServerContext } from "@/types";

const paragraph = (text: string) => {
  const element = new Y.XmlElement("paragraph");
  element.insert(0, [new Y.XmlText(text)]);
  return element;
};

const makeDoc = (title: string, ...paragraphs: string[]) => {
  const doc = new Y.Doc();
  doc.getXmlFragment("title").insert(0, [paragraph(title)]);
  doc.getXmlFragment("default").insert(0, paragraphs.map(paragraph));
  return doc;
};

const body = (doc: Y.Doc) => doc.getXmlFragment("default").toString();

describe("replaceDocumentBody", () => {
  it("remplace le corps et garde le titre", () => {
    const current = makeDoc("Titre actuel", "Texte actuel", "Deuxième ligne");
    const version = makeDoc("Ancien titre", "Ancien texte");
    replaceDocumentBody(current, Y.encodeStateAsUpdate(version));
    expect(body(current)).toBe("<paragraph>Ancien texte</paragraph>");
    expect(current.getXmlFragment("title").toString()).toBe("<paragraph>Titre actuel</paragraph>");
  });

  it("parvient aux autres éditeurs comme une modification ordinaire", () => {
    const server = makeDoc("T", "Contenu modifié");
    const client = new Y.Doc();
    Y.applyUpdate(client, Y.encodeStateAsUpdate(server));
    server.on("update", (update: Uint8Array) => Y.applyUpdate(client, update));

    replaceDocumentBody(server, Y.encodeStateAsUpdate(makeDoc("T", "Version 1", "Ligne 2")));

    expect(body(client)).toBe("<paragraph>Version 1</paragraph><paragraph>Ligne 2</paragraph>");
  });

  it("garde une saisie concurrente faite pendant la restauration", () => {
    const server = makeDoc("T", "Avant");
    const client = new Y.Doc();
    Y.applyUpdate(client, Y.encodeStateAsUpdate(server));
    // Le client tape un paragraphe pendant que le serveur restaure.
    client.getXmlFragment("default").insert(1, [paragraph("Saisie en cours")]);
    replaceDocumentBody(server, Y.encodeStateAsUpdate(makeDoc("T", "Restauré")));
    Y.applyUpdate(server, Y.encodeStateAsUpdate(client));
    Y.applyUpdate(client, Y.encodeStateAsUpdate(server));
    expect(body(server)).toBe(body(client));
    expect(body(server)).toContain("Restauré");
    expect(body(server)).toContain("Saisie en cours");
    expect(body(server)).not.toContain("Avant");
  });

  it("accepte une version vide", () => {
    const current = makeDoc("T", "Texte");
    replaceDocumentBody(current, Y.encodeStateAsUpdate(new Y.Doc()));
    expect(current.getXmlFragment("default").length).toBe(0);
  });
});

describe("getPageService", () => {
  const context = (extra: Partial<HocusPocusServerContext> = {}): HocusPocusServerContext => ({
    projectId: null,
    cookie: "",
    documentType: "workspace_page",
    workspaceSlug: "ws",
    userId: "u",
    ...extra,
  });

  it("utilise le ticket de la restauration, sans cookie", () => {
    const service = getPageService("project_page", context({ plusRestoreToken: "ticket" }));
    expect(service).toBeInstanceOf(PlusTicketPageService);
    expect(service.getHeader()).toEqual({ "live-server-secret-key": "secret", "x-plus-restore-token": "ticket" });
  });

  it("garde le service habituel sans ticket", () => {
    expect(getPageService("workspace_page", context({ cookie: "c" }))).not.toBeInstanceOf(PlusTicketPageService);
  });
});
