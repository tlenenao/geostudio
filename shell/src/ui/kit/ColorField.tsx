// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from "react";
import { Input } from "./Input";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";

const HEX_COLOR = /^#[0-9a-fA-F]{6}$/;

export function ColorField({
  value,
  onValueChange,
  "aria-label": ariaLabel,
}: {
  value: string;
  onValueChange: (value: string) => void;
  "aria-label": string;
}) {
  const [text, setText] = useState(value);

  useEffect(() => {
    setText(value);
  }, [value]);

  return (
    <div className="flex items-center gap-2">
      <input
        type="color"
        aria-label={t("colorField.pickerAria", { label: ariaLabel })}
        value={value}
        onChange={(e) => {
          setText(e.target.value);
          onValueChange(e.target.value);
        }}
        className="h-control w-control cursor-pointer rounded-md border border-control bg-surface p-0.5"
      />
      <Input
        aria-label={ariaLabel}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          if (HEX_COLOR.test(e.target.value)) {
            onValueChange(e.target.value);
          }
        }}
        className="w-28 font-mono"
      />
    </div>
  );
}
