"""Import de dépôts dans un dossier : stockage du fichier, extraction, fusion des exercices.

Règles de fusion :
- chaque exercice retient la source la plus fiable (rang : XBRL / CSV > export Excel > PDF >
  OCR ; un dépôt principal passe avant une colonne « exercice précédent » d'un autre dépôt ;
  un dépôt rectificatif connu passe avant le dépôt initial) ;
- une source moins fiable ne fait que compléter les codes absents ;
- les lignes corrigées ou saisies à la main ne sont jamais écrasées ;
- un exercice verrouillé n'est jamais modifié ;
- le numéro BCE du dépôt doit correspondre à celui du dossier (rempli s'il était vide) ;
- les comparatifs sont rapprochés du dépôt de l'exercice précédent (reclassements signalés).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from pydantic import Field
from sqlmodel import Session, col, select

from app.core.types import (
    Alerte,
    Modele,
    NiveauAlerte,
    Source,
    StatutLigne,
    TypeSource,
    ValeurTracee,
)
from app.extraction.commun import empreinte
from app.extraction.llm_fallback import ClientMessages
from app.extraction.pipeline import extraire
from app.extraction.rapprochement import EcartComparatif, rapprocher
from app.extraction.resultat import (
    ExerciceExtrait,
    ExtractionError,
    FormatDepot,
    MetadonneesDepot,
)
from app.models.db import DossierDB, ExerciceDB, FichierImportDB, LigneBnbDB

RANG_FORMAT = {
    FormatDepot.XBRL: 50,
    FormatDepot.CSV_CBSO: 50,
    FormatDepot.EXCEL_MULTI: 40,
    FormatDepot.PDF: 30,
    FormatDepot.BALANCE: 20,  # comptes internes : un dépôt publié l'emporte toujours
    FormatDepot.PDF_COMPTABLE: 20,  # rapport d'un logiciel comptable : idem
}
MALUS_OCR = 10
MALUS_COMPARATIF = 25
BONUS_RECTIFICATIF = 5
EXTENSIONS = {
    FormatDepot.XBRL: "xbrl",
    FormatDepot.CSV_CBSO: "csv",
    FormatDepot.PDF: "pdf",
    FormatDepot.EXCEL_MULTI: "xlsx",
    FormatDepot.PDF_COMPTABLE: "pdf",
}


class ImportRefuseError(ValueError):
    """Le dépôt ne peut pas être rattaché à ce dossier."""


class ActionExercice(Modele):
    date_cloture: date
    action: str  # cree | remplace | complete | ignore_verrouille | ignore_moins_fiable
    comparatif: bool
    lignes: int
    duree_mois: int | None = None


class RapportImport(Modele):
    fichier_id: int
    nom: str
    format: FormatDepot
    deja_importe: bool = False
    metadonnees: MetadonneesDepot = Field(default_factory=MetadonneesDepot)
    exercices: list[ActionExercice] = Field(default_factory=list)
    alertes: list[Alerte] = Field(default_factory=list)
    ecarts_comparatifs: dict[str, list[EcartComparatif]] = Field(default_factory=dict)


def _rang(fmt: FormatDepot, ex: ExerciceExtrait, md: MetadonneesDepot) -> int:
    rang = RANG_FORMAT.get(fmt, 0)
    lignes = list(ex.lignes.values())
    if lignes and all(v.source.type is TypeSource.OCR for v in lignes):
        rang -= MALUS_OCR
    if ex.comparatif:
        rang -= MALUS_COMPARATIF
    elif md.rectificatif:
        rang += BONUS_RECTIFICATIF
    return rang


def _lignes_exercice(session: Session, exercice_id: int) -> dict[str, LigneBnbDB]:
    return {
        ligne.code: ligne
        for ligne in session.exec(select(LigneBnbDB).where(LigneBnbDB.exercice_id == exercice_id))
    }


def _vers_extrait(ex_db: ExerciceDB, lignes: dict[str, LigneBnbDB]) -> ExerciceExtrait:
    return ExerciceExtrait(
        date_debut=ex_db.date_debut,
        date_cloture=ex_db.date_cloture,
        duree_mois=ex_db.duree_mois,
        comparatif=ex_db.comparatif,
        lignes={
            c: ValeurTracee(
                valeur=lg.valeur,
                source=Source.model_validate(lg.source),
                confiance=lg.confiance if lg.confiance is not None else Decimal(1),
            )
            for c, lg in lignes.items()
        },
    )


def _ecrire_ligne(session: Session, exercice_id: int, code: str, v: ValeurTracee) -> None:
    session.add(
        LigneBnbDB(
            exercice_id=exercice_id,
            code=code,
            valeur=v.valeur,
            source=v.source.model_dump(mode="json"),
            confiance=v.confiance,
            statut=v.statut.value,
            valeur_origine=v.valeur_origine,
            commentaire=v.commentaire,
        )
    )


def importer(
    session: Session,
    dossier_id: int,
    *,
    nom: str,
    contenu: bytes,
    dossier_uploads: Path,
    client_llm: ClientMessages | None = None,
    modele_llm: str | None = None,
) -> RapportImport:
    dossier = session.get(DossierDB, dossier_id)
    if dossier is None:
        raise LookupError(dossier_id)
    sha = empreinte(contenu)
    existant = session.exec(
        select(FichierImportDB).where(
            FichierImportDB.dossier_id == dossier_id, FichierImportDB.sha256 == sha
        )
    ).first()
    if existant is not None and existant.id is not None:
        rapport = RapportImport.model_validate(existant.rapport)
        return rapport.model_copy(update={"deja_importe": True})

    resultat = extraire(contenu, nom, client_llm=client_llm, modele_llm=modele_llm)
    md = resultat.metadonnees
    if md.bce and dossier.bce and md.bce != dossier.bce:
        raise ImportRefuseError(
            f"Le dépôt concerne l'entreprise {md.bce}, le dossier l'entreprise {dossier.bce}."
        )
    if md.bce and not dossier.bce:
        dossier.bce = md.bce
    if md.forme_juridique and not dossier.forme_juridique:
        dossier.forme_juridique = md.forme_juridique

    # Stockage du fichier source (traçabilité : page et zone de chaque valeur)
    dossier_cible = dossier_uploads / str(dossier_id)
    dossier_cible.mkdir(parents=True, exist_ok=True)
    chemin = dossier_cible / f"{sha}.{EXTENSIONS.get(resultat.format, 'bin')}"
    chemin.write_bytes(contenu)
    fichier = FichierImportDB(
        dossier_id=dossier_id,
        nom=nom,
        sha256=sha,
        format=resultat.format.value,
        chemin=str(chemin),
        taille=len(contenu),
        schema_detecte=md.schema_comptes.value if md.schema_comptes else None,
        langue=md.langue.value if md.langue else None,
    )
    session.add(fichier)
    session.flush()
    assert fichier.id is not None  # noqa: S101

    rapport = RapportImport(
        fichier_id=fichier.id,
        nom=nom,
        format=resultat.format,
        metadonnees=md,
        alertes=list(resultat.alertes),
    )
    for ex in resultat.exercices:
        if ex.cloture_supposee:
            _rattacher_annee(session, dossier_id, ex, rapport)
    # Principaux d'abord (ils priment sur les comparatifs du même fichier)
    for ex in sorted(resultat.exercices, key=lambda e: (e.comparatif, -e.date_cloture.toordinal())):
        rapport.exercices.append(
            _fusionner(
                session,
                dossier_id,
                fichier_id=fichier.id,
                fmt=resultat.format,
                md=md,
                ex=ex,
                rapport=rapport,
            )
        )
    fichier.rapport = rapport.model_dump(mode="json")
    dossier.modifie_le = datetime.now(UTC)
    session.add(fichier)
    session.add(dossier)
    session.commit()
    return rapport


def _rattacher_annee(
    session: Session, dossier_id: int, ex: ExerciceExtrait, rapport: RapportImport
) -> None:
    """Document daté par sa seule année : exercice du dossier clôturé la même année."""
    candidats = [
        e
        for e in session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == dossier_id))
        if e.date_cloture.year == ex.date_cloture.year
    ]
    if len(candidats) != 1:
        return
    cible = candidats[0]
    if cible.date_cloture != ex.date_cloture:
        rapport.alertes.append(
            Alerte(
                code="rattachement_annee",
                niveau=NiveauAlerte.INFO,
                message=f"Document de l'année {ex.date_cloture.year} rattaché à l'exercice clôturé "
                f"le {cible.date_cloture:%d/%m/%Y} (dates du dépôt déjà importé).",
            )
        )
    ex.date_cloture, ex.date_debut = cible.date_cloture, cible.date_debut
    ex.duree_mois = cible.duree_mois


def _ecarts_sources(
    ex: ExerciceExtrait, existantes: dict[str, LigneBnbDB], rapport: RapportImport
) -> None:
    """Montants différents entre le document importé et la source retenue (même rubrique)."""
    ecarts = [
        f"{code} : {v.valeur} € / retenu {existantes[code].valeur} €"
        for code, v in ex.lignes.items()
        if code in existantes
        and v.valeur is not None
        and existantes[code].valeur is not None
        and abs(v.valeur - (existantes[code].valeur or Decimal(0))) > Decimal(1)
    ]
    if ecarts:
        rapport.alertes.append(
            Alerte(
                code="ecart_sources",
                niveau=NiveauAlerte.ATTENTION,
                message=f"Exercice {ex.date_cloture:%d/%m/%Y} : {len(ecarts)} montant(s) du "
                "document différent(s) de la source retenue (plus fiable, conservée) : "
                + " ; ".join(ecarts[:6])
                + (" …" if len(ecarts) > 6 else "")  # noqa: PLR2004
                + ". Écritures postérieures, reclassements ou document provisoire ?",
            )
        )


def _fusionner(  # noqa: PLR0912 — règles de fusion énumérées dans la docstring du module
    session: Session,
    dossier_id: int,
    *,
    fichier_id: int,
    fmt: FormatDepot,
    md: MetadonneesDepot,
    ex: ExerciceExtrait,
    rapport: RapportImport,
) -> ActionExercice:
    rang = _rang(fmt, ex, md)
    ex_db = session.exec(
        select(ExerciceDB).where(
            ExerciceDB.dossier_id == dossier_id, ExerciceDB.date_cloture == ex.date_cloture
        )
    ).first()
    action = ActionExercice(
        date_cloture=ex.date_cloture,
        action="cree",
        comparatif=ex.comparatif,
        lignes=len(ex.lignes),
        duree_mois=ex.duree_mois,
    )
    if ex_db is None:
        ex_db = ExerciceDB(
            dossier_id=dossier_id,
            date_debut=ex.date_debut,
            date_cloture=ex.date_cloture,
            duree_mois=ex.duree_mois or 12,
            schema_comptes=md.schema_comptes.value if md.schema_comptes else None,
            code_modele=md.code_modele,
            langue=md.langue.value if md.langue else None,
            fichier_id=fichier_id,
            rang_source=rang,
            reference_depot=md.reference,
            comparatif=ex.comparatif,
        )
        session.add(ex_db)
        session.flush()
        assert ex_db.id is not None  # noqa: S101
        for code, v in ex.lignes.items():
            _ecrire_ligne(session, ex_db.id, code, v)
        return action
    assert ex_db.id is not None  # noqa: S101
    existantes = _lignes_exercice(session, ex_db.id)

    if ex.comparatif != ex_db.comparatif:
        _rapprocher(ex, _vers_extrait(ex_db, existantes), rapport)
    if ex_db.verrouille:
        action.action = "ignore_verrouille"
        return action
    manuelles = {
        c
        for c, lg in existantes.items()
        if lg.statut in (StatutLigne.CORRIGE.value, StatutLigne.SAISI.value)
    }
    if rang > ex_db.rang_source:
        for code, lg in existantes.items():
            if code not in manuelles:
                session.delete(lg)
        session.flush()
        for code, v in ex.lignes.items():
            if code not in manuelles:
                _ecrire_ligne(session, ex_db.id, code, v)
        ex_db.rang_source, ex_db.fichier_id, ex_db.comparatif = rang, fichier_id, ex.comparatif
        ex_db.reference_depot = md.reference
        ex_db.date_debut = ex.date_debut or ex_db.date_debut
        ex_db.duree_mois = ex.duree_mois or ex_db.duree_mois
        if md.schema_comptes:
            ex_db.schema_comptes = md.schema_comptes.value
        ex_db.code_modele = md.code_modele or ex_db.code_modele
        action.action = "remplace"
    else:
        if fmt in (FormatDepot.PDF_COMPTABLE, FormatDepot.BALANCE) and not ex.comparatif:
            _ecarts_sources(ex, existantes, rapport)
        nouveaux = [c for c in ex.lignes if c not in existantes]
        for code in nouveaux:
            _ecrire_ligne(session, ex_db.id, code, ex.lignes[code])
        action.action = "complete" if nouveaux else "ignore_moins_fiable"
        action.lignes = len(nouveaux)
        if (
            rang == ex_db.rang_source
            and not ex.comparatif
            and nouveaux == []
            and ex_db.reference_depot not in (None, md.reference)
        ):
            rapport.alertes.append(
                Alerte(
                    code="depot_concurrent",
                    niveau=NiveauAlerte.ATTENTION,
                    message=f"Exercice {ex.date_cloture:%d/%m/%Y} : un autre dépôt de même "
                    f"fiabilité ({ex_db.reference_depot}) est déjà retenu. S'il s'agit d'un dépôt "
                    "rectificatif, importez son CSV (qui l'indique) ou corrigez les valeurs.",
                )
            )
    session.add(ex_db)
    return action


def _rapprocher(ex: ExerciceExtrait, existant: ExerciceExtrait, rapport: RapportImport) -> None:
    """Comparatif d'un dépôt contre le dépôt principal du même exercice (dans les deux sens)."""
    precedent, comparatif = (existant, ex) if ex.comparatif else (ex, existant)
    ecarts = [e for e in rapprocher(comparatif, precedent) if not e.arrondi]
    if not ecarts:
        return
    rapport.ecarts_comparatifs[ex.date_cloture.isoformat()] = ecarts
    rapport.alertes.append(
        Alerte(
            code="reclassement",
            niveau=NiveauAlerte.ATTENTION,
            message=f"Exercice {ex.date_cloture:%d/%m/%Y} : {len(ecarts)} montant(s) différent(s) "
            "entre le dépôt de l'exercice et le comparatif publié l'année suivante (reclassement, "
            "retraitement ou rectification).",
        )
    )


