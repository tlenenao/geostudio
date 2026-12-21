// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CollectionAdmin } from "../api/types";
import { EditCollectionPanel } from "./EditCollectionPanel";

// Radix (kit : Checkbox, Slider) appelle ResizeObserver, absent de jsdom : stub local au fichier.
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

// jsdom n'implémente pas ces API navigateur consommées par Radix Select
// (piège n°10) — stub local à ce fichier.
if (!Element.prototype.hasPointerCapture) {
  Element.prototype.hasPointerCapture = () => false;
}
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {};
}

// Ce fichier n'existait pas avant SP-40/Task 12 (vérifié — aucun autre
// panneau de shell/src/shell/*.tsx n'a de fichier de test dédié : ils sont
// tous testés en intégration via leur page admin parente, ex.
// CollectionsAdminPage.test.tsx). On isole ici EditCollectionPanel en
// mockant tout le module "../api/hooks" (patron déjà utilisé ailleurs dans
// ce dépôt pour isoler un composant de son SDK, ex. src/builder/EChart.test.tsx
// avec vi.hoisted), ce qui évite d'avoir besoin de QueryClientProvider/
// ItemClientProvider/MSW — le composant ne consomme que useUpdateCollection,
// useInstanceInfo et (depuis SP-41) useMetadataCatalog.
const {
  mockUseUpdateCollection,
  mockUseInstanceInfo,
  mockUseMetadataCatalog,
  mockUseCollectionSchema,
  mockUseCollectionIndexes,
  mockUseMe,
} = vi.hoisted(() => ({
  mockUseUpdateCollection: vi.fn(),
  mockUseInstanceInfo: vi.fn(),
  mockUseMetadataCatalog: vi.fn(),
  mockUseCollectionSchema: vi.fn(),
  mockUseCollectionIndexes: vi.fn(),
  mockUseMe: vi.fn(),
}));

vi.mock("../api/hooks", () => ({
  useUpdateCollection: mockUseUpdateCollection,
  useInstanceInfo: mockUseInstanceInfo,
  useMetadataCatalog: mockUseMetadataCatalog,
  useCollectionSchema: mockUseCollectionSchema,
  useMe: mockUseMe,
}));

vi.mock("../api/domains/collectionIndexes.hooks", () => ({
  useCollectionIndexes: mockUseCollectionIndexes,
  useCreateCollectionIndex: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
  useDeleteCollectionIndex: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
}));

const baseCollection: CollectionAdmin = {
  id: "incidents",
  title: "Incidents",
  description: "",
  tableName: "incidents",
  isPublic: false,
  editable: true,
  geometryType: "Point",
  srid: 4326,
  pkColumn: "id",
  permissions: { read: true, write: true, delete: false, share: true },
  featureCount: 3,
  owner: "admin",
  attachmentFields: [],
  sensitiveFields: [],
  license: "",
  licenseUri: "",
  producer: "",
  contact: "",
  updateFrequency: "",
  lineage: "",
  language: "fr",
  version: "",
  temporalStart: null,
  temporalEnd: null,
};

beforeEach(() => {
  mockUseMe.mockReturnValue({ data: { privileges: ["admin.collections.manage"] } });
  mockUseCollectionIndexes.mockReturnValue({ error: null, isSuccess: false, isError: false });
  mockUseUpdateCollection.mockReturnValue({
    mutateAsync: vi.fn().mockResolvedValue(undefined),
    isPending: false,
    isError: false,
  });
  mockUseInstanceInfo.mockReturnValue({ data: { readOnly: false } });
  mockUseMetadataCatalog.mockReturnValue({
    data: {
      licenses: [
        {
          id: "etalab-2.0",
          label: "Licence Ouverte / Open Licence 2.0 (Etalab)",
          dcatUri: null,
          spdxId: "etalab-2.0",
        },
        { id: "other", label: "Autre (URI à saisir)", dcatUri: null, spdxId: "other" },
      ],
      frequencies: [{ id: "monthly", label: "Mensuelle" }],
      languages: [
        { id: "fr", label: "Français" },
        { id: "en", label: "Anglais" },
      ],
      inspireThemes: [
        { id: "hy", label: "Hydrographie", uri: "http://inspire.ec.europa.eu/theme/hy" },
      ],
    },
  });
  mockUseCollectionSchema.mockReturnValue({
    data: {
      collection: "incidents",
      pk: "id",
      geometry: { column: "geom", type: "Point", srid: 4326 },
      fields: [
        { name: "titre", type: "string", required: false },
        { name: "gravite", type: "integer", required: false },
      ],
    },
    isLoading: false,
  });
});

