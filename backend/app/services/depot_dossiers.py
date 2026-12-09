"""Persistance des dossiers : conversion tables SQLite ↔ modèle métier `Dossier`."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from app.core.types import Source, StatutLigne, ValeurTracee
from app.models.db import (
    DossierDB,
    ExerciceDB,
    FichierImportDB,
    HypotheseDB,
    LigneBnbDB,
    MethodeConfigDB,
    RetraitementDB,
    VersionDB,
)
from app.models.dossier import (
    CategorieRetraitement,
    Contexte,
    DecisionPiste,
    Dossier,
    Exercice,
    Hypothese,
    Langue,
    MethodeConfig,
    NiveauRetraitement,
    ObjetEvaluation,
    ParametresNormalisation,
    ParametresPont,
    ProfilSociete,
    Region,
    Retraitement,
    Schema,
    Societe,
    Synthese,
)
from app.models.immeuble import ImmeubleDirigeant
from app.models.questionnaire import Questionnaire


class DossierIntrouvableError(LookupError):
    pass


def _appliquer_identite(db: DossierDB, societe: Societe, contexte: Contexte) -> None:
    db.denomination = societe.denomination
    db.bce = societe.bce
    db.forme_juridique = societe.forme_juridique
    db.nace_bel = societe.nace_bel
    db.siege = societe.siege
    db.region = societe.region.value if societe.region else None
    db.date_evaluation = contexte.date_evaluation
    db.objet = contexte.objet.value if contexte.objet else None
    db.profil = contexte.profil.value if contexte.profil else None
    db.quote_part_evaluee = contexte.quote_part_evaluee
    db.nombre_actions = contexte.nombre_actions
    db.secteur_reference = contexte.secteur_reference  # prereglage : géré par services.methodes
    db.nom_code = (contexte.nom_code or "").strip() or None
    db.base_valeur = contexte.base_valeur
    db.convention_multiples = contexte.convention_multiples
    db.traitement_immobilier = contexte.traitement_immobilier
    db.modifie_le = datetime.now(UTC)


def creer(session: Session, societe: Societe, contexte: Contexte) -> Dossier:
    db = DossierDB(denomination=societe.denomination)
    _appliquer_identite(db, societe, contexte)
    session.add(db)
    session.commit()
    session.refresh(db)
    assert db.id is not None  # noqa: S101 — garanti après commit
    return lire(session, db.id)


def mettre_a_jour(
    session: Session, dossier_id: int, societe: Societe | None, contexte: Contexte | None
) -> Dossier:
    db = _obtenir(session, dossier_id)
    actuel = lire(session, dossier_id)
    _appliquer_identite(db, societe or actuel.societe, contexte or actuel.contexte)
    session.add(db)
    session.commit()
    return lire(session, dossier_id)


def lister(
    session: Session, recherche: str | None = None, *, archives: bool = False
) -> list[tuple[DossierDB, int]]:
    """Dossiers en cours (ou archivés) avec leur nombre d'exercices, les plus récemment
    modifiés d'abord."""
    nb_exercices = (
        select(func.count(col(ExerciceDB.id)))
        .where(ExerciceDB.dossier_id == DossierDB.id)
        .scalar_subquery()
    )
    requete = select(DossierDB, nb_exercices).order_by(col(DossierDB.modifie_le).desc())
    archive = col(DossierDB.archive_le)
    requete = requete.where(archive.is_not(None) if archives else archive.is_(None))
    if recherche:
        motif = f"%{recherche.strip()}%"
        chiffres = "".join(c for c in recherche if c.isdigit())
        conditions = [col(DossierDB.denomination).ilike(motif)]
        if chiffres:
            conditions.append(col(DossierDB.bce).like(f"%{chiffres}%"))
        requete = requete.where(or_(*conditions))
    return [(d, int(n)) for d, n in session.exec(requete).all()]


def vider_contenu(session: Session, dossier_id: int) -> None:
    """Supprime exercices, lignes, retraitements, hypothèses et méthodes (fichiers conservés)."""
    for ex in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == dossier_id)):
        for ligne in session.exec(select(LigneBnbDB).where(LigneBnbDB.exercice_id == ex.id)):
            session.delete(ligne)
        session.delete(ex)
    for table in (RetraitementDB, HypotheseDB, MethodeConfigDB):
        for obj in session.exec(select(table).where(table.dossier_id == dossier_id)):
            session.delete(obj)
    session.flush()


