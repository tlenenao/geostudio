// SPDX-License-Identifier: Apache-2.0
import { ApiError } from "../api/ApiError";
import { t } from "../i18n";

/** Message distinct par cause d'échec de POST /compliance/users/{id}/erase (j08-006). */
export function eraseErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 404) return t("compliance.eraseNotFound");
    if (error.status === 403) return t("compliance.eraseForbidden");
    // Sur le `code` du problem+json, jamais sur le `detail` (traduit par le cœur).
    if (error.code === "confirmation_username_does_not_match") {
      return t("compliance.eraseConfirmMismatch");
    }
    if (error.code === "user_already_erased") return t("compliance.eraseAlreadyErased");
    if (error.code === "anonymization_lockout") return t("compliance.eraseLastHolder");
  }
  return t("compliance.eraseError");
}