def lister_imports(session: Session, dossier_id: int) -> list[FichierImportDB]:
    return list(
        session.exec(
            select(FichierImportDB)
            .where(FichierImportDB.dossier_id == dossier_id)
            .order_by(col(FichierImportDB.importe_le).desc())
        )
    )


def corriger_ligne(
    session: Session,
    dossier_id: int,
    *,
    date_cloture: date,
    code: str,
    valeur: Decimal | None,
    commentaire: str | None,
) -> LigneBnbDB:
    """Correction manuelle (statut « corrige », valeur d'origine conservée) ou saisie d'un code
    absent (statut « saisi »)."""
    ex_db = _exercice(session, dossier_id, date_cloture)
    if ex_db.verrouille:
        raise ImportRefuseError("Exercice verrouillé : déverrouillez-le pour le modifier.")
    assert ex_db.id is not None  # noqa: S101
    ligne = _lignes_exercice(session, ex_db.id).get(code)
    if ligne is None:
        ligne = LigneBnbDB(
            exercice_id=ex_db.id,
            code=code,
            valeur=valeur,
            statut=StatutLigne.SAISI.value,
            source=Source(type=TypeSource.SAISIE, code_bnb=code, exercice=date_cloture).model_dump(
                mode="json"
            ),
            confiance=Decimal(1),
            commentaire=commentaire,
        )
    else:
        if ligne.statut == StatutLigne.EXTRAIT.value:
            ligne.valeur_origine = ligne.valeur
            ligne.statut = StatutLigne.CORRIGE.value
        ligne.valeur, ligne.confiance, ligne.commentaire = valeur, Decimal(1), commentaire
    session.add(ligne)
    session.commit()
    session.refresh(ligne)
    return ligne


