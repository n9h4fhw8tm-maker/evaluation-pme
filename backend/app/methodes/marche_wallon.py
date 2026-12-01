"""Repères de marché : transmissions de PME en Wallonie (Wallonie Entreprendre, 2024).

Source : Wallonie Entreprendre, « La transmission d'entreprises — Chiffres-clés et tendances en
Wallonie en 2024 » (2025), réponses de 99 experts agréés sur 519 transmissions signées en 2024.
Multiples EV/EBITDA moyens par tranche de valeur de transaction (p. 12) et par secteur (p. 15),
effort propre moyen des acquéreurs (p. 17-19), fréquence du crédit vendeur et de l'earn-out (p. 2).

Usage : repères indicatifs (moyennes déclaratives, échantillons sectoriels parfois réduits) ; ils
ne remplacent pas des transactions comparables documentées. Le multiple d'un secteur peut être
repris comme « transaction de référence » de M6 (source citée), l'effort propre comme ordre de
grandeur de l'apport du repreneur dans M9.
"""

from __future__ import annotations

from decimal import Decimal

from app.core.types import Modele

D = Decimal
SOURCE = (
    "Wallonie Entreprendre, La transmission d'entreprises — chiffres-clés et tendances en "
    "Wallonie en 2024 (2025)"
)


class MultipleTranche(Modele):
    tranche: str
    m2022: Decimal
    m2023: Decimal
    m2024: Decimal


class MultipleSecteur(Modele):
    secteur: str
    multiple: Decimal


class EffortPropre(Modele):
    type_acquereur: str
    part: Decimal


class ReperesMarcheWallon(Modele):
    source: str = SOURCE
    annee: int = 2024
    multiple_moyen: Decimal = D("5.7")
    multiple_vlerick_belgique: Decimal = D("6.5")  # M&A Monitor de Vlerick, marché belge
    par_tranche: list[MultipleTranche]
    par_secteur: list[MultipleSecteur]
    effort_propre: list[EffortPropre]
    apport_recommande_banques: str = "25 à 30 % du prix pour les reprises externes"
    part_credit_vendeur: Decimal = D("0.29")
    part_earn_out: Decimal = D("0.14")


REPERES = ReperesMarcheWallon(
    par_tranche=[
        MultipleTranche(tranche="0 à 1 M€", m2022=D("5.2"), m2023=D("5.4"), m2024=D("5.1")),
        MultipleTranche(tranche="1 à 5 M€", m2022=D("6"), m2023=D("5.9"), m2024=D("5.9")),
        MultipleTranche(tranche="5 à 20 M€", m2022=D("7.6"), m2023=D("7.2"), m2024=D("6.7")),
        MultipleTranche(tranche="20 à 50 M€", m2022=D("7.3"), m2023=D("4.8"), m2024=D("6")),
        MultipleTranche(tranche="> 50 M€", m2022=D("12.2"), m2023=D("7.2"), m2024=D("8")),
        MultipleTranche(tranche="Total", m2022=D("6.2"), m2023=D("5.9"), m2024=D("5.7")),
    ],
    par_secteur=[
        MultipleSecteur(secteur=s, multiple=D(m))
        for s, m in (
            ("Production chimie, plastique", "9.8"),
            ("Activité pour la santé humaine / pharma", "8.7"),
            ("Production papier, carton et emballages", "6.3"),
            ("Industrie automobile", "6.2"),
            ("Services", "6"),
            ("Commerce de gros non alimentaire", "5.8"),
            ("Construction", "5.6"),
            ("Production machines et équipements", "5.6"),
            ("Métallurgie", "5.6"),
            ("Édition et imprimerie", "5.5"),
            ("Commerce de détail alimentaire", "5.5"),
            ("Loisirs et Horeca", "5.3"),
            ("Conseils aux entreprises", "5.3"),
            ("Production textile", "5.2"),
            ("Production agro-alimentaire", "5"),
            ("Commerce de détail non alimentaire", "4.9"),
            ("Commerce de gros alimentaire", "4.9"),
            ("ICT", "4.8"),
            ("Transport et logistique", "4.6"),
            ("Production bois", "4"),
        )
    ],
    effort_propre=[
        EffortPropre(type_acquereur="Moyenne de tous les acquéreurs", part=D("0.39")),
        EffortPropre(type_acquereur="Acquéreur financier", part=D("0.57")),
        EffortPropre(type_acquereur="Acquisition stratégique", part=D("0.45")),
        EffortPropre(type_acquereur="Acquéreur(s) individuel(s)", part=D("0.36")),
        EffortPropre(type_acquereur="Repreneur familial", part=D("0.31")),
        EffortPropre(type_acquereur="Management buy-out (MBO)", part=D("0.19")),
    ],
)


def reperes_marche_wallon() -> ReperesMarcheWallon:
    return REPERES
