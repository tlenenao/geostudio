// SPDX-License-Identifier: Apache-2.0
// SHELL-09 : parité des DTO des index d'attribut déclaratifs (couloir v0.6-I, GEO-08).
import type { components } from "./generated/core-schema";
import type { CollectionIndex, CollectionIndexKind } from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;

export type _CollectionIndex = Received<CollectionIndex, G["IndexRead"]>;
export type _CollectionIndexKind = Received<CollectionIndexKind, G["IndexRead"]["kind"]>;
