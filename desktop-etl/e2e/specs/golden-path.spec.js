// SPDX-License-Identifier: Apache-2.0
// desktop-etl/e2e/specs/golden-path.spec.js
//
// Chemin d'or bout-en-bout contre la vraie application Tauri (pas de mock
// réseau, pas de sidecar simulé) : palette -> canevas -> connexion ->
// paramétrage -> Enregistrer -> Exécuter -> statut "Terminé" -> fichier
// .gpkg réel sur disque. Sélecteurs vérifiés empiriquement contre le DOM
// réel par le contrôleur (session séparée avec accès Windows/CDP) --
// cf. desktop-etl-phase-fg-task-7-brief.md.
import { mkdtempSync, existsSync, statSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// Diagnostic uniquement sur échec (Tâche 8, investigation CI réelle) :
// capture une image + le DOM au moment où un test échoue, pour voir l'état
// réel de l'app plutôt que de deviner depuis les seuls logs WebDriver.
afterEach(async function () {
  if (this.currentTest?.state !== "failed") return;
  const diagDir = join(process.cwd(), "diagnostics");
  try {
    const { mkdirSync } = await import("node:fs");
    mkdirSync(diagDir, { recursive: true });
    await browser.saveScreenshot(join(diagDir, "failure.png"));
    const source = await browser.getPageSource();
    writeFileSync(join(diagDir, "failure.html"), source);
  } catch (err) {
    console.error("diagnostic capture failed:", err);
  }
});

const GEOJSON_INPUT = {
  type: "FeatureCollection",
  features: [
    { type: "Feature", properties: { label: "a" }, geometry: { type: "Point", coordinates: [1, 2] } },
    { type: "Feature", properties: { label: "b" }, geometry: { type: "Point", coordinates: [3, 4] } },
  ],
};

describe("desktop-etl golden path", () => {
  let workDir;
  let inputPath;
  let outputPath;

  before(() => {
    workDir = mkdtempSync(join(tmpdir(), "geostudio-e2e-"));
    inputPath = join(workDir, "input.geojson");
    outputPath = join(workDir, "output.gpkg");
    writeFileSync(inputPath, JSON.stringify(GEOJSON_INPUT));
  });

  after(() => {
    try {
      rmSync(workDir, { recursive: true, force: true });
    } catch {
      // Nettoyage best-effort : un échec ici ne doit jamais faire échouer
      // un test qui a déjà réussi (ou déjà échoué pour une autre raison).
    }
  });

  // Le champ de paramètre est un <input> dans un <label> dont le texte débute
  // par le nom du paramètre (le doublon aria-label a été retiré, REV-226).
  // Élément `tag` dont le texte vaut l'un des libellés (fr, en), quelle que soit
  // la langue retenue par le shell. `contains` pour les statuts rendus dans une
  // phrase, égalité stricte pour les boutons.
  const label = (tag, texts, partial = false) =>
    $(
      `//${tag}[${texts
        .map((txt) => (partial ? `contains(normalize-space(.), "${txt}")` : `normalize-space(.)="${txt}"`))
        .join(" or ")}]`,
    );

  // Texte exact : les boutons de la palette n'ont plus d'aria-label (WCAG 2.5.3).
  const paletteItem = (op) => $(`//button[@data-palette-item][normalize-space(.)="${op}"]`);

  const paramInput = (name) =>
    $(`//label[starts-with(normalize-space(.), "${name}")]//input`);

  // Connecte la poignée source d'un nœud à la poignée cible d'un autre.
  // Essaie d'abord `dragAndDrop` (WebdriverIO dispatche de vrais événements
  // pointer natifs sous le capot, ce qui a des chances de suffire à
  // déclencher la logique de connexion de @xyflow/react) ; si aucune arête
  // n'apparaît, se rabat sur une séquence `performActions` manuelle
  // (pointerDown/pointerMove/pointerUp) -- c'est la voie qui a dû être
  // utilisée via CDP brut lors de la vérification manuelle du contrôleur,
  // les MouseEvent synthétiques classiques n'y suffisant pas.
  async function connectHandles(sourceHandle, targetHandle) {
    await sourceHandle.dragAndDrop(targetHandle);
    const edgesAfterDragAndDrop = await $$(".react-flow__edge");
    if (edgesAfterDragAndDrop.length > 0) return;

    const sourceLocation = await sourceHandle.getLocation();
    const sourceSize = await sourceHandle.getSize();
    const targetLocation = await targetHandle.getLocation();
    const targetSize = await targetHandle.getSize();
    const sx = Math.round(sourceLocation.x + sourceSize.width / 2);
    const sy = Math.round(sourceLocation.y + sourceSize.height / 2);
    const tx = Math.round(targetLocation.x + targetSize.width / 2);
    const ty = Math.round(targetLocation.y + targetSize.height / 2);

    await browser.performActions([
      {
        type: "pointer",
        id: "mouse-connect",
        parameters: { pointerType: "mouse" },
        actions: [
          { type: "pointerMove", duration: 0, x: sx, y: sy },
          { type: "pointerDown", button: 0 },
          {
            type: "pointerMove",
            duration: 200,
            x: Math.round((sx + tx) / 2),
            y: Math.round((sy + ty) / 2),
          },
          { type: "pointerMove", duration: 200, x: tx, y: ty },
          { type: "pointerUp", button: 0 },
        ],
      },
    ]);
    await browser.releaseActions();

    const edgesAfterFallback = await $$(".react-flow__edge");
    if (edgesAfterFallback.length === 0) {
      throw new Error("connectHandles: aucune arête créée (dragAndDrop et performActions ont échoué)");
    }
  }

  it("creates, runs, and confirms a file-to-file pipeline", async function () {
    // Démarrage de l'app (spawn du sidecar + retry côté entry.tsx) peut
    // prendre plusieurs secondes -- jusqu'à 45s en pratique sur un runner CI
    // tout frais (binaire PyInstaller onefile ~124 Mo jamais exécuté avant,
    // extraction + scan antivirus potentiel, cf. entry.tsx et Tâche 8).
    // Exécution réelle du pipeline elle-même est rapide (fichier à 2
    // features) mais le budget global doit couvrir ce pire cas de démarrage.
    this.timeout(180_000);

    // 0. Langue : le shell suit `navigator.language` (L11, AUD-115), anglais sur
    // les runners CI. Les trois libellés traduits ci-dessous acceptent fr ET en
    // (helper `label`) : plus de rechargement pour épingler la langue. Le
    // `browser.refresh()` d'avant fermait la fenêtre WebView2 sur l'image
    // windows-2022 de fin novembre 2026 (« no such window: target window
    // already closed »).

    // 1. Signal de disponibilité : la palette n'apparaît qu'une fois la
    // connexion au sidecar établie et le catalogue d'op chargé -- doit
    // dépasser le budget de getSidecarConnectionWithRetry (45s, entry.tsx).
    // Sélecteur par nom d'op exact (`paletteItem`) : un `*=` sur le texte du
    // bouton collisionne dès qu'une description d'une AUTRE op cite
    // « writer.file » (transform.removeSrid le fait) et ajoute le mauvais nœud.
    // La palette s'ouvre sur les opérations essentielles : déplier le catalogue complet.
    const showAll = await label("button", ["Toutes les opérations", "All operations"], true);
    await showAll.waitForExist({ timeout: 60_000 });
    await showAll.click();
    const readerButton = await paletteItem("reader.file");
    await readerButton.waitForExist({ timeout: 10_000 });

    // 2. Ajout des deux nœuds (clic palette, pas de drag requis pour AJOUTER
    // un nœud -- le drag ne sert qu'à CONNECTER deux nœuds entre eux).
    await readerButton.click();
    const writerButton = await paletteItem("writer.file");
    await writerButton.click();

    await browser.waitUntil(async () => (await $$(".react-flow__node")).length === 2, {
      timeout: 10_000,
      timeoutMsg: "les deux nœuds reader.file/writer.file ne sont jamais apparus sur le canevas",
    });
    const nodes = await $$(".react-flow__node");
    const readerNode = nodes[0];
    const writerNode = nodes[1];

    // 3. Connexion reader.file (sortie, poignée droite) -> writer.file
    // (entrée, poignée gauche).
    const sourceHandle = await readerNode.$(".react-flow__handle-right.source");
    const targetHandle = await writerNode.$(".react-flow__handle-left.target");
    await connectHandles(sourceHandle, targetHandle);

    // 4. Sélection + paramétrage de reader.file.
    await readerNode.click();
    const readerPathInput = await paramInput('path');
    await readerPathInput.waitForExist({ timeout: 10_000 });
    await readerPathInput.setValue(inputPath);

    // 5. Sélection + paramétrage de writer.file. Le driver GDAL a un défaut
    // serveur ("GPKG") mais le champ n'est jamais pré-rempli côté client
    // (params: {} à la création du nœud) -- le remplir explicitement est
    // nécessaire, pas seulement prudent.
    await writerNode.click();
    const writerPathInput = await paramInput('path');
    await writerPathInput.waitForExist({ timeout: 10_000 });
    await writerPathInput.setValue(outputPath);
    const writerDriverInput = await paramInput('driver');
    await writerDriverInput.setValue("GPKG");

    // 6. Enregistrement -- fait passer la page de /pipelines/new à
    // /pipelines/{pk}/edit (MemoryRouter), ce qui révèle le panneau
    // d'exécution (PipelineRunPanel n'est monté que si pk !== null).
    const saveButton = await label("button", ["Enregistrer", "Save"]);
    await saveButton.waitForEnabled({ timeout: 10_000 });
    await saveButton.click();

    const runButton = await label("button", ["Exécuter", "Run"]);
    await runButton.waitForExist({ timeout: 20_000 });

    // 7. Exécution.
    await runButton.click();

    // 8. Attente du statut terminal. PipelineRunPanel rend le libellé traduit
    // jobStatusLabel("succeeded") = "Terminé" (glossaire i18n, clé
    // jobStatus.succeeded) dans un <span>. "span*=Terminé" : "*=" sans préfixe
    // de balise compile vers
    // la stratégie WebDriver "partial link text", qui ne matche QUE les
    // éléments <a> (limitation du protocole, pas de WebdriverIO) -- contre
    // un <span> ça n'attend jamais, silencieusement, jusqu'au timeout de
    // 30s. Trouvé en exécutant réellement ce test sur Windows (Tâche 7) : le
    // test échouait après 30s sur cette seule ligne, sans jamais atteindre
    // l'assertion de fichier plus bas. Préfixer par la balise réelle force
    // la vraie recherche de texte au lieu de la stratégie "link text".
    const successStatus = await label("span", ["Terminé", "Completed"], true);
    await successStatus.waitForExist({ timeout: 30_000 });

    // 9. Preuve réelle : le fichier .gpkg a bien été écrit sur disque par le
    // sidecar (le statut UI seul ne le prouve pas).
    expect(existsSync(outputPath)).toBe(true);
    expect(statSync(outputPath).size).toBeGreaterThan(0);
  });
});