def archiver(session: Session, dossier_id: int, archive: bool) -> None:
    """Archive (masque de l'accueil) ou restaure un dossier ; son contenu est inchangé."""
    db = _obtenir(session, dossier_id)
    db.archive_le = datetime.now(UTC) if archive else None
    session.add(db)
    session.commit()


def nombre_archives(session: Session) -> int:
    requete = select(func.count(col(DossierDB.id))).where(col(DossierDB.archive_le).is_not(None))
    return int(session.exec(requete).one())


def supprimer(session: Session, dossier_id: int) -> None:
    db = _obtenir(session, dossier_id)
    vider_contenu(session, dossier_id)
    for table in (FichierImportDB, VersionDB):
        for obj in session.exec(select(table).where(table.dossier_id == dossier_id)):
            session.delete(obj)
    session.delete(db)
    session.commit()


def dupliquer(session: Session, dossier_id: int) -> Dossier:
    """Copie complète (identité, exercices, lignes tracées, retraitements, hypothèses, méthodes,
    fichiers importés — les fichiers sur disque sont partagés, pas recopiés)."""
    source = lire(session, dossier_id)
    copie = source.model_copy(deep=True)
    copie.societe = copie.societe.model_copy(
        update={"denomination": f"{source.societe.denomination} (copie)"}
    )
    nouveau = creer(session, copie.societe, copie.contexte)
    assert nouveau.id is not None  # noqa: S101
    enregistrer_contenu(session, nouveau.id, copie)
    correspondance: dict[int | None, int | None] = {None: None}
    for f in session.exec(select(FichierImportDB).where(FichierImportDB.dossier_id == dossier_id)):
        clone = FichierImportDB.model_validate(f.model_dump(exclude={"id"}))
        clone.dossier_id = nouveau.id
        session.add(clone)
        session.flush()
        correspondance[f.id] = clone.id
    origine = {
        e.date_cloture: e
        for e in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == dossier_id))
    }
    for e in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == nouveau.id)):
        o = origine[e.date_cloture]
        e.fichier_id = correspondance.get(o.fichier_id)
        e.rang_source, e.reference_depot, e.comparatif = (
            o.rang_source,
            o.reference_depot,
            o.comparatif,
        )
        session.add(e)
    session.commit()
    return lire(session, nouveau.id)


def enregistrer_contenu(session: Session, dossier_id: int, dossier: Dossier) -> None:
    """Écrit exercices, lignes, retraitements, hypothèses surchargées et méthodes."""
    for ex in dossier.exercices:
        ex_db = ExerciceDB(
            dossier_id=dossier_id,
            date_debut=ex.date_debut,
            date_cloture=ex.date_cloture,
            duree_mois=ex.duree_mois,
            schema_comptes=ex.schema_comptes.value if ex.schema_comptes else None,
            code_modele=ex.code_modele,
            langue=ex.langue.value if ex.langue else None,
            verrouille=ex.verrouille,
        )
        session.add(ex_db)
        session.flush()
        assert ex_db.id is not None  # noqa: S101
        for code, v in ex.lignes.items():
            session.add(
                LigneBnbDB(
                    exercice_id=ex_db.id,
                    code=code,
                    valeur=v.valeur,
                    source=v.source.model_dump(mode="json"),
                    confiance=v.confiance,
                    statut=v.statut.value,
                    valeur_origine=v.valeur_origine,
                    commentaire=v.commentaire,
                )
            )
    for r in dossier.retraitements:
        session.add(
            RetraitementDB(
                dossier_id=dossier_id,
                exercice=r.exercice,
                categorie=r.categorie.value,
                niveau=r.niveau.value if r.niveau else None,
                libelle=r.libelle,
                code_bnb=r.code_bnb,
                montant=r.montant,
                impact_fiscal=r.impact_fiscal,
                justification=r.justification,
                nature=r.nature,
                valeur_comptable=r.valeur_comptable,
                valeur_normative=r.valeur_normative,
                modele=r.modele,
                piste=r.piste,
                origine=r.origine,
                piece_justificative=r.piece_justificative,
                option=r.option,
            )
        )
    db_dossier = session.get(DossierDB, dossier_id)
    if db_dossier is not None:
        db_dossier.normalisation = dossier.normalisation.model_dump(mode="json")
        db_dossier.decisions_pistes = {
            k: d.model_dump(mode="json") for k, d in dossier.decisions_pistes.items()
        }
        db_dossier.questionnaire = dossier.questionnaire.model_dump(mode="json")
        db_dossier.immeuble_dirigeant = dossier.immeuble_dirigeant.model_dump(mode="json")
        db_dossier.pont_titres = dossier.pont_titres.model_dump(mode="json")
    for h in dossier.hypotheses.values():
        if h.surchargee:
            session.add(
                HypotheseDB(
                    dossier_id=dossier_id,
                    cle=h.cle,
                    valeur=h.valeur,
                    source=h.source,
                    date_source=h.date_source,
                )
            )
    for m in dossier.methodes:
        session.add(
            MethodeConfigDB(
                dossier_id=dossier_id,
                instance=m.instance,
                methode_id=m.methode_id,
                active=m.active,
                poids=m.poids,
                parametres=m.parametres,
                justification_exclusion=m.justification_exclusion,
            )
        )
    session.commit()


