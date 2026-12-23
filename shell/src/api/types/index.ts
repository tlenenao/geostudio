// SPDX-License-Identifier: Apache-2.0
// DTO et documents du shell, découpés par domaine (REV-464). Les types identiques au schéma
// généré en sont des alias (`components["schemas"][…]`) ; parité : src/api/*Parity.types.ts.
export type * from "./items";
export type * from "./identity";
export type * from "./services";
export type * from "./maps";
export type * from "./collections";
export type * from "./identityClient";
export type * from "./itemClient";
export type * from "./apps";
export type * from "./automation";
