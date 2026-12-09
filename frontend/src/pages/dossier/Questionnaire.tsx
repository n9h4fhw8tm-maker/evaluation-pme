import { Copy, Mail, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useAnalyse } from "@/api/analyse";
import {
  useCourriel,
  useEnregistrerQuestionnaire,
  useQuestionnaire,
} from "@/api/questionnaire";
import type { Dirigeant, Questionnaire as Q, QuestionClient } from "@/api/types";
import { ChiffresComptes } from "@/components/retraitements/ChiffresComptes";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { formatDate, lireSaisieMontant } from "@/lib/format";
import { lireSaisieTaux, montantEnSaisie, tauxEnSaisie } from "@/lib/taux";

/** Questions traitées par les champs structurés (pas de réponse libre). */
const STRUCTUREES = new Set([
  "remuneration_dirigeant",
  "loyers_parties_liees",
  "immeuble",
  "parties_liees",
  "frais_prives",
  "subsides_exploitation",
  "revue_H",
  "perimetre_clients",
]);

const VIDE: Q = {
  dirigeants: [],
  dirigeants_piece: false,
  locaux: null,
  surface_m2: null,
  loyer_partie_liee: {},
  loyer_piece: false,
  frais_groupe: {},
  frais_groupe_service_reel: null,
  frais_groupe_piece: false,
  depenses_privees: {},
  depenses_privees_piece: false,
  depenses_non_admises: {},
  subsides: null,
  part_cinq_clients: null,
  reponses: {},
  contact_email: null,
};

/**
 * Questionnaire client (non contraignant) : chaque réponse est facultative. Les réponses
 * alimentent le moteur de retraitement ; les questions sans réponse partent dans le brouillon
 * d'e-mail. Une réponse sans pièce reste une déclaration (défendabilité C au mieux).
 */
export function Questionnaire() {
  const did = Number(useParams().id);
  const { data: q, isLoading } = useQuestionnaire(did);
  const { data: analyse } = useAnalyse(did);
  // mutation tenue par le parent : le formulaire se réaligne (remonté) sur la réponse de l'API
  // sans perdre le message de confirmation
  const enregistrer = useEnregistrerQuestionnaire(did);
  if (isLoading || !q) return <p className="text-attenue">Chargement…</p>;
  const dates = (analyse?.exercices ?? []).map((e) => e.date_cloture);
  const questions = analyse?.qoe?.questions ?? [];
  return (
    <div className="space-y-4">
      <FormulaireQuestionnaire
        key={q.mis_a_jour_le ?? "nouveau"}
        enregistrer={enregistrer}
        initial={{ ...VIDE, ...q }}
        dates={dates}
        questions={questions}
      />
      <Courriel did={did} />
    </div>
  );
}

/** Montant saisi au format belge ; `undefined` = illisible. */
function useSaisies() {
  const [erreurs, setErreurs] = useState<Set<string>>(new Set());
  const signaler = (cle: string, ok: boolean) =>
    setErreurs((e) => {
      const n = new Set(e);
      if (ok) n.delete(cle);
      else n.add(cle);
      return n;
    });
  return { erreurs, signaler };
}

function ChampMontant({
  libelle,
  valeur,
  onChange,
  signaler,
  taux = false,
  className = "w-32",
}: {
  libelle: string;
  valeur: string | null | undefined;
  onChange: (v: string | null) => void;
  signaler: (cle: string, ok: boolean) => void;
  taux?: boolean;
  className?: string;
}) {
  const [texte, setTexte] = useState(
    taux ? tauxEnSaisie(valeur ?? null) : montantEnSaisie(valeur ?? null),
  );
  const [invalide, setInvalide] = useState(false);
  return (
    <Input
      aria-label={libelle}
      aria-invalid={invalide}
      className={`chiffres h-8 text-right text-xs ${className} ${invalide ? "border-critique" : ""}`}
      value={texte}
      placeholder={taux ? "%" : "€"}
      onChange={(e) => {
        setTexte(e.target.value);
        const v = taux ? lireSaisieTaux(e.target.value) : lireSaisieMontant(e.target.value);
        const ok = v !== undefined;
        setInvalide(!ok);
        signaler(libelle, ok);
        if (ok) onChange(v ?? null);
      }}
    />
  );
}