def verrouiller(session: Session, dossier_id: int, date_cloture: date, etat: bool) -> ExerciceDB:
    ex_db = _exercice(session, dossier_id, date_cloture)
    ex_db.verrouille = etat
    session.add(ex_db)
    session.commit()
    session.refresh(ex_db)
    return ex_db


def supprimer_exercice(session: Session, dossier_id: int, date_cloture: date) -> None:
    ex_db = _exercice(session, dossier_id, date_cloture)
    if ex_db.verrouille:
        raise ImportRefuseError("Exercice verrouillé : déverrouillez-le pour le supprimer.")
    assert ex_db.id is not None  # noqa: S101
    for ligne in _lignes_exercice(session, ex_db.id).values():
        session.delete(ligne)
    session.delete(ex_db)
    session.commit()


class SuppressionImport(Modele):
    """Résultat de la suppression d'un fichier importé."""

    fichier: str
    exercices_recalcules: list[date] = Field(default_factory=list)
    exercices_supprimes: list[date] = Field(default_factory=list)
    alertes: list[Alerte] = Field(default_factory=list)


def supprimer_import(  # noqa: PLR0912 — étapes énumérées dans la docstring
    session: Session,
    dossier_id: int,
    fichier_id: int,
    *,
    client_llm: ClientMessages | None = None,
    modele_llm: str | None = None,
) -> SuppressionImport:
    """Retire un fichier importé de l'analyse : le fichier et ses données disparaissent.

    Les exercices non verrouillés sont reconstitués à partir des fichiers restants, réimportés
    dans leur ordre d'import (mêmes règles de fusion : une valeur remplacée par le fichier
    supprimé retrouve celle de la source suivante). Les lignes corrigées ou saisies à la main
    sont conservées ; un exercice qui n'a plus aucune donnée est supprimé. Refusé si un exercice
    verrouillé contient des valeurs du fichier (le déverrouiller d'abord).
    """
    f = session.get(FichierImportDB, fichier_id)
    if f is None or f.dossier_id != dossier_id:
        raise LookupError(f"Fichier {fichier_id} introuvable.")
    dossier = session.get(DossierDB, dossier_id)
    assert dossier is not None  # noqa: S101
    exercices = list(session.exec(select(ExerciceDB).where(ExerciceDB.dossier_id == dossier_id)))
    for ex_db in exercices:
        assert ex_db.id is not None  # noqa: S101
        if not ex_db.verrouille:
            continue
        lignes = _lignes_exercice(session, ex_db.id).values()
        if ex_db.fichier_id == f.id or any(lg.source.get("fichier") == f.nom for lg in lignes):
            raise ImportRefuseError(
                f"L'exercice clôturé le {ex_db.date_cloture:%d/%m/%Y} est verrouillé et contient "
                "des valeurs de ce fichier : déverrouillez-le avant de supprimer le fichier."
            )
    resultat = SuppressionImport(fichier=f.nom)

    # 1. Exercices non verrouillés : ne garder que les lignes manuelles, sources remises à zéro
    for ex_db in exercices:
        assert ex_db.id is not None  # noqa: S101
        if ex_db.verrouille:
            continue
        for lg in _lignes_exercice(session, ex_db.id).values():
            if lg.statut not in (StatutLigne.CORRIGE.value, StatutLigne.SAISI.value):
                session.delete(lg)
        ex_db.rang_source, ex_db.fichier_id, ex_db.reference_depot = 0, None, None
        session.add(ex_db)
    chemin = Path(f.chemin)
    session.delete(f)
    session.flush()
    if chemin.is_file():
        chemin.unlink()

    # 2. Réimport des fichiers restants, dans leur ordre d'import
    restants = sorted(
        session.exec(select(FichierImportDB).where(FichierImportDB.dossier_id == dossier_id)),
        key=lambda x: (x.importe_le, x.id or 0),
    )
    for autre in restants:
        _reimporter(session, dossier_id, autre, resultat, client_llm, modele_llm)

    # 3. Exercices sans aucune donnée : supprimés
    for ex_db in exercices:
        assert ex_db.id is not None  # noqa: S101
        if ex_db.verrouille:
            continue
        if _lignes_exercice(session, ex_db.id):
            resultat.exercices_recalcules.append(ex_db.date_cloture)
        else:
            session.delete(ex_db)
            resultat.exercices_supprimes.append(ex_db.date_cloture)
    dossier.modifie_le = datetime.now(UTC)
    session.add(dossier)
    session.commit()
    resultat.exercices_recalcules.sort()
    resultat.exercices_supprimes.sort()
    return resultat


