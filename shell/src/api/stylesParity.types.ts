// SPDX-License-Identifier: Apache-2.0
// SHELL-09 : parité des DTO d'import de style (SLD UX-24, projet QGIS REV-541).
import type { components } from "./generated/core-schema";
import type { QgisProjectImport, SldImport } from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;

export type _QgisProjectImport = Received<QgisProjectImport, G["QgsImportResult"]>;
export type _SldImport = Received<SldImport, G["SldImportResult"]>;