def lire(session: Session, dossier_id: int) -> Dossier:
    db = _obtenir(session, dossier_id)
    exercices = []
    for ex in session.exec(
        select(ExerciceDB)
        .where(ExerciceDB.dossier_id == dossier_id)
        .order_by(col(ExerciceDB.date_cloture).desc())
    ):
        lignes = {
            ligne.code: ValeurTracee(
                valeur=ligne.valeur,
                source=Source.model_validate(ligne.source),
                confiance=ligne.confiance if ligne.confiance is not None else Decimal(1),
                statut=StatutLigne(ligne.statut),
                valeur_origine=ligne.valeur_origine,
                commentaire=ligne.commentaire,
            )
            for ligne in session.exec(select(LigneBnbDB).where(LigneBnbDB.exercice_id == ex.id))
        }
        exercices.append(
            Exercice(
                date_debut=ex.date_debut,
                date_cloture=ex.date_cloture,
                duree_mois=ex.duree_mois,
                schema_comptes=Schema(ex.schema_comptes) if ex.schema_comptes else None,
                code_modele=ex.code_modele,
                langue=Langue(ex.langue) if ex.langue else None,
                verrouille=ex.verrouille,
                comparatif=ex.comparatif,
                lignes=lignes,
            )
        )
    retraitements = [
        Retraitement(
            id=str(r.id),
            exercice=r.exercice,
            categorie=CategorieRetraitement(r.categorie),
            niveau=NiveauRetraitement(r.niveau) if r.niveau else None,
            libelle=r.libelle,
            code_bnb=r.code_bnb,
            montant=r.montant,
            impact_fiscal=r.impact_fiscal,
            justification=r.justification,
            nature=r.nature if r.nature in ("charge", "produit") else None,
            valeur_comptable=r.valeur_comptable,
            valeur_normative=r.valeur_normative,
            modele=r.modele,
            piste=r.piste,
            origine=r.origine if r.origine in ("direction", "analyste") else None,
            piece_justificative=r.piece_justificative,
            option=r.option,
        )
        for r in session.exec(select(RetraitementDB).where(RetraitementDB.dossier_id == dossier_id))
    ]
    hypotheses = {
        h.cle: Hypothese(
            cle=h.cle, valeur=h.valeur, source=h.source, date_source=h.date_source, surchargee=True
        )
        for h in session.exec(select(HypotheseDB).where(HypotheseDB.dossier_id == dossier_id))
    }
    methodes = [
        MethodeConfig(
            instance=m.instance,
            methode_id=m.methode_id,
            active=m.active,
            poids=m.poids if m.poids is not None else Decimal(0),
            parametres=m.parametres,
            justification_exclusion=m.justification_exclusion,
        )
        for m in session.exec(
            select(MethodeConfigDB).where(MethodeConfigDB.dossier_id == dossier_id)
        )
    ]
    return Dossier(
        id=db.id,
        societe=Societe(
            denomination=db.denomination,
            bce=db.bce,
            forme_juridique=db.forme_juridique,
            nace_bel=db.nace_bel,
            siege=db.siege,
            region=Region(db.region) if db.region else None,
        ),
        contexte=Contexte(
            date_evaluation=db.date_evaluation,
            objet=ObjetEvaluation(db.objet) if db.objet else None,
            profil=ProfilSociete(db.profil) if db.profil else None,
            quote_part_evaluee=db.quote_part_evaluee
            if db.quote_part_evaluee is not None
            else Decimal(1),
            nombre_actions=db.nombre_actions,
            secteur_reference=db.secteur_reference,
            prereglage=db.prereglage,
            nom_code=db.nom_code,
            **{
                k: v
                for k, v in (
                    ("base_valeur", db.base_valeur),
                    ("convention_multiples", db.convention_multiples),
                    ("traitement_immobilier", db.traitement_immobilier),
                )
                if v is not None
            },
        ),
        exercices=exercices,
        retraitements=retraitements,
        normalisation=ParametresNormalisation.model_validate(db.normalisation or {}),
        decisions_pistes={
            k: DecisionPiste.model_validate(v) for k, v in (db.decisions_pistes or {}).items()
        },
        questionnaire=Questionnaire.model_validate(db.questionnaire or {}),
        immeuble_dirigeant=ImmeubleDirigeant.model_validate(db.immeuble_dirigeant or {}),
        pont_titres=ParametresPont.model_validate(db.pont_titres or {}),
        hypotheses=hypotheses,
        methodes=methodes,
        synthese=Synthese(
            commentaire=db.commentaire_synthese,
            justification_ponderation=db.justification_ponderation,
            contexte_retenu=db.contexte_synthese
            if db.contexte_synthese in ("controle", "minoritaire")
            else None,
            facteurs_appliques=dict(db.facteurs_contexte or {}),
        ),
        cree_le=db.cree_le,
        modifie_le=db.modifie_le,
    )