function MontantsParExercice({
  libelle,
  dates,
  valeurs,
  onChange,
  signaler,
}: {
  libelle: string;
  dates: string[];
  valeurs: Record<string, string>;
  onChange: (v: Record<string, string>) => void;
  signaler: (cle: string, ok: boolean) => void;
}) {
  return (
    <div className="flex flex-wrap items-end gap-2">
      {dates.map((d) => (
        <label key={d} className="text-xs text-attenue">
          {d.slice(0, 4)}
          <ChampMontant
            libelle={`${libelle} ${formatDate(d)}`}
            valeur={valeurs[d]}
            signaler={signaler}
            onChange={(v) => {
              const n = { ...valeurs };
              if (v === null) delete n[d];
              else n[d] = v;
              onChange(n);
            }}
          />
        </label>
      ))}
    </div>
  );
}

function Piece({
  libelle,
  checked,
  onChange,
}: {
  libelle: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-xs">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {libelle}
    </label>
  );
}

function FormulaireQuestionnaire({
  enregistrer,
  initial,
  dates,
  questions,
}: {
  enregistrer: ReturnType<typeof useEnregistrerQuestionnaire>;
  initial: Q;
  dates: string[];
  questions: QuestionClient[];
}) {
  const [q, setQ] = useState<Q>(initial);
  const { erreurs, signaler } = useSaisies();
  const maj = (m: Partial<Q>) => setQ({ ...q, ...m });
  const majDirigeant = (i: number, m: Partial<Dirigeant>) =>
    maj({ dirigeants: q.dirigeants.map((d, j) => (j === i ? { ...d, ...m } : d)) });
  const libres = [
    ...new Map(
      questions
        .filter((x) => !STRUCTUREES.has(x.cle ?? x.piste))
        .map((x) => [x.cle ?? x.piste, x]),
    ).values(),
  ];
  const comptables = libres.filter((x) => (x.cle ?? x.piste).startsWith("comptes_"));
  const autres = libres.filter((x) => !(x.cle ?? x.piste).startsWith("comptes_"));
  const nonRepondues = questions.filter((x) => !x.repondue).length;
  const parCle = new Map(questions.map((x) => [x.cle ?? x.piste, x]));
  /** chiffres des comptes et constat qui motivent la question (section structurée) */
  const motif = (...cles: string[]) =>
    cles.map((c) => {
      const x = parCle.get(c);
      return x ? (
        <ChiffresComptes
          key={c}
          constat={`${x.code ? `${x.code} — ` : ""}${x.constat ?? ""}`}
          localisations={x.localisations}
          titre="Pourquoi cette question : ce que montrent les comptes annuels"
        />
      ) : null;
    });
  /** question à réponse libre (texte et pièce reçue) */
  const questionLibre = (x: QuestionClient) => {
              const cle = x.cle ?? x.piste;
              const r = q.reponses[cle] ?? { texte: "", document_recu: false };
              const majReponse = (m: Partial<typeof r>) =>
                maj({ reponses: { ...q.reponses, [cle]: { ...r, ...m } } });
              return (
                <div key={cle} className="space-y-1">
                  <p>
                    {x.code && (
                      <span className="mr-1 text-xs font-semibold text-primaire">{x.code}</span>
                    )}
                    {x.question}
                  </p>
                  <p className="text-xs text-attenue">Document demandé : {x.document}</p>
                  <ChiffresComptes
                    constat={x.constat}
                    localisations={x.localisations}
                    titre="Pourquoi cette question : ce que montrent les comptes annuels"
                  />
                  <textarea
                    aria-label={`Réponse : ${x.question}`}
                    className="min-h-16 w-full rounded-md border border-bordure p-2 text-sm"
                    value={r.texte}
                    onChange={(e) => majReponse({ texte: e.target.value })}
                  />
                  <Piece
                    libelle="Document reçu"
                    checked={r.document_recu}
                    onChange={(v) => majReponse({ document_recu: v })}
                  />
                </div>
              );
  };
  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle>Questionnaire client</CardTitle>
          <Badge ton={nonRepondues ? "attention" : "succes"}>
            {nonRepondues} question(s) sans réponse sur {questions.length}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-1 text-sm text-attenue">
          <p>
            Toutes les réponses sont facultatives : sans réponse, l'évaluation se poursuit sur la
            base des comptes publiés et la question figure dans le brouillon d'e-mail. Une
            réponse sans pièce reste une déclaration du dirigeant : le retraitement qui en découle
            est « à valider » (défendabilité C au mieux). Cochez « pièce reçue » quand le document
            est en votre possession.
          </p>
          <p>Montants par exercice, en euros (format belge : 12.500,00).</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>A. Dirigeants et membres de la famille</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {motif("remuneration_dirigeant")}
          {q.dirigeants.map((dg, i) => (
            <fieldset
              key={i}
              className="space-y-2 rounded-md border border-bordure p-3"
              aria-label={`Dirigeant ${i + 1}`}
            >
              <div className="flex flex-wrap items-end gap-3">
                <label className="text-xs text-attenue">
                  Fonction (pas de nom)
                  <Input
                    aria-label={`Fonction du dirigeant ${i + 1}`}
                    className="h-8 w-48 text-xs"
                    value={dg.fonction}
                    onChange={(e) => majDirigeant(i, { fonction: e.target.value })}
                  />
                </label>
                <label className="text-xs text-attenue">
                  Statut
                  <Select
                    aria-label={`Statut du dirigeant ${i + 1}`}
                    className="h-8 text-xs"
                    value={dg.statut}
                    onChange={(e) =>
                      majDirigeant(i, { statut: e.target.value as Dirigeant["statut"] })
                    }
                  >
                    <option value="mandataire">Mandataire (indépendant)</option>
                    <option value="salarie">Salarié (contrat de travail)</option>
                    <option value="societe_management">Société de management</option>
                  </Select>
                </label>
                <label className="text-xs text-attenue">
                  Temps consacré
                  <ChampMontant
                    libelle={`Temps consacré du dirigeant ${i + 1}`}
                    valeur={dg.temps_consacre}
                    taux
                    className="w-20"
                    signaler={signaler}
                    onChange={(v) => majDirigeant(i, { temps_consacre: v })}
                  />
                </label>
                <label className="flex items-center gap-2 pb-1 text-xs">
                  <input
                    type="checkbox"
                    checked={dg.actionnaire_passif}
                    onChange={(e) => majDirigeant(i, { actionnaire_passif: e.target.checked })}
                  />
                  Actionnaire passif (aucun coût de remplacement)
                </label>
                <Button
                  taille="petit"
                  variant="fantome"
                  aria-label={`Supprimer le dirigeant ${i + 1}`}
                  onClick={() => maj({ dirigeants: q.dirigeants.filter((_, j) => j !== i) })}
                >
                  <Trash2 className="size-3.5" aria-hidden />
                </Button>
              </div>
              <div>
                <p className="text-xs text-attenue">
                  Coût total supporté par la société (rémunération, charges sociales, avantages,
                  assurance groupe / EIP, véhicule)
                </p>
                <MontantsParExercice
                  libelle={`Coût total du dirigeant ${i + 1}`}
                  dates={dates}
                  valeurs={dg.cout_total}
                  signaler={signaler}
                  onChange={(v) => majDirigeant(i, { cout_total: v })}
                />
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <label className="text-xs text-attenue">
                  Rémunération brute de marché propre (facultatif)
                  <ChampMontant
                    libelle={`Rémunération de marché du dirigeant ${i + 1}`}
                    valeur={dg.remuneration_marche_brute}
                    signaler={signaler}
                    onChange={(v) => majDirigeant(i, { remuneration_marche_brute: v })}
                  />
                </label>
                <label className="text-xs text-attenue">
                  Source de ce repère
                  <Input
                    aria-label={`Source du repère du dirigeant ${i + 1}`}
                    className="h-8 w-64 text-xs"
                    value={dg.source_marche ?? ""}
                    onChange={(e) => majDirigeant(i, { source_marche: e.target.value || null })}
                  />
                </label>
                <label className="text-xs text-attenue">
                  Compte utilisé
                  <Input
                    aria-label={`Compte utilisé par le dirigeant ${i + 1}`}
                    className="h-8 w-28 text-xs"
                    placeholder="618, 6201…"
                    value={dg.compte ?? ""}
                    onChange={(e) => majDirigeant(i, { compte: e.target.value || null })}
                  />
                </label>
              </div>
            </fieldset>
          ))}
          <div className="flex flex-wrap items-center gap-4">
            <Button
              taille="petit"
              variant="secondaire"
              onClick={() =>
                maj({
                  dirigeants: [
                    ...q.dirigeants,
                    {
                      fonction: "Gérant",
                      statut: "mandataire",
                      temps_consacre: null,
                      actionnaire_passif: false,
                      cout_total: {},
                      remuneration_marche_brute: null,
                      source_marche: null,
                      compte: null,
                    },
                  ],
                })
              }
            >
              <Plus className="size-3.5" aria-hidden /> Ajouter un dirigeant
            </Button>
            <Piece
              libelle="Pièces reçues (fiches de rémunération, convention de management)"
              checked={q.dirigeants_piece}
              onChange={(v) => maj({ dirigeants_piece: v })}
            />
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>C. Locaux</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {motif("immeuble", "loyers_parties_liees")}
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-xs text-attenue">
                Locaux exploités
                <Select
                  aria-label="Locaux exploités"
                  className="h-8 text-xs"
                  value={q.locaux ?? ""}
                  onChange={(e) => maj({ locaux: (e.target.value || null) as Q["locaux"] })}
                >
                  <option value="">Sans réponse</option>
                  <option value="proprietaire">Propriété de la société</option>
                  <option value="location_tiers">Loués à un tiers indépendant</option>
                  <option value="location_partie_liee">
                    Loués à un actionnaire, un dirigeant ou une société liée
                  </option>
                </Select>
              </label>
              <label className="text-xs text-attenue">
                Surface exploitée (m²)
                <ChampMontant
                  libelle="Surface exploitée"
                  valeur={q.surface_m2}
                  className="w-24"
                  signaler={signaler}
                  onChange={(v) => maj({ surface_m2: v })}
                />
              </label>
            </div>
            {q.locaux === "location_partie_liee" && (
              <>
                <p className="text-xs text-attenue">Loyer annuel payé à la partie liée</p>
                <MontantsParExercice
                  libelle="Loyer payé à la partie liée"
                  dates={dates}
                  valeurs={q.loyer_partie_liee}
                  signaler={signaler}
                  onChange={(v) => maj({ loyer_partie_liee: v })}
                />
                <Piece
                  libelle="Bail reçu"
                  checked={q.loyer_piece}
                  onChange={(v) => maj({ loyer_piece: v })}
                />
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>E. Frais facturés par le groupe ou l'actionnaire</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {motif("parties_liees")}
            <MontantsParExercice
              libelle="Frais facturés par une partie liée"
              dates={dates}
              valeurs={q.frais_groupe}
              signaler={signaler}
              onChange={(v) => maj({ frais_groupe: v })}
            />
            <label className="text-xs text-attenue">
              Ces frais correspondent-ils à un service réel ?
              <Select
                aria-label="Service réel rendu"
                className="h-8 text-xs"
                value={
                  q.frais_groupe_service_reel === null
                    ? ""
                    : q.frais_groupe_service_reel
                      ? "oui"
                      : "non"
                }
                onChange={(e) =>
                  maj({
                    frais_groupe_service_reel:
                      e.target.value === "" ? null : e.target.value === "oui",
                  })
                }
              >
                <option value="">Sans réponse</option>
                <option value="oui">Oui</option>
                <option value="non">Non</option>
              </Select>
            </label>
            <Piece
              libelle="Pièces reçues (conventions, factures)"
              checked={q.frais_groupe_piece}
              onChange={(v) => maj({ frais_groupe_piece: v })}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>F. Dépenses privées et dépenses non admises</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {motif("frais_prives")}
            <p className="text-xs text-attenue">
              Dépenses à caractère privé supportées par la société (véhicules, voyages,
              réceptions, dons)
            </p>
            <MontantsParExercice
              libelle="Dépenses privées"
              dates={dates}
              valeurs={q.depenses_privees}
              signaler={signaler}
              onChange={(v) => maj({ depenses_privees: v })}
            />
            <Piece
              libelle="Pièces reçues (grand livre, factures)"
              checked={q.depenses_privees_piece}
              onChange={(v) => maj({ depenses_privees_piece: v })}
            />
            <p className="text-xs text-attenue">Dépenses non admises (déclaration ISOC)</p>
            <MontantsParExercice
              libelle="Dépenses non admises"
              dates={dates}
              valeurs={q.depenses_non_admises}
              signaler={signaler}
              onChange={(v) => maj({ depenses_non_admises: v })}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>H. Subsides — L. Clients</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {motif("subsides_exploitation", "perimetre_clients")}
            <label className="text-xs text-attenue">
              Nature des subsides d'exploitation perçus
              <Select
                aria-label="Nature des subsides"
                className="h-8 text-xs"
                value={q.subsides ?? ""}
                onChange={(e) =>
                  maj({ subsides: (e.target.value || null) as Q["subsides"] })
                }
              >
                <option value="">Sans réponse</option>
                <option value="recurrents">Récurrents (liés à l'activité)</option>
                <option value="ponctuels">Ponctuels (crise, sinistre, énergie…)</option>
                <option value="mixtes">En partie ponctuels</option>
              </Select>
            </label>
            <label className="block text-xs text-attenue">
              Part des cinq premiers clients dans le chiffre d'affaires
              <ChampMontant
                libelle="Part des cinq premiers clients"
                valeur={q.part_cinq_clients}
                taux
                className="w-20"
                signaler={signaler}
                onChange={(v) => maj({ part_cinq_clients: v })}
              />
            </label>
          </CardContent>
        </Card>
      </div>

      {comptables.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Informations comptables demandées</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <p className="text-xs text-attenue">
              Ajoutées depuis l'écran Import : informations absentes des documents importés. Une
              fois les documents reçus, importez-les à l'étape Import (ils complètent les exercices).
            </p>
            {comptables.map(questionLibre)}
          </CardContent>
        </Card>
      )}

      {autres.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Autres questions issues de l'analyse</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">{autres.map(questionLibre)}</CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="flex flex-wrap items-end gap-3 py-4 text-sm">
          <label className="text-xs text-attenue">
            Adresse e-mail du contact (facultatif, pour le brouillon)
            <Input
              aria-label="Adresse e-mail du contact"
              type="email"
              className="h-8 w-72 text-xs"
              value={q.contact_email ?? ""}
              onChange={(e) => maj({ contact_email: e.target.value || null })}
            />
          </label>
          <Button
            disabled={erreurs.size > 0 || enregistrer.isPending}
            onClick={() =>
              enregistrer.mutate({
                ...q,
                dirigeants: q.dirigeants.filter((d) => d.fonction.trim()),
              })
            }
          >
            Enregistrer le questionnaire
          </Button>
          {erreurs.size > 0 && (
            <span className="text-xs text-critique">
              Montant illisible : {[...erreurs].join(", ")}
            </span>
          )}
          {enregistrer.isError && (
            <span className="text-xs text-critique">{enregistrer.error.message}</span>
          )}
          {enregistrer.isSuccess && (
            <span role="status" className="text-xs text-succes">
              Enregistré : les retraitements tiennent compte des réponses.
            </span>
          )}
        </CardContent>
      </Card>
    </>
  );
}

function Courriel({ did }: { did: number }) {
  const { data: b } = useCourriel(did);
  const [copie, setCopie] = useState(false);
  if (!b) return null;
  const lien = `mailto:${encodeURIComponent(b.destinataire ?? "")}?subject=${encodeURIComponent(
    b.objet,
  )}&body=${encodeURIComponent(b.corps)}`;
  return (
    <Card id="brouillon-courriel">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle className="flex items-center gap-2">
          <Mail className="size-4 text-primaire" aria-hidden />
          Brouillon d'e-mail au client
        </CardTitle>
        <span className="text-xs text-attenue">
          {b.questions} question(s) sans réponse, {b.documents} document(s) attendu(s)
        </span>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <p className="text-xs text-attenue">
          Aucun envoi automatique : copiez le texte ou ouvrez-le dans votre messagerie. La
          signature reprend les coordonnées de la page Réglages.
        </p>
        <p>
          <span className="font-medium">Objet :</span> {b.objet}
        </p>
        <textarea
          aria-label="Corps de l'e-mail"
          readOnly
          className="min-h-64 w-full rounded-md border border-bordure p-2 font-mono text-xs"
          value={b.corps}
        />
        <div className="flex flex-wrap gap-2">
          <Button
            taille="petit"
            variant="secondaire"
            onClick={() => {
              void navigator.clipboard?.writeText(`Objet : ${b.objet}\n\n${b.corps}`);
              setCopie(true);
            }}
          >
            <Copy className="size-3.5" aria-hidden /> {copie ? "Copié" : "Copier"}
          </Button>
          <Button taille="petit" asChild>
            <a href={lien}>
              <Mail className="size-3.5" aria-hidden /> Ouvrir dans la messagerie
            </a>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
