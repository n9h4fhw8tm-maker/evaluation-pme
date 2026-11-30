"""OCR facultatif des PDF scannés (ocrmypdf + Tesseract, langues fra + nld).

Si ocrmypdf ou Tesseract (ou ses langues) sont absents, `ocr_disponible()` renvoie False et le
pipeline signale proprement que le document scanné doit être saisi ou fourni dans un autre format.
Le PDF océrisé est ensuite lu par l'extracteur PDF habituel, avec une confiance réduite.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import tempfile
from decimal import Decimal
from functools import cache
from pathlib import Path

from app.extraction.resultat import ExtractionError

LANGUES = ("fra", "nld")
CONFIANCE_OCR = Decimal("0.75")


@cache
def ocr_disponible() -> bool:
    if importlib.util.find_spec("ocrmypdf") is None:
        return False
    tesseract = shutil.which("tesseract")
    if tesseract is None:
        return False
    sortie = subprocess.run(  # noqa: S603 — exécutable trouvé par shutil.which, sans shell
        [tesseract, "--list-langs"], capture_output=True, text=True, check=False, timeout=30
    )
    langues = set(sortie.stdout.split())
    return all(lg in langues for lg in LANGUES)


def oceriser(contenu: bytes) -> bytes:
    """Ajoute une couche texte au PDF scanné et renvoie le nouveau PDF."""
    import ocrmypdf  # noqa: PLC0415 — dépendance facultative

    with tempfile.TemporaryDirectory() as dossier:
        entree, sortie = Path(dossier) / "entree.pdf", Path(dossier) / "sortie.pdf"
        entree.write_bytes(contenu)
        try:
            ocrmypdf.ocr(
                entree,
                sortie,
                language=list(LANGUES),
                force_ocr=True,
                deskew=True,
                progress_bar=False,
                output_type="pdf",
                optimize=0,
                tesseract_pagesegmode=6,  # bloc de texte uniforme : adapté aux tableaux des comptes
            )
        except Exception as exc:  # noqa: BLE001 — ocrmypdf / Tesseract : erreurs variées
            raise ExtractionError(
                f"L'OCR a échoué sur ce document scanné ({type(exc).__name__}). Importez le "
                "XBRL ou le CSV du dépôt, ou saisissez les valeurs."
            ) from exc
        return sortie.read_bytes()
