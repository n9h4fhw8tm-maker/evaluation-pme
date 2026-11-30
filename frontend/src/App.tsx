import { Navigate, Route, Routes } from "react-router-dom";
import { Entete } from "@/components/Entete";
import { ETAPES } from "@/lib/etapes";
import { DossiersListe } from "@/pages/DossiersListe";
import { NouveauDossier } from "@/pages/NouveauDossier";
import { DossierLayout } from "@/pages/dossier/DossierLayout";
import { EtapeAVenir } from "@/pages/dossier/EtapeAVenir";
import { Identite } from "@/pages/dossier/Identite";
import { AnalyseRatios } from "@/pages/dossier/AnalyseRatios";
import { ChoixMethodes } from "@/pages/dossier/ChoixMethodes";
import { Import } from "@/pages/dossier/Import";
import { Methodes } from "@/pages/dossier/Methodes";
import { Rapport } from "@/pages/dossier/Rapport";
import { Retraitements } from "@/pages/dossier/Retraitements";
import { Synthese } from "@/pages/dossier/Synthese";
import { Validation } from "@/pages/dossier/Validation";

export function App() {
  return (
    <div className="min-h-screen">
      <Entete />
      <main>
        <Routes>
          <Route path="/" element={<DossiersListe />} />
          <Route path="/dossiers/nouveau" element={<NouveauDossier />} />
          <Route path="/dossiers/:id" element={<DossierLayout />}>
            <Route index element={<Navigate to="identite" replace />} />
            <Route path="identite" element={<Identite />} />
            <Route path="import" element={<Import />} />
            <Route path="validation" element={<Validation />} />
            <Route path="retraitements" element={<Retraitements />} />
            <Route path="ratios" element={<AnalyseRatios />} />
            <Route path="choix-methodes" element={<ChoixMethodes />} />
            <Route path="methodes" element={<Methodes />} />
            <Route path="synthese" element={<Synthese />} />
            <Route path="rapport" element={<Rapport />} />
            {ETAPES.filter(
              (e) =>
                ![
                  "identite",
                  "import",
                  "validation",
                  "retraitements",
                  "ratios",
                  "choix-methodes",
                  "methodes",
                  "synthese",
                ].includes(e.chemin),
            ).map((e) => (
              <Route
                key={e.chemin}
                path={e.chemin}
                element={<EtapeAVenir libelle={e.libelle} phase={e.phase} />}
              />
            ))}
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
