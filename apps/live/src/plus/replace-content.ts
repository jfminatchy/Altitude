/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : remplacer le corps (et le titre) d'un document Yjs : restauration d'une version,
 * écriture du contenu d'une page par l'API.
 */

import { getSchema } from "@tiptap/core";
import type { JSONContent } from "@tiptap/core";
import { prosemirrorJSONToYDoc } from "@tiptap/y-tiptap";
import * as Y from "yjs";
import { TITLE_EDITOR_EXTENSIONS, generateTitleProsemirrorJson } from "@plane/editor/server";

export const PLUS_RESTORE_ORIGIN = "plane-plus-restore";

const titleSchema = getSchema(TITLE_EDITOR_EXTENSIONS);

type TNode = Y.XmlElement | Y.XmlText;

// Les fragments de l'éditeur ne contiennent que des éléments et du texte (pas de YXmlHook).
const childNodes = (parent: Y.XmlFragment | Y.XmlElement): TNode[] =>
  parent.toArray().filter((node): node is TNode => node instanceof Y.XmlElement || node instanceof Y.XmlText);

/**
 * Copie profonde d'un nœud. Y.XmlElement.clone() ne recopie que les attributs de type chaîne : le
 * niveau d'un titre (`level: 2`), le numéro de départ d'une liste ou la largeur d'une image seraient
 * perdus. Le texte garde sa mise en forme (XmlText.clone recopie le delta).
 */
const copyNode = (node: TNode): TNode => {
  if (node instanceof Y.XmlText) return node.clone();
  const element = new Y.XmlElement(node.nodeName);
  for (const [key, value] of Object.entries(node.getAttributes())) {
    if (value !== undefined) element.setAttribute(key, value as string);
  }
  const children = childNodes(node).map(copyNode);
  if (children.length > 0) element.insert(0, children);
  return element;
};

/** Remplace le contenu du fragment `name` de `doc` par celui du même fragment de `source`. */
const replaceFragment = (doc: Y.Doc, source: Y.Doc, name: string): void => {
  const to = doc.getXmlFragment(name);
  if (to.length > 0) to.delete(0, to.length);
  const copies = childNodes(source.getXmlFragment(name)).map(copyNode);
  if (copies.length > 0) to.insert(0, copies);
};

/**
 * Remplace, dans une seule transaction, le corps (`body` : mise à jour Yjs d'un document de l'éditeur)
 * et/ou le titre (`title` : texte) de `doc`. Ce qui n'est pas donné n'est pas touché. Les éditeurs
 * connectés reçoivent le changement comme n'importe quelle modification, sans conflit avec leurs saisies.
 *
 * L'origine de la transaction n'est pas une connexion : l'extension de synchronisation du titre ne
 * renvoie donc pas le nouveau titre à l'API (c'est l'API qui l'écrit).
 */
export const replaceDocumentContent = (doc: Y.Doc, content: { body?: Uint8Array; title?: string }): void => {
  const source = new Y.Doc();
  if (content.body !== undefined) Y.applyUpdate(source, content.body);
  const titleSource =
    content.title !== undefined
      ? prosemirrorJSONToYDoc(
          titleSchema,
          (generateTitleProsemirrorJson as (text: string) => JSONContent)(content.title),
          "title"
        )
      : null;
  doc.transact(() => {
    if (content.body !== undefined) replaceFragment(doc, source, "default");
    if (titleSource) replaceFragment(doc, titleSource, "title");
  }, PLUS_RESTORE_ORIGIN);
  source.destroy();
  titleSource?.destroy();
};

/** Remplace le corps de la page (fragment "default") ; le titre n'est pas touché. */
export const replaceDocumentBody = (doc: Y.Doc, sourceUpdate: Uint8Array): void => {
  replaceDocumentContent(doc, { body: sourceUpdate });
};