def _reimporter(  # noqa: PLR0913, PLR0917
    session: Session,
    dossier_id: int,
    autre: FichierImportDB,
    resultat: SuppressionImport,
    client_llm: ClientMessages | None,
    modele_llm: str | None,
) -> None:
    """Relit un fichier déjà importé et le fusionne de nouveau (mêmes règles qu'à l'import)."""
    assert autre.id is not None  # noqa: S101
    try:
        contenu = Path(autre.chemin).read_bytes()
        extrait = extraire(contenu, autre.nom, client_llm=client_llm, modele_llm=modele_llm)
    except (OSError, ExtractionError) as exc:
        resultat.alertes.append(
            Alerte(
                code="reimport_impossible",
                niveau=NiveauAlerte.CRITIQUE,
                message=f"{autre.nom} : relecture impossible ({exc}) ; ses données ne sont "
                "plus dans l'analyse. Réimportez-le.",
            )
        )
        return
    rapport = RapportImport(
        fichier_id=autre.id,
        nom=autre.nom,
        format=extrait.format,
        metadonnees=extrait.metadonnees,
        alertes=list(extrait.alertes),
    )
    for ex in extrait.exercices:
        if ex.cloture_supposee:
            _rattacher_annee(session, dossier_id, ex, rapport)
    for ex in sorted(extrait.exercices, key=lambda e: (e.comparatif, -e.date_cloture.toordinal())):
        rapport.exercices.append(
            _fusionner(
                session,
                dossier_id,
                fichier_id=autre.id,
                fmt=extrait.format,
                md=extrait.metadonnees,
                ex=ex,
                rapport=rapport,
            )
        )
    autre.rapport = rapport.model_dump(mode="json")
    session.add(autre)
    session.flush()


def _exercice(session: Session, dossier_id: int, date_cloture: date) -> ExerciceDB:
    ex_db = session.exec(
        select(ExerciceDB).where(
            ExerciceDB.dossier_id == dossier_id, ExerciceDB.date_cloture == date_cloture
        )
    ).first()
    if ex_db is None:
        raise LookupError(f"Exercice {date_cloture} introuvable.")
    return ex_db


__all__ = [
    "ExtractionError",
    "ImportRefuseError",
    "RapportImport",
    "SuppressionImport",
    "importer",
    "supprimer_import",
]