describe("EditCollectionPanel — onglet Général", () => {
  it("édite le titre, la description et bascule public/éditable", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Titre"), "!");
    await userEvent.type(screen.getByLabelText("Description"), "d");
    await userEvent.click(screen.getByLabelText("Public"));
    await userEvent.click(screen.getByLabelText("Éditable"));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        title: "Incidents!",
        description: "d",
        isPublic: true,
        editable: false,
      }),
    );
  });
});

describe("EditCollectionPanel — champs attachment (SP-40)", () => {
  it("affiche les champs attachment déjà déclarés", async () => {
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, attachmentFields: [{ key: "photos", label: "Photos" }] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Pièces jointes" }));
    expect(screen.getByDisplayValue("photos")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Photos")).toBeInTheDocument();
  });

  it("ajoute puis soumet un nouveau champ attachment", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, attachmentFields: [] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Pièces jointes" }));

    // Ordre corrigé par rapport au texte littéral du brief (piège n°3) :
    // cliquer "Ajouter un champ" avant d'avoir tapé une clé/un libellé
    // serait un no-op (addAttachmentField renvoie tôt sur draft vide),
    // laissant attachmentFields à [] au moment du submit — l'assertion
    // finale serait irréalisable. Ordre réel exercé : taper, puis ajouter,
    // puis soumettre.
    await userEvent.type(screen.getByLabelText("Clé du champ"), "documents");
    await userEvent.type(screen.getByLabelText("Libellé du champ"), "Documents");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un champ" }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({ attachmentFields: [{ key: "documents", label: "Documents" }] }),
    );
  });

  it("refuse d'ajouter un champ dont la clé existe déjà", async () => {
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, attachmentFields: [{ key: "photos", label: "Photos" }] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Pièces jointes" }));
    await userEvent.type(screen.getByLabelText("Clé du champ"), "photos");
    await userEvent.type(screen.getByLabelText("Libellé du champ"), "Doublon");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un champ" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });

  it("supprime un champ attachment existant", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, attachmentFields: [{ key: "photos", label: "Photos" }] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Pièces jointes" }));
    await userEvent.click(screen.getByRole("button", { name: "Retirer" }));
    expect(screen.queryByDisplayValue("photos")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(expect.objectContaining({ attachmentFields: [] }));
  });
});

describe("EditCollectionPanel — champs sensibles (GAP-22)", () => {
  it("affiche les champs réels de la collection à cocher", async () => {
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Champs sensibles" }));
    expect(screen.getByLabelText("titre")).toBeInTheDocument();
    expect(screen.getByLabelText("gravite")).toBeInTheDocument();
  });

  it("documente l'absence d'exception propriétaire (REV-270/P15.05)", async () => {
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Champs sensibles" }));
    expect(screen.getByText(/aucune exception pour le propriétaire/)).toBeInTheDocument();
  });

  it("précoche les champs déjà déclarés sensibles", async () => {
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, sensitiveFields: ["titre"] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Champs sensibles" }));
    expect(screen.getByLabelText("titre")).toBeChecked();
    expect(screen.getByLabelText("gravite")).not.toBeChecked();
  });

  it("coche un champ puis soumet sensitiveFields", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, sensitiveFields: [] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Champs sensibles" }));
    await userEvent.click(screen.getByLabelText("titre"));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({ sensitiveFields: ["titre"] }),
    );
  });

  it("décoche un champ déjà sensible puis soumet sensitiveFields sans lui", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, sensitiveFields: ["titre", "gravite"] }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Champs sensibles" }));
    await userEvent.click(screen.getByLabelText("titre"));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({ sensitiveFields: ["gravite"] }),
    );
  });

  it("n'envoie pas sensitiveFields quand il est inchangé (GAP-22, c01-001)", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledTimes(1);
    expect(mutateAsync.mock.calls[0][0]).not.toHaveProperty("sensitiveFields");
  });
});

