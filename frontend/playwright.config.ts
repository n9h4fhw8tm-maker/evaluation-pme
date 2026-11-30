import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { defineConfig } from "@playwright/test";

/**
 * Test de bout en bout (SPEC §14) : backend sur un port dédié avec une base SQLite temporaire
 * (jamais la base de développement), interface Vite qui le cible, Chromium sans tête.
 * Lancement : `make e2e` (ou `npm run e2e` dans frontend/).
 */
const PORT_API = 8010;
const PORT_WEB = 5180;
const donnees = mkdtempSync(path.join(tmpdir(), "evaluation-e2e-"));
const navigateur = process.env.PW_CHROMIUM ?? undefined;

export default defineConfig({
  testDir: "./e2e",
  timeout: 180_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${PORT_WEB}`,
    locale: "fr-BE",
    timezoneId: "Europe/Brussels",
    acceptDownloads: true,
    launchOptions: navigateur ? { executablePath: navigateur } : {},
  },
  webServer: [
    {
      command: `.venv/bin/uvicorn app.main:app --port ${PORT_API}`,
      cwd: path.resolve(import.meta.dirname, "..", "backend"),
      url: `http://127.0.0.1:${PORT_API}/api/health`,
      env: {
        DATABASE_URL: `sqlite:///${path.join(donnees, "e2e.db")}`,
        DOSSIER_UPLOADS: path.join(donnees, "uploads"),
        ANTHROPIC_API_KEY: "",
      },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npx vite --port ${PORT_WEB} --strictPort`,
      url: `http://localhost:${PORT_WEB}`,
      env: { API_CIBLE: `http://127.0.0.1:${PORT_API}` },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
