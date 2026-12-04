/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useContext } from "react";
// context
import { StoreContext } from "@/lib/store-context";
// mobx store
import type { IProjectPageStore } from "@/store/pages/project-page.store";
// plane-plus : pages du wiki et pages partagées (lot 6, voir PATCHES.md)
import type { IPlusWikiPageStore } from "@/plus/wiki/store";
import { getPlusWikiPageStore } from "@/plus/wiki/store";

export enum EPageStoreType {
  PROJECT = "PROJECT_PAGE",
  WORKSPACE = "WORKSPACE_PAGE", // plane-plus : wiki (lot 6)
}

export type TReturnType = {
  [EPageStoreType.PROJECT]: IProjectPageStore;
  [EPageStoreType.WORKSPACE]: IPlusWikiPageStore;
};

export const usePageStore = <T extends EPageStoreType>(storeType: T): TReturnType[T] => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("usePageStore must be used within StoreProvider");

  if (storeType === EPageStoreType.PROJECT) {
    return context.projectPages as TReturnType[T]; // plane-plus : deux types de store depuis le lot 6
  }
  if (storeType === EPageStoreType.WORKSPACE) {
    return getPlusWikiPageStore(context) as TReturnType[T];
  }

  throw new Error(`Invalid store type: ${storeType}`);
};
