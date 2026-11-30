import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";
import { useCreerDossier } from "@/api/dossiers";
import type { Objet, Profil, Region } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { t } from "@/i18n/fr";
import { type FormNouveauDossier, pourcentVersFraction, schemaNouveauDossier } from "@/lib/validation";

const f = t.formulaire;

export function NouveauDossier() {
  const creer = useCreerDossier();
  const naviguer = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormNouveauDossier>({
    resolver: zodResolver(schemaNouveauDossier),
    defaultValues: {
      denomination: "",
      bce: "",
      forme_juridique: "",
      region: "",
      date_evaluation: "",
      objet: "",
      profil: "",
      quote_part: "100",
    },
  });

  const soumettre = handleSubmit(async (v) => {
    const dossier = await creer.mutateAsync({
      societe: {
        denomination: v.denomination,
        bce: v.bce || null,
        forme_juridique: v.forme_juridique || null,
        region: (v.region || null) as Region | null,
      },
      contexte: {
        date_evaluation: v.date_evaluation || null,
        objet: (v.objet || null) as Objet | null,
        profil: (v.profil || null) as Profil | null,
        quote_part_evaluee: pourcentVersFraction(v.quote_part),
      },
    });
    naviguer(`/dossiers/${dossier.id}/identite`);
  });

  return (
    <div className="mx-auto max-w-3xl px-6 py-6">
      <h1 className="mb-4 text-xl font-semibold text-primaire">{t.dossiers.nouveau}</h1>
      <form onSubmit={soumettre} noValidate>
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>Société</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-4">
            <Champ id="denomination" libelle={f.denomination} erreur={errors.denomination?.message} large>
              <Input id="denomination" aria-invalid={!!errors.denomination} {...register("denomination")} />
            </Champ>
            <Champ id="bce" libelle={f.bce} erreur={errors.bce?.message}>
              <Input id="bce" placeholder="0123.456.749" aria-invalid={!!errors.bce} {...register("bce")} />
            </Champ>
            <Champ id="forme_juridique" libelle={f.forme}>
              <Input id="forme_juridique" placeholder="SRL, SA, SC…" {...register("forme_juridique")} />
            </Champ>
            <Champ id="region" libelle={f.region}>
              <Select id="region" {...register("region")}>
                <option value="">{f.choisir}</option>
                {Object.entries(t.regions).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </Select>
            </Champ>
          </CardContent>
        </Card>

        <Card className="mb-4">
          <CardHeader>
            <CardTitle>Contexte de l'évaluation</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-4">
            <Champ id="date_evaluation" libelle={f.dateEvaluation}>
              <Input id="date_evaluation" type="date" {...register("date_evaluation")} />
            </Champ>
            <Champ id="quote_part" libelle={f.quotePart} erreur={errors.quote_part?.message}>
              <Input
                id="quote_part"
                inputMode="decimal"
                className="chiffres"
                aria-invalid={!!errors.quote_part}
                {...register("quote_part")}
              />
            </Champ>
            <Champ id="objet" libelle={f.objet}>
              <Select id="objet" {...register("objet")}>
                <option value="">{f.choisir}</option>
                {Object.entries(t.objets).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </Select>
            </Champ>
            <Champ id="profil" libelle={f.profil}>
              <Select id="profil" {...register("profil")}>
                <option value="">{f.choisir}</option>
                {Object.entries(t.profils).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </Select>
            </Champ>
          </CardContent>
        </Card>

        {creer.isError && <p className="mb-3 text-sm text-critique">{creer.error.message}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondaire" asChild>
            <Link to="/">{f.annuler}</Link>
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {f.creer}
          </Button>
        </div>
      </form>
    </div>
  );
}

function Champ({
  id,
  libelle,
  erreur,
  large,
  children,
}: {
  id: string;
  libelle: string;
  erreur?: string;
  large?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className={large ? "col-span-2" : undefined}>
      <Label htmlFor={id}>{libelle}</Label>
      {children}
      {erreur && <p className="mt-1 text-xs text-critique">{erreur}</p>}
    </div>
  );
}
