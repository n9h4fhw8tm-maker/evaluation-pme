import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, type Page, test } from "@playwright/test";

/**
 * Parcours complet sur un dossier fictif (SPEC §14 et §15, phase 7) : création, import de trois
 * dépôts CSV, validation, retraitement, analyse, choix des méthodes, paramètres de marché,
 * synthèse, exports PDF / Excel / JSON, versions, rechargement de la sauvegarde.
 * Critère : aucune erreur (console, exception, réponse d'API en erreur) sur tout le parcours.
 * Données : frontend/e2e/donnees/ (fictives, générées par tools/generer_donnees_e2e.py).
 */

const DONNEES = path.join(import.meta.dirname, "donnees");
const DEPOTS = ["exemple_2023.csv", "exemple_2024.csv", "exemple_2025.csv"].map((f) =>
  path.join(DONNEES, f),
);

function surveiller(page: Page): string[] {
  const erreurs: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") erreurs.push(`console : ${m.text()}`);
  });
  page.on("pageerror", (e) => erreurs.push(`exception : ${e.message}`));
  page.on("response", (r) => {
    if (r.url().includes("/api/") && r.status() >= 400)
      erreurs.push(`API ${r.status()} : ${r.request().method()} ${r.url()}`);
  });
  page.on("dialog", (d) => void d.accept());
  return erreurs;
}

async function etape(page: Page, libelle: string) {
  await page.getByRole("link", { name: new RegExp(`^\\d+\\s*${libelle}$`) }).click();
}

async function telecharger(page: Page, index: number): Promise<Buffer> {
  const [fichier] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Télécharger" }).nth(index).click(),
  ]);
  return readFileSync(await fichier.path());
}

