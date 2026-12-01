import { useState } from "react";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/format";
import { montantEnSaisie, tauxEnSaisie } from "@/lib/taux";
import { ChampNombre, Option } from "./commun";
import {
  montant,
  type ProprietesEditeur,
  SaisieInvalide,
  taux,
} from "./saisie";

interface ParametresM3 {
  poids_exercices: Record<string, string>;
  deduire_croissance: boolean;
  ecart_fourchette_k: string;
}

export function EditeurM3({
  parametres,
  defaut,
  resultat,
  enCours,
  onEnregistrer,
}: ProprietesEditeur) {
  const p = (Object.keys(parametres).length
    ? parametres
    : defaut) as unknown as ParametresM3;
  // poids vides : années de référence du dossier (page Retraitements) ; valeurs affichées
  // = poids effectivement appliqués (tableau « Résultats nets normatifs retenus »)
  const appliques = Object.fromEntries(
    (resultat?.tableaux.find((t) => t.id === "benefices")?.lignes ?? [])
      .filter((l) => /^\d{4}-\d{2}-\d{2}$/.test(l.libelle))
      .map((l) => [l.libelle, l.valeurs[1] ?? "0"]),
  );
  const [dossier, setDossier] = useState(
    Object.keys(p.poids_exercices).length === 0,
  );
  const [poids, setPoids] = useState(
    Object.fromEntries(
      Object.entries(
        Object.keys(p.poids_exercices).length ? p.poids_exercices : appliques,
      ).map(([d, v]) => [d, montantEnSaisie(v)]),
    ),
  );
  const [deduire, setDeduire] = useState(p.deduire_croissance);
  const [ecart, setEcart] = useState(tauxEnSaisie(p.ecart_fourchette_k));
  const [erreur, setErreur] = useState<string | null>(null);
  const envoyer = () => {
    try {
      onEnregistrer({
        poids_exercices: dossier
          ? {}
          : Object.fromEntries(
              Object.entries(poids).map(([d, v]) => [
                d,
                montant(v, `Poids ${formatDate(d)}`) ?? "0",
              ]),
            ),
        deduire_croissance: deduire,
        ecart_fourchette_k: taux(ecart, "Écart de fourchette") ?? "0",
      });
      setErreur(null);
    } catch (e) {
      if (e instanceof SaisieInvalide) setErreur(e.message);
      else throw e;
    }
  };
  return (
    <div className="space-y-3 text-sm">
      <Option checked={dossier} onChange={(e) => setDossier(e.target.checked)}>
        Pondérer les exercices comme les années de référence du dossier (page
        Retraitements)
      </Option>
      <div className="flex flex-wrap gap-4">
        {Object.keys(poids).map((d) => (
          <label key={d} className="w-28 text-xs text-attenue">
            Poids {formatDate(d)}
            <ChampNombre
              libelle={`Poids ${formatDate(d)}`}
              valeur={poids[d] ?? ""}
              desactive={dossier}
              onChange={(v) => setPoids({ ...poids, [d]: v })}
            />
          </label>
        ))}
        <label className="w-36 text-xs text-attenue">
          Écart de fourchette sur k
          <ChampNombre
            libelle="Écart de fourchette sur k"
            valeur={ecart}
            onChange={setEcart}
            suffixe="%"
          />
        </label>
      </div>
      <Option checked={deduire} onChange={(e) => setDeduire(e.target.checked)}>
        Déduire la croissance terminale g du taux de capitalisation (k − g)
      </Option>
      {erreur && <p className="text-critique">{erreur}</p>}
      <Button taille="petit" disabled={enCours} onClick={envoyer}>
        Enregistrer et recalculer
      </Button>
    </div>
  );
}
