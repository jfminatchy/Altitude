/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane-plus : chargeur animé d'Altitude à la place du GIF de Plane (thèmes clair et sombre, mouvement réduit respecté).
import { AltitudeLoader } from "@plane/blocks/icons";

export function LogoSpinner() {
  return (
    <div className="flex items-center justify-center">
      <AltitudeLoader className="h-8 w-auto sm:h-12" />
    </div>
  );
}
