// SPDX-License-Identifier: Apache-2.0
import { registerWidget } from "../registry";
import { useVariableDefs, useVariables, useSetVariable } from "../VariablesContext";
import type { Variable } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { Input } from "../../ui/kit/Input";
import { Checkbox } from "../../ui/kit/Checkbox";

type Props = { variableId: string; label: string };

function controlFor(
  variable: Variable,
  value: unknown,
  onChange: (v: unknown) => void,
  disabled: boolean,
) {
  const type = variable.type ?? "string";
  if (type === "number") {
    return (
      <Input
        aria-label={variable.name}
        type="number"
        disabled={disabled}
        value={Number(value ?? 0)}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    );
  }
  if (type === "bool") {
    return (
      <Checkbox
        aria-label={variable.name}
        disabled={disabled}
        checked={Boolean(value)}
        onCheckedChange={(checked) => onChange(checked)}
      />
    );
  }
  if (type === "date") {
    return (
      <Input
        aria-label={variable.name}
        type="date"
        disabled={disabled}
        value={String(value ?? "")}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  return (
    <Input
      aria-label={variable.name}
      type="text"
      disabled={disabled}
      value={String(value ?? "")}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function registerVariableInputWidget(): void {
  registerWidget({
    type: "variableInput",
    label: t("widgetVariableInput.paletteLabel"),
    defaultProps: { variableId: "", label: "" } satisfies Props,
    defaultSize: { w: 3, h: 2 },
    configSchema: [
      {
        name: "variableId",
        type: "string",
        label: t("widgetVariableInput.variableConfig"),
        default: "",
      },
      { name: "label", type: "string", label: t("widgetVariableInput.labelConfig"), default: "" },
    ],
    PropsPanel: ({ props, onChange, variables = [] }) => {
      const { variableId, label } = props as Props;
      return (
        <div className="flex flex-col gap-2 text-sm">
          <label className="flex flex-col gap-1">
            {t("widgetVariableInput.variableAria")}
            <NativeSelect
              className="w-auto"
              value={variableId}
              onChange={(e) => onChange({ variableId: e.target.value, label })}
            >
              <option value="">{t("widgetVariableInput.chooseVariable")}</option>
              {variables
                .filter((v) => (v.type ?? "string") !== "record" && (v.type ?? "string") !== "list")
                .map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
            </NativeSelect>
          </label>
          <label className="flex flex-col gap-1">
            {t("widgetVariableInput.labelAria")}
            <Input
              value={label}
              onChange={(e) => onChange({ variableId, label: e.target.value })}
            />
          </label>
        </div>
      );
    },
    Component: ({ props, ctx }) => {
      const { variableId, label } = props as Props;
      const defs = useVariableDefs();
      const values = useVariables();
      const setVariable = useSetVariable();
      const variable = defs.find((v) => v.id === variableId);
      if (!variable) {
        return <p className="text-xs text-ink-2">{t("widgetVariableInput.notFound")}</p>;
      }
      const disabled = ctx.mode === "edit";
      return (
        <label className="flex flex-col gap-1 text-sm">
          {label || variable.name}
          {controlFor(
            variable,
            values[variable.name],
            (v) => setVariable(variable.name, v),
            disabled,
          )}
        </label>
      );
    },
  });
}