describe("EditCollectionPanel — métadonnées ouvertes (SP-41)", () => {
  it("affiche les valeurs déjà déclarées", async () => {
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, producer: "Ma Régie", version: "1.0" }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    expect(screen.getByLabelText("Producteur")).toHaveValue("Ma Régie");
    expect(screen.getByLabelText("Version")).toHaveValue("1.0");
  });

  it("soumet une licence choisie", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    await userEvent.click(screen.getByRole("combobox", { name: "Licence" }));
    await userEvent.click(
      await screen.findByRole("option", { name: "Licence Ouverte / Open Licence 2.0 (Etalab)" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(expect.objectContaining({ license: "etalab-2.0" }));
  });

  it("révèle le champ URI seulement pour la licence Autre", async () => {
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    expect(screen.queryByLabelText("URI de la licence")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("combobox", { name: "Licence" }));
    await userEvent.click(await screen.findByRole("option", { name: "Autre (URI à saisir)" }));
    expect(screen.getByLabelText("URI de la licence")).toBeInTheDocument();
  });

  it("envoie une chaîne vide quand la licence redevient non déclarée", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, license: "etalab-2.0" }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    // Fait basculer explicitement le Select Licence vers le sentinel UNSET
    // ("Aucune licence déclarée") — sans ce clic, ce test ne fait que
    // revérifier un round-trip inchangé et laisse le ternaire
    // `license === UNSET ? "" : license` de submit() non exercé.
    await userEvent.click(screen.getByRole("combobox", { name: "Licence" }));
    await userEvent.click(await screen.findByRole("option", { name: "Aucune licence déclarée" }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(expect.objectContaining({ license: "" }));
  });

  it("envoie une chaîne vide quand la fréquence de mise à jour redevient non renseignée", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, updateFrequency: "monthly" }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    // Même vérification que ci-dessus pour le ternaire jumeau
    // `updateFrequency === UNSET ? "" : updateFrequency`.
    await userEvent.click(screen.getByRole("combobox", { name: "Fréquence de mise à jour" }));
    await userEvent.click(await screen.findByRole("option", { name: "Non renseignée" }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(expect.objectContaining({ updateFrequency: "" }));
  });

  it("envoie null pour une emprise temporelle non renseignée", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({ temporalStart: null, temporalEnd: null }),
    );
  });

  it("envoie les mots-clés et le thème INSPIRE", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(<EditCollectionPanel collection={baseCollection} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    await userEvent.type(
      screen.getByLabelText("Mots-clés (séparés par des virgules)"),
      "eau, rivière ,",
    );
    await userEvent.click(screen.getByRole("combobox", { name: "Thème INSPIRE" }));
    await userEvent.click(await screen.findByRole("option", { name: "Hydrographie" }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({ keywords: ["eau", "rivière"], inspireTheme: "hy" }),
    );
  });

  it("édite producteur, contact, généalogie, version, emprise temporelle et l'URI de licence Autre", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{ ...baseCollection, license: "other" }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    await userEvent.type(screen.getByLabelText("URI de la licence"), "u");
    await userEvent.type(screen.getByLabelText("Producteur"), "p");
    await userEvent.type(screen.getByLabelText("Contact"), "c");
    await userEvent.type(screen.getByLabelText("Généalogie"), "g");
    await userEvent.type(screen.getByLabelText("Version"), "1");
    fireEvent.change(screen.getByLabelText("Début de l'emprise temporelle"), {
      target: { value: "2026-01-01" },
    });
    fireEvent.change(screen.getByLabelText("Fin de l'emprise temporelle"), {
      target: { value: "2026-01-02" },
    });
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        licenseUri: "u",
        producer: "p",
        contact: "c",
        lineage: "g",
        version: "1",
        temporalStart: "2026-01-01",
        temporalEnd: "2026-01-02",
      }),
    );
  });

  it("n'envoie plus l'URI de licence quand la licence n'est plus « other » (j07-019) ni un contact inchangé", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseUpdateCollection.mockReturnValue({ mutateAsync, isPending: false, isError: false });
    render(
      <EditCollectionPanel
        collection={{
          ...baseCollection,
          license: "other",
          licenseUri: "https://example.org/ancienne",
          contact: "Service SIG",
        }}
        onClose={vi.fn()}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "Métadonnées ouvertes" }));
    await userEvent.click(screen.getByRole("combobox", { name: "Licence" }));
    await userEvent.click(await screen.findByRole("option", { name: /Licence Ouverte/ }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    const payload = mutateAsync.mock.calls[0][0];
    expect(payload.licenseUri).toBe("");
    expect(payload).not.toHaveProperty("contact");
  });

  it("masque l'onglet Index sans le privilège admin.collections.manage", () => {
    mockUseMe.mockReturnValue({ data: { privileges: ["data.manage"] } });
    render(<EditCollectionPanel collection={baseCollection} onClose={() => {}} />);
    expect(screen.queryByRole("tab", { name: "Index" })).not.toBeInTheDocument();
  });

  it("affiche l'onglet Index avec le privilège", () => {
    render(<EditCollectionPanel collection={baseCollection} onClose={() => {}} />);
    expect(screen.getByRole("tab", { name: "Index" })).toBeInTheDocument();
  });
});
