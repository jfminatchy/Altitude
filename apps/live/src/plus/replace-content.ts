/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 : remplacer le corps d'un document Yjs par celui d'une ancienne version.
 */

import * as Y from "yjs";

export const PLUS_RESTORE_ORIGIN = "plane-plus-restore";

/**
 * Remplace le fragment "default" (le corps de la page) de `doc` par celui de `sourceUpdate`.
 * Le titre (fragment "title") n'est jamais touché. Une seule transaction : les éditeurs connectés
 * reçoivent la restauration comme n'importe quelle modification, sans conflit avec leurs saisies.
 */
export const replaceDocumentBody = (doc: Y.Doc, sourceUpdate: Uint8Array): void => {
  const source = new Y.Doc();
  Y.applyUpdate(source, sourceUpdate);
  const from = source.getXmlFragment("default");
  const to = doc.getXmlFragment("default");
  doc.transact(() => {
    if (to.length > 0) to.delete(0, to.length);
    // Le fragment du document de l'éditeur ne contient que des éléments et du texte (pas de YXmlHook).
    const clones = from
      .toArray()
      .filter((node): node is Y.XmlElement | Y.XmlText => node instanceof Y.XmlElement || node instanceof Y.XmlText)
      .map((node) => node.clone());
    if (clones.length > 0) to.insert(0, clones);
  }, PLUS_RESTORE_ORIGIN);
  source.destroy();
};
