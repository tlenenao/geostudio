// SPDX-License-Identifier: Apache-2.0
// OidcAuthProvider (REV-267, chargé à la demande) : passerelle react-oidc-context -> useAuth().
import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AppConfig } from "../config";

const oidc: {
  isLoading: boolean;
  isAuthenticated: boolean;
  user:
    | {
        profile: {
          preferred_username?: string;
          sub?: string;
          iss?: string;
          aud?: string | string[];
        };
        access_token: string;
      }
    | undefined;
  error: Error | undefined;
  signinRedirect: ReturnType<typeof vi.fn>;
  signoutRedirect: ReturnType<typeof vi.fn>;
  signinSilent: ReturnType<typeof vi.fn>;
} = {
  isLoading: false,
  isAuthenticated: false,
  user: undefined,
  error: undefined,
  signinRedirect: vi.fn(),
  signoutRedirect: vi.fn(),
  signinSilent: vi.fn(),
};
vi.mock("react-oidc-context", () => ({
  useAuth: () => oidc,
  AuthProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

let releasePurge = () => {};
const purgeOfflineOnSignOut = vi.fn(() => new Promise<void>((res) => (releasePurge = res)));
vi.mock("../offline/useOutbox", () => ({ purgeOfflineOnSignOut }));

const i18n = { has: false, current: "fr", set: vi.fn() };
vi.mock("../i18n", async (orig) => ({
  ...(await orig<typeof import("../i18n")>()),
  hasLocalePreference: () => i18n.has,
  getLocale: () => i18n.current,
  setLocalePreference: (l: string) => i18n.set(l),
}));

const { default: OidcAuthProvider } = await import("./OidcAuthProvider");
const { useAuth: useAuthHook } = await import("./useAuth");

const config = {
  authMode: "oidc",
  coreUrl: "http://core.test",
  oidcAuthority: "http://kc",
  oidcClientId: "c",
  oidcRedirectUri: "http://localhost/",
} as unknown as AppConfig;

function renderAuth(signInOnMount = false) {
  return renderHook(() => useAuthHook(), {
    wrapper: ({ children }) => (
      <OidcAuthProvider config={config} signInOnMount={signInOnMount}>
        {children}
      </OidcAuthProvider>
    ),
  });
}

beforeEach(() => {
  oidc.isLoading = false;
  oidc.isAuthenticated = false;
  oidc.user = undefined;
  oidc.error = undefined;
  oidc.signinRedirect.mockReset();
  oidc.signoutRedirect.mockReset();
  oidc.signinSilent.mockReset();
  i18n.has = false;
  i18n.current = "fr";
  i18n.set.mockReset();
});

describe("OidcAuthProvider -> useAuth", () => {
  it("reflects the oidc-client loading/authenticated/username/error state", () => {
    oidc.isLoading = true;
    oidc.isAuthenticated = true;
    oidc.user = {
      profile: { preferred_username: "alice", iss: "http://kc", aud: "c" },
      access_token: "tok-1",
    };
    oidc.error = new Error("boom");
    const { result } = renderAuth();
    expect(result.current.isLoading).toBe(true);
    expect(result.current.isAuthenticated).toBe(true);
    expect(result.current.username).toBe("alice");
    expect(result.current.error).toBe("boom");
    expect(result.current.getAccessToken()).toBe("tok-1");
  });

  it("reports no username, no error and no access token when signed out", () => {
    const { result } = renderAuth();
    expect(result.current.username).toBeNull();
    expect(result.current.error).toBeNull();
    expect(result.current.getAccessToken()).toBeUndefined();
  });

  it("signIn triggers oidc signinRedirect", () => {
    const { result } = renderAuth();
    result.current.signIn();
    expect(oidc.signinRedirect).toHaveBeenCalledTimes(1);
  });

  it("chaque redirection de connexion porte un nonce neuf (REV-422)", () => {
    sessionStorage.clear();
    const { result } = renderAuth();
    result.current.signIn();
    result.current.reauthenticate?.();
    const [a, b] = oidc.signinRedirect.mock.calls.map((c) => c[0].nonce);
    expect(a).toMatch(/^[\w-]{20,}$/);
    expect(b).toMatch(/^[\w-]{20,}$/);
    expect(a).not.toBe(b);
  });

  it("accepte un ID Token dont iss est l'autorité et aud contient le client (REV-422)", () => {
    oidc.isAuthenticated = true;
    oidc.user = { profile: { iss: "http://kc/", aud: ["other", "c"] }, access_token: "tok" };
    const { result } = renderAuth();
    expect(result.current.isAuthenticated).toBe(true);
    expect(result.current.error).toBeNull();
  });

  it.each([
    ["iss", { iss: "http://evil", aud: "c" }],
    ["aud", { iss: "http://kc", aud: "other" }],
    ["aud absent", { iss: "http://kc" }],
  ])("refuse un ID Token au %s inattendu (REV-422)", (_label, profile) => {
    oidc.isAuthenticated = true;
    oidc.user = { profile: { preferred_username: "mallory", ...profile }, access_token: "tok" };
    const { result } = renderAuth();
    expect(result.current.isAuthenticated).toBe(false);
    expect(result.current.username).toBeNull();
    expect(result.current.getAccessToken()).toBeUndefined();
    expect(result.current.error).toMatch(/id token/i);
  });

  it("signOut révoque côté cœur les jetons déjà émis avant de rediriger (REV-423)", async () => {
    oidc.isAuthenticated = true;
    oidc.user = { profile: { iss: "http://kc", aud: "c" }, access_token: "tok-9" };
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal("fetch", fetchMock);
    try {
      const { result } = renderAuth();
      result.current.signOut();
      releasePurge();
      await vi.waitFor(() => expect(oidc.signoutRedirect).toHaveBeenCalledTimes(1));
      expect(fetchMock).toHaveBeenCalledWith(
        "http://core.test/v1/me/sign-out",
        expect.objectContaining({
          method: "POST",
          keepalive: true,
          headers: { Authorization: "Bearer tok-9" },
        }),
      );
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("signOut redirige même si la révocation côté cœur échoue", async () => {
    oidc.isAuthenticated = true;
    oidc.user = { profile: { iss: "http://kc", aud: "c" }, access_token: "tok-9" };
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("offline"))),
    );
    try {
      const { result } = renderAuth();
      result.current.signOut();
      releasePurge();
      await vi.waitFor(() => expect(oidc.signoutRedirect).toHaveBeenCalledTimes(1));
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("signOut purge les données de collecte locales puis redirige (ADR 0038 option 3)", async () => {
    const { result } = renderAuth();
    result.current.signOut();
    expect(purgeOfflineOnSignOut).toHaveBeenCalledTimes(1);
    expect(oidc.signoutRedirect).not.toHaveBeenCalled(); // la redirection attend la purge
    releasePurge();
    await vi.waitFor(() => expect(oidc.signoutRedirect).toHaveBeenCalledTimes(1));
  });

  it("renewToken renvoie le jeton du signinSilent, ou undefined s'il échoue", async () => {
    const { result } = renderAuth();
    oidc.signinSilent.mockResolvedValueOnce({ access_token: "tok-2" });
    expect(await result.current.renewToken?.()).toBe("tok-2");
    oidc.signinSilent.mockResolvedValueOnce(null);
    expect(await result.current.renewToken?.()).toBeUndefined();
    oidc.signinSilent.mockRejectedValueOnce(new Error("iframe timeout"));
    expect(await result.current.renewToken?.()).toBeUndefined();
  });

  it("un seul signinSilent pour des renouvellements concurrents, même d'un rendu à l'autre", async () => {
    // Le refresh est à usage unique (refreshTokenMaxReuse: 0) : deux refresh parallèles avec le
    // même jeton font révoquer la session par Keycloak. Chaque rendu recrée renewToken, donc
    // l'ItemClient (App.tsx) : le partage doit survivre au rendu, pas vivre dans un client.
    const { result, rerender } = renderAuth();
    let release: (u: { access_token: string }) => void = () => {};
    oidc.signinSilent.mockReturnValueOnce(new Promise((res) => (release = res)));
    const first = result.current.renewToken!();
    rerender();
    const second = result.current.renewToken!();
    release({ access_token: "tok-3" });
    expect(await Promise.all([first, second])).toEqual(["tok-3", "tok-3"]);
    expect(oidc.signinSilent).toHaveBeenCalledTimes(1);
    // Terminé : le renouvellement suivant repart bien vers Keycloak.
    oidc.signinSilent.mockResolvedValueOnce({ access_token: "tok-4" });
    expect(await result.current.renewToken!()).toBe("tok-4");
    expect(oidc.signinSilent).toHaveBeenCalledTimes(2);
  });

  it("reauthenticate force une connexion complète, au plus une fois par 5 minutes (S05)", () => {
    sessionStorage.clear();
    const { result } = renderAuth();
    result.current.reauthenticate?.();
    expect(oidc.signinRedirect).toHaveBeenCalledTimes(1);
    expect(oidc.signinRedirect.mock.calls[0][0]).toMatchObject({ prompt: "login" });
    result.current.reauthenticate?.();
    expect(oidc.signinRedirect).toHaveBeenCalledTimes(1);
  });

  it("signInOnMount enchaîne sur la redirection une seule fois (connexion demandée depuis /public)", () => {
    const { rerender } = renderAuth(true);
    expect(oidc.signinRedirect).toHaveBeenCalledTimes(1);
    rerender();
    expect(oidc.signinRedirect).toHaveBeenCalledTimes(1);
  });

  it("sans signInOnMount, aucune redirection automatique", () => {
    renderAuth(false);
    expect(oidc.signinRedirect).not.toHaveBeenCalled();
  });
});

// Q09 : AUD-019, le claim `locale` amorce la langue au 1er login, jamais contre un choix explicite.
describe("claim OIDC locale", () => {
  const login = (locale: string) => {
    oidc.user = { profile: { locale } as never, access_token: "t" };
  };

  it("adopte une locale supportée différente de l'active", () => {
    login("en-GB");
    renderAuth();
    expect(i18n.set).toHaveBeenCalledWith("en");
  });

  it.each([
    ["locale déjà active", "fr", false],
    ["locale non supportée", "de", false],
    ["préférence explicite déjà posée", "en", true],
  ])("%s : rien ne change", (_l, locale, has) => {
    i18n.has = has;
    login(locale);
    renderAuth();
    expect(i18n.set).not.toHaveBeenCalled();
  });
});
