// SPDX-License-Identifier: Apache-2.0
// Couche visuelle des toasts (Radix Toast), chargée paresseusement par ToastProvider : Radix
// Toast et ses dépendances sortent de la charge initiale (SHELL-02).
import * as ToastPrimitive from "@radix-ui/react-toast";
import type { ToastEntry } from "./ToastProvider";

export default function ToastLayer({
  toasts,
  dismiss,
}: {
  toasts: ToastEntry[];
  dismiss: (id: string) => void;
}) {
  return (
    <ToastPrimitive.Provider>
      {toasts.map((toast) => (
        <ToastPrimitive.Root
          key={toast.id}
          duration={4000}
          onOpenChange={(open) => {
            if (!open) dismiss(toast.id);
          }}
          role={toast.variant === "error" ? "alert" : "status"}
          className={
            toast.variant === "error"
              ? "rounded-md border border-danger bg-surface px-4 py-3 text-sm text-danger shadow-md"
              : "rounded-md border border-rule bg-surface px-4 py-3 text-sm text-ink shadow-md"
          }
        >
          <ToastPrimitive.Description>{toast.message}</ToastPrimitive.Description>
        </ToastPrimitive.Root>
      ))}
      <ToastPrimitive.Viewport className="fixed bottom-4 right-4 z-[100] flex w-80 flex-col gap-2 outline-none" />
    </ToastPrimitive.Provider>
  );
}
