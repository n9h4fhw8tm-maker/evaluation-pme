import { useState } from "react";
import { Link } from "react-router-dom";
import { useEmetteur, useEnregistrerEmetteur } from "@/api/reglages";
import type { Emetteur } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const CHAMPS: { cle: keyof Emetteur; libelle: string; type?: string }[] = [
  { cle: "societe", libelle: "Société" },
  { cle: "nom", libelle: "Nom du conseiller" },
  { cle: "fonction", libelle: "Fonction" },
  { cle: "email", libelle: "E-mail", type: "email" },
  { cle: "telephone", libelle: "Téléphone", type: "tel" },
];

/** Réglages globaux : émetteur de la présentation client (couverture et page Contact). */
export function Reglages() {
  const { data } = useEmetteur();
  return (
    <div className="mx-auto max-w-3xl px-6 py-6">
      <h1 className="mb-4 text-xl font-semibold text-primaire">Réglages</h1>
      {data && <FormulaireEmetteur emetteur={data} />}
      <p className="mt-4 text-sm">
        <Link to="/" className="text-primaire underline">
          ← Retour aux dossiers
        </Link>
      </p>
    </div>
  );
}

function FormulaireEmetteur({ emetteur }: { emetteur: Emetteur }) {
  const enregistrer = useEnregistrerEmetteur();
  const [e, setE] = useState(emetteur);
  const modifie = JSON.stringify(e) !== JSON.stringify(emetteur);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Émetteur de la présentation client</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <p className="text-attenue">
          Ces coordonnées figurent sur la couverture et sur la page « Contact »
          de chaque présentation client (PowerPoint et PDF).
        </p>
        <div className="grid grid-cols-2 gap-3">
          {CHAMPS.map(({ cle, libelle, type }) => (
            <div key={cle}>
              <Label htmlFor={`emetteur-${cle}`}>{libelle}</Label>
              <Input
                id={`emetteur-${cle}`}
                type={type ?? "text"}
                value={e[cle] ?? ""}
                onChange={(ev) => setE({ ...e, [cle]: ev.target.value })}
              />
            </div>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <Button
            disabled={!modifie || enregistrer.isPending}
            onClick={() =>
              enregistrer.mutate(e, {
                // formulaire aligné sur la valeur enregistrée (champs vides retirés)
                onSuccess: (r) => setE(r),
              })
            }
          >
            Enregistrer
          </Button>
          {enregistrer.isSuccess && !modifie && (
            <span className="text-succes">Enregistré.</span>
          )}
          {enregistrer.isError && (
            <span className="text-critique">{enregistrer.error.message}</span>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