test("parcours complet d'une évaluation, sans erreur", async ({ page }) => {
  const erreurs = surveiller(page);

  // 0. Réglages : conseiller émetteur de la présentation client
  await page.goto("/");
  await page.getByRole("link", { name: "Réglages" }).click();
  await page.getByLabel("Nom du conseiller").fill("Jean Exemple");
  await page.getByLabel("Fonction").fill("Associé");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Enregistré.")).toBeVisible();

  // 1. Nouveau dossier
  await page.goto("/");
  await page.getByRole("link", { name: "Nouveau dossier" }).click();
  await expect(page.getByRole("heading", { name: "Nouveau dossier" })).toBeVisible();
  await page.getByLabel("Dénomination").fill("Exemple Logistique");
  await expect(page.getByLabel("Dénomination")).toHaveValue("Exemple Logistique");
  await page.getByLabel("Numéro d'entreprise (BCE)").fill("0123.456.749");
  await page.getByLabel("Forme juridique").fill("SRL");
  await page.getByLabel("Date d'évaluation").fill("2026-06-30");
  await page.getByLabel("Objet de l'évaluation").selectOption("cession_100");
  await page.getByLabel("Profil de la société").selectOption("pme_operationnelle");
  await page.getByRole("button", { name: "Créer le dossier" }).click();
  await expect(page).toHaveURL(/\/dossiers\/\d+\/identite$/);
  const dossier = page.url().replace(/\/identite$/, "");

  // Dossier : secteur de référence et nombre d'actions
  await page.getByLabel("Secteur de référence (Damodaran Europe)").selectOption("Transportation");
  await page.getByLabel("Nombre d'actions").fill("1000");
  await page.getByLabel(/Nom de code du projet/).fill("Projet Atlas");
  await page.getByRole("button", { name: "Enregistrer le contexte" }).click();
  await expect(page.getByText("Enregistré.")).toBeVisible();

  // 2. Import des trois dépôts ; tableau de bord disponible dès l'import
  await etape(page, "Import");
  await page.getByLabel("Choisir des fichiers").setInputFiles(DEPOTS);
  await expect(page.getByText("Résultat de l'import")).toBeVisible();
  await expect(page.getByText("Tableau de bord — exercice clôturé le 31/12/2025")).toBeVisible();

  // 3. Validation : chaque exercice est validé et verrouillé
  await etape(page, "Validation");
  for (const date of ["31/12/2023", "31/12/2024", "31/12/2025"]) {
    await page.getByRole("button", { name: date, exact: true }).click();
    await page.getByRole("button", { name: "Valider et verrouiller l'exercice" }).click();
    await expect(page.getByRole("button", { name: "Déverrouiller" })).toBeVisible();
  }

  // 4. Retraitements : normalisation pluriannuelle
  // 4. Questionnaire client (non contraignant) : un dirigeant, brouillon d'e-mail
  await etape(page, "Questionnaire client");
  await page.getByRole("button", { name: /Ajouter un dirigeant/ }).click();
  await page.getByLabel("Coût total du dirigeant 1 31/12/2025").fill("95.000");
  await page.getByRole("button", { name: "Enregistrer le questionnaire" }).click();
  await expect(page.getByText(/Enregistré : les retraitements tiennent compte/)).toBeVisible();
  await expect(page.getByLabel("Corps de l'e-mail")).toHaveValue(/Madame, Monsieur/);
  await expect(page.getByLabel("Corps de l'e-mail")).not.toHaveValue(/Pour chaque dirigeant/);

  await etape(page, "Retraitements");
  await expect(page.getByText("Compte de résultats normalisé")).toBeVisible();
  // rémunération du dirigeant ramenée au marché sur trois exercices (bibliothèque, écart)
  await page.getByRole("button", { name: /Ajouter une normalisation/ }).click();
  await page
    .locator("#bibliotheque-normalisations")
    .getByRole("button", { name: /Rémunération du dirigeant au niveau de marché/ })
    .click();
  for (const [date, montant] of [
    ["31/12/2023", "60.000"],
    ["31/12/2024", "62.000"],
    ["31/12/2025", "65.000"],
  ] as const)
    await page.getByLabel(`Montant ${date}`, { exact: true }).fill(montant);
  await page.getByLabel(/Montant normatif \(marché\), chaque exercice/).fill("90.000");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(
    page.getByRole("cell", { name: /Rémunération du dirigeant au niveau de marché/ }).first(),
  ).toBeVisible();
  // honoraires non récurrents neutralisés en 2024
  await page.getByRole("button", { name: /Ajouter une normalisation/ }).click();
  await page
    .locator("#bibliotheque-normalisations")
    .getByRole("button", { name: /Honoraires non récurrents/ })
    .click();
  await page.getByLabel("Montant 31/12/2024", { exact: true }).fill("20.000");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("cell", { name: /Honoraires non récurrents/ }).first()).toBeVisible();
  // alertes de normalisation : point de contrôle vérifié (justification obligatoire)
  const alerte = page
    .locator("#alertes-normalisation li")
    .filter({ hasText: "Dépenses personnelles ou non opérationnelles" });
  await alerte.getByRole("button", { name: "Vérifié, rien à retraiter" }).click();
  await alerte.getByLabel(/^Justification/).fill("Grand livre revu, aucun frais privé");
  await alerte.getByRole("button", { name: "Confirmer" }).click();
  await expect(
    page.locator("#alertes-normalisation li").filter({ hasText: "Dépenses personnelles" }),
  ).toHaveCount(0); // masquée : alertes traitées non affichées par défaut
  // la rémunération saisie ci-dessus est rattachée au point de contrôle « dirigeant »
  await page.getByLabel("Afficher les alertes traitées").check();
  await expect(
    page
      .locator("#alertes-normalisation li")
      .filter({ hasText: "Rémunération des dirigeants et de la famille au prix du marché" })
      .getByText("Retraitée"),
  ).toBeVisible();
  // moteur de retraitement : pont par famille, revue des familles et questions au client
  await expect(
    page.getByRole("table", { name: "Pont de l'EBITDA publié à l'EBITDA normalisé" }),
  ).toBeVisible();
  await expect(page.getByText(/^Questions au client/)).toBeVisible();
  await page.getByRole("button", { name: /Afficher \(\d+ famille/ }).click();
  await expect(page.locator("#revue-familles").getByText("Contrôles de cohérence des données")).toBeVisible();
  // amortissements normatifs fixés (investissement annuel moyen)
  await page.getByLabel("Fixer Amortissements normatifs").click();
  await page.getByLabel("Valeur retenue — Amortissements normatifs").fill("75.000");
  await page
    .getByLabel("Justification — Amortissements normatifs")
    .fill("Investissement annuel moyen");
  await page.getByRole("button", { name: "Fixer", exact: true }).click();
  await expect(page.getByLabel("Revenir à la moyenne pour Amortissements normatifs")).toBeVisible();

  // 5. Analyse et ratios
  await etape(page, "Analyse et ratios");
  await expect(page.getByText("Tableau de bord — exercice clôturé le 31/12/2025")).toBeVisible();
  await expect(page.getByText("Rentabilité", { exact: true }).first()).toBeVisible();

  // 6. Choix des méthodes : préréglage PME, multiples écartés faute de pairs
  await etape(page, "Choix des méthodes");
  await page.getByLabel("Préréglage").selectOption("pme_operationnelle");
  await page.getByRole("button", { name: "Appliquer le préréglage" }).click();
  await expect(page.getByText(/Sélection enregistrée/)).toBeVisible();
  for (const [id, nom] of [
    ["M5", "Multiples de sociétés cotées"],
    ["M6", "Multiples de transactions"],
  ]) {
    const interrupteur = page.getByLabel(`Activer ${nom}`);
    if (await interrupteur.isChecked()) {
      await interrupteur.click(); // enregistrement immédiat, état relu depuis l'API
      await expect(interrupteur).not.toBeChecked();
    }
    const justification = page.locator(`#justif-${id}`);
    await justification.fill("Aucun comparable fiable pour une PME de cette taille.");
    await justification.blur();
    await expect(page.getByText(/Sélection enregistrée/)).toBeVisible();
  }

  // 7. Méthodes : taux sans risque (OLO 10 ans) saisi
  await etape(page, "Méthodes");
  await page.getByLabel("Taux sans risque (OLO 10 ans) (%)").fill("3");
  await page.getByLabel("Source — Taux sans risque (OLO 10 ans)").fill("OLO fictive (test)");
  await page
    .getByRole("row", { name: /Taux sans risque/ })
    .getByRole("button", { name: "Enregistrer" })
    .click();
  await expect(page.getByText("Saisi : OLO fictive (test)")).toBeVisible();
  // DCF : coût de la dette à saisir (pas de charges d'intérêts détaillées en schéma abrégé)
  const dcf = page.locator("#M4");
  await dcf.getByRole("button", { name: "Paramètres de la méthode" }).click();
  await dcf.getByLabel("Coût de la dette Kd").fill("4,5");
  await dcf.getByRole("button", { name: "Enregistrer et recalculer" }).click();
  await expect(dcf.getByText("Coût de la dette (Kd) à saisir.")).toBeHidden();

  // 8. Synthèse : contexte confirmé, justification et commentaire
  await etape(page, "Synthèse");
  await expect(page.getByRole("img", { name: /Fourchettes par méthode/ })).toBeVisible();
  await page.getByRole("button", { name: "Confirmer les propositions" }).click();
  await expect(page.getByRole("button", { name: "Confirmer les propositions" })).toBeHidden();
  await page.getByLabel(/Justification de la pondération/).fill("PME rentable : rendement et DCF.");
  await page.getByRole("button", { name: "Proposer la trame" }).click();
  await expect(page.getByLabel(/Commentaire analytique/)).toHaveValue(/^Facteurs de valeur/);
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("Enregistré.")).toBeVisible();
  const valeur = await page.locator("p.text-2xl").first().innerText();
  expect(valeur).toMatch(/^[\d.]+ €$/);

  // 9. Rapport : points avant diffusion tous remplis, exports, versions
  await etape(page, "Rapport");
  await expect(page.getByLabel("à compléter")).toHaveCount(0);
  expect((await telecharger(page, 0)).subarray(0, 4).toString()).toBe("%PDF");
  expect((await telecharger(page, 1)).subarray(0, 2).toString()).toBe("PK");
  const sauvegarde = await telecharger(page, 2);
  // présentation client : PowerPoint (archive OOXML) et PDF
  for (const [nom, debut] of [
    ["PowerPoint", "PK"],
    ["PDF", "%PDF"],
  ] as const) {
    const [fichier] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("link", { name: nom, exact: true }).click(),
    ]);
    expect(fichier.suggestedFilename()).toContain("Projet_Atlas");
    const contenu = readFileSync(await fichier.path());
    expect(contenu.subarray(0, debut.length).toString()).toBe(debut);
  }
  expect(JSON.parse(sauvegarde.toString()).format).toBe("evaluation-pme/dossier");
  await page.getByLabel("Libellé de la version").fill("Version de test");
  await page.getByRole("button", { name: "Enregistrer une version" }).click();
  await expect(page.getByRole("cell", { name: "Version de test" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Rapport PDF émis" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Présentation client émise" })).toBeVisible();
  await page
    .getByRole("row", { name: /Version de test/ })
    .getByRole("button", { name: /Restaurer/ })
    .click();
  await expect(page.getByText("Version restaurée.")).toBeVisible();

  // 10. Rechargement de la sauvegarde JSON : nouveau dossier, même valeur
  await page.goto("/");
  await page.getByLabel("Choisir une sauvegarde JSON").setInputFiles({
    name: "sauvegarde.json",
    mimeType: "application/json",
    buffer: sauvegarde,
  });
  await expect(page).toHaveURL(/\/dossiers\/\d+\/synthese$/);
  expect(page.url()).not.toContain(dossier);
  await expect(page.locator("p.text-2xl").first()).toHaveText(valeur);

  expect(erreurs).toEqual([]);
});
