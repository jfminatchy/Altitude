/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : restauration d'une version par le serveur temps réel.
 */

import { describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import {
  getAllDocumentFormatsFromDocumentEditorBinaryData,
  getBinaryDataFromDocumentEditorHTMLString,
} from "@plane/editor/server";

vi.mock("@/env", () => ({ env: { LIVE_SERVER_SECRET_KEY: "secret", API_BASE_URL: "http://api.test" } }));

import { replaceDocumentBody, replaceDocumentContent } from "@/plus/replace-content";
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

const title = (doc: Y.Doc) => doc.getXmlFragment("title").toString();

describe("replaceDocumentContent (écriture par l'API)", () => {
  it("remplace le titre sans toucher au corps", () => {
    const current = makeDoc("Ancien titre", "Texte");
    replaceDocumentContent(current, { title: "Nouveau titre" });
    expect(title(current)).toContain("Nouveau titre");
    expect(title(current)).not.toContain("Ancien titre");
    expect(body(current)).toBe("<paragraph>Texte</paragraph>");
  });

  it("remplace le corps et le titre dans une seule transaction", () => {
    const current = makeDoc("Titre", "Avant");
    let transactions = 0;
    current.on("afterTransaction", () => (transactions += 1));
    replaceDocumentContent(current, { body: Y.encodeStateAsUpdate(makeDoc("x", "Après")), title: "Renommée" });
    expect(transactions).toBe(1);
    expect(body(current)).toBe("<paragraph>Après</paragraph>");
    expect(title(current)).toContain("Renommée");
  });

  it("garde les attributs non textuels (niveau des titres, début d'une liste)", () => {
    const html =
      '<h2>Section</h2><h3>Sous-section</h3><ol start="3"><li><p>trois</p></li></ol><p><strong>gras</strong></p>';
    const current = makeDoc("Titre", "Avant");
    replaceDocumentContent(current, { body: getBinaryDataFromDocumentEditorHTMLString(html) });
    const { contentHTML } = getAllDocumentFormatsFromDocumentEditorBinaryData(Y.encodeStateAsUpdate(current), true);
    expect(contentHTML).toContain("<h2");
    expect(contentHTML).toContain("<h3");
    expect(contentHTML).not.toContain("<h1");
    expect(contentHTML).toMatch(/<ol[^>]*start="3"/);
    expect(contentHTML).toContain("<strong>gras</strong>");
  });

  it("ne change rien sans corps ni titre", () => {
    const current = makeDoc("Titre", "Texte");
    replaceDocumentContent(current, {});
    expect(body(current)).toBe("<paragraph>Texte</paragraph>");
    expect(title(current)).toBe("<paragraph>Titre</paragraph>");
  });
});

const context = (extra: Partial<HocusPocusServerContext> = {}): HocusPocusServerContext => ({
  projectId: null,
  cookie: "",
  documentType: "workspace_page",
  workspaceSlug: "ws",
  userId: "u",
  ...extra,
});

describe("getPageService", () => {
  it("utilise le ticket de la restauration, sans cookie", () => {
    const service = getPageService("project_page", context({ plusRestoreToken: "ticket" }));
    expect(service).toBeInstanceOf(PlusTicketPageService);
    expect(service.getHeader()).toEqual({ "live-server-secret-key": "secret", "x-plus-restore-token": "ticket" });
  });

  it("garde le service habituel sans ticket", () => {
    expect(getPageService("workspace_page", context({ cookie: "c" }))).not.toBeInstanceOf(PlusTicketPageService);
  });
});
