"""Historique des versions : instantané, liste, restauration non destructive."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.api.test_exports import _preparer, _resume


def test_versions_creation_liste_et_restauration(client: TestClient) -> None:
    did = _preparer(client)
    avant = _resume(client, did)
    r = client.post(f"/api/dossiers/{did}/versions", json={"libelle": "Première analyse"})
    assert r.status_code == 201, r.text
    v1 = r.json()
    assert v1["libelle"] == "Première analyse"
    assert v1["resume"]["centrale"] == avant["synthese"]["centrale"]
    # modification : OLO 4 % et suppression du commentaire
    client.put(
        f"/api/dossiers/{did}/hypotheses/rf_olo_10_ans", json={"valeur": "0.04", "source": "test"}
    )
    client.put(f"/api/dossiers/{did}/synthese", json={"commentaire": None})
    modifie = _resume(client, did)
    assert modifie != avant
    # restauration : retour exact à l'état de la version, l'état modifié est conservé
    r = client.post(f"/api/dossiers/{did}/versions/{v1['id']}/restaurer")
    assert r.status_code == 200, r.text
    assert _resume(client, did) == avant
    liste = client.get(f"/api/dossiers/{did}/versions").json()
    assert [v["libelle"] for v in liste] == [
        "Avant restauration de « Première analyse »",
        "Première analyse",
    ]
    assert liste[0]["resume"]["centrale"] == modifie["synthese"]["centrale"]
    # fichiers sources toujours rattachés aux exercices (visionneuse, audit)
    exs = client.get(f"/api/dossiers/{did}/exercices").json()
    assert all(e["fichier_id"] is not None for e in exs if not e["comparatif"])


def test_version_automatique_au_rapport_pdf_et_erreurs(client: TestClient) -> None:
    did = _preparer(client)
    assert client.get(f"/api/dossiers/{did}/export.pdf").status_code == 200
    assert [v["libelle"] for v in client.get(f"/api/dossiers/{did}/versions").json()] == [
        "Rapport PDF émis"
    ]
    assert client.post(f"/api/dossiers/{did}/versions/999/restaurer").status_code == 404
    assert client.get("/api/dossiers/999/versions").status_code == 404
    assert client.post("/api/dossiers/999/versions", json={"libelle": "x"}).status_code == 404
    # suppression du dossier : versions supprimées avec lui
    assert client.delete(f"/api/dossiers/{did}").status_code == 204
