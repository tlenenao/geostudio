// SPDX-License-Identifier: Apache-2.0
import { forwardRef } from "react";
import { cn } from "../../lib/utils";

/** Sélecteur de fichier natif : seul point du kit pour `<input type="file">`. */
export const FileInput = forwardRef<
  HTMLInputElement,
  Omit<React.InputHTMLAttributes<HTMLInputElement>, "type">
>(function FileInput({ className, ...props }, ref) {
  return <input ref={ref} type="file" className={cn("text-xs", className)} {...props} />;
});
