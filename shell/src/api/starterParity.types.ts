// SPDX-License-Identifier: Apache-2.0
// SHELL-09 : parité des DTO du parcours de démarrage (app.starter, couloir v0.5-F).
import type { components } from "./generated/core-schema";
import type { CreatedItemRef, LoadedSample, PropagationReport, SampleInfo } from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;

export type _SampleInfo = Received<SampleInfo, G["SampleInfo"]>;
export type _LoadedSample = Received<LoadedSample, G["LoadedSample"]>;
export type _CreatedItemRef = Received<CreatedItemRef, G["CreatedItem"]>;
export type _PropagationReport = Received<PropagationReport, G["PropagationReport"]>;