def _obtenir(session: Session, dossier_id: int) -> DossierDB:
    db = session.get(DossierDB, dossier_id)
    if db is None:
        raise DossierIntrouvableError(dossier_id)
    return db


def enregistrer_normalisation(
    session: Session, dossier_id: int, parametres: ParametresNormalisation
) -> None:
    db = _obtenir(session, dossier_id)
    db.normalisation = parametres.model_dump(mode="json")
    db.modifie_le = datetime.now(UTC)
    session.commit()


def enregistrer_decision_piste(
    session: Session, dossier_id: int, piste: str, decision: DecisionPiste | None
) -> None:
    """Enregistre (ou retire si `decision` est None) la décision sur une alerte de normalisation."""
    db = _obtenir(session, dossier_id)
    decisions = dict(db.decisions_pistes or {})
    if decision is None:
        decisions.pop(piste, None)
    else:
        decisions[piste] = decision.model_dump(mode="json")
    db.decisions_pistes = decisions  # nouvel objet : la colonne JSON est bien marquée modifiée
    db.modifie_le = datetime.now(UTC)
    session.commit()


def enregistrer_questionnaire(session: Session, dossier_id: int, q: Questionnaire) -> Questionnaire:
    """Enregistre le questionnaire client (remplace l'ensemble des réponses)."""
    db = _obtenir(session, dossier_id)
    enregistre = q.model_copy(update={"mis_a_jour_le": datetime.now(UTC)})
    db.questionnaire = enregistre.model_dump(mode="json")
    db.modifie_le = datetime.now(UTC)
    session.commit()
    return enregistre


def enregistrer_pont(session: Session, dossier_id: int, pont: ParametresPont) -> ParametresPont:
    """Enregistre les paramètres du passage valeur d'entreprise → titres (remplacement)."""
    db = _obtenir(session, dossier_id)
    db.pont_titres = pont.model_dump(mode="json")
    db.modifie_le = datetime.now(UTC)
    session.commit()
    return pont


def enregistrer_immeuble(
    session: Session, dossier_id: int, immeuble: ImmeubleDirigeant
) -> ImmeubleDirigeant:
    """Enregistre l'immeuble du dirigeant (remplace les valeurs précédentes)."""
    db = _obtenir(session, dossier_id)
    db.immeuble_dirigeant = immeuble.model_dump(mode="json")
    db.modifie_le = datetime.now(UTC)
    session.commit()
    return immeuble


def enregistrer_synthese(
    session: Session,
    dossier_id: int,
    *,
    commentaire: str | None,
    justification_ponderation: str | None,
    contexte_retenu: str | None = None,
    facteurs_appliques: dict[str, bool] | None = None,
) -> None:
    db = _obtenir(session, dossier_id)
    db.commentaire_synthese = commentaire
    db.justification_ponderation = justification_ponderation
    db.contexte_synthese = contexte_retenu
    db.facteurs_contexte = dict(facteurs_appliques or {})
    db.modifie_le = datetime.now(UTC)
    session.commit()
