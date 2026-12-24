// SPDX-License-Identifier: Apache-2.0
import { registerWidget } from "../../registry";
import { t } from "../../../i18n";
import "../../../i18n/domains/widgetForm";
import "../../../i18n/domains/misc";
import { FormComponent } from "./FormComponent";
import { FormPropsPanel } from "./FormPropsPanel";

export {
  applyDomains,
  isFieldVisible,
  localizeField,
  mediaAttrs,
  validateField,
  type FormField,
} from "./formLogic";
export { MultiChoiceInput, FieldInput } from "./fieldInputs";

export function registerFormWidget(): void {
  registerWidget({
    type: "form",
    label: t("widgetForm.paletteLabel"),
    defaultProps: {
      dataSourceId: "",
      fields: [],
      submitLabel: t("widgetForm.submitDefault"),
      geometryType: null,
    },
    defaultSize: { w: 4, h: 6 },
    // `fields` est array-shaped (hors de portée) ; `geometryType` est un
    // enum nullable qui ne rentre pas dans les 4 types de
    // WidgetPropDescriptor — laissé de côté plutôt que forcé.
    configSchema: [
      {
        name: "dataSourceId",
        type: "dataSource",
        label: t("widgetForm.dataSourceConfig"),
        default: "",
      },
      {
        name: "submitLabel",
        type: "string",
        label: t("widgetForm.submitLabelConfig"),
        default: t("widgetForm.submitDefault"),
      },
    ],
    events: ["submitted", "failed"],
    actions: ["reset", "loadRecord"],
    PropsPanel: FormPropsPanel,
    Component: FormComponent,
  });
}
