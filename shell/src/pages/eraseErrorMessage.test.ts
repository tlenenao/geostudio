// SPDX-License-Identifier: Apache-2.0
import { describe, expect, test } from "vitest";
import { ApiError } from "../api/ApiError";
import { t } from "../i18n";
import { eraseErrorMessage } from "./eraseErrorMessage";

// Re-revue T10-12 I2 : le cœur traduit le `detail` (fr par défaut) ; seul `code` est fiable.
describe("eraseErrorMessage", () => {
  test.each([
    ["user_already_erased", "Utilisateur déjà anonymisé", "compliance.eraseAlreadyErased"],
    [
      "confirmation_username_does_not_match",
      "Le nom ne correspond pas",
      "compliance.eraseConfirmMismatch",
    ],
    ["anonymization_lockout", "Dernier administrateur", "compliance.eraseLastHolder"],
  ])("409 %s (detail en français) donne son message", (code, detail, key) => {
    expect(eraseErrorMessage(new ApiError(409, { code, detail }))).toBe(t(key as never));
  });

  test("un 409 de code inconnu ne prétend pas « dernier administrateur »", () => {
    const message = eraseErrorMessage(new ApiError(409, { code: "autre", detail: "x" }));
    expect(message).toBe(t("compliance.eraseError"));
  });
});
