// SPDX-License-Identifier: Apache-2.0
import {
  createContext,
  lazy,
  Suspense,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import { t } from "../../i18n";

type ToastVariant = "success" | "error";
export type ToastEntry = { id: string; message: string; variant: ToastVariant };

type ToastContextValue = {
  showToast: (message: string, options?: { variant?: ToastVariant }) => void;
};

// Radix Toast (Provider, racines, viewport) chargé hors de la charge initiale (SHELL-02).
const ToastLayer = lazy(() => import("./ToastLayer"));

const ToastContext = createContext<ToastContextValue | null>(null);

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error(t("toast.providerMissing"));
  }
  return ctx;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastEntry[]>([]);

  const showToast = useCallback((message: string, options?: { variant?: ToastVariant }) => {
    const id = crypto.randomUUID();
    const variant = options?.variant ?? "success";
    setToasts((prev) => [...prev, { id, message, variant }]);
  }, []);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((toast) => toast.id !== id));
  }, []);

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <Suspense fallback={null}>
        <ToastLayer toasts={toasts} dismiss={dismiss} />
      </Suspense>
    </ToastContext.Provider>
  );
}
