from fastapi.testclient import TestClient

from tests.conftest import bce_valide

SOCIETE = {
    "denomination": "Alpha SRL",
    "bce": bce_valide("01234567"),
    "forme_juridique": "SRL",
    "region": "wallonie",
}


def _creer(client: TestClient, **societe: str) -> dict:  # type: ignore[type-arg]
    r = client.post("/api/dossiers", json={"societe": {**SOCIETE, **societe}})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_sante(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    corps = r.json()
    assert corps["statut"] == "ok"
    assert corps["llm_disponible"] is False  # pas de clé → fonction désactivée proprement
    assert corps["nombre_codes_bnb"] > 600


def test_parametres_montants_en_chaines(client: TestClient) -> None:
    corps = client.get("/api/parametres").json()
    assert corps["parametres"]["isoc_taux_normal"]["valeur"] == "0.25"
    assert corps["parametres"]["rf_olo_10_ans"]["valeur"] is None


def test_referentiel_codes(client: TestClient) -> None:
    codes = {c["code"]: c for c in client.get("/api/referentiel/codes").json()}
    assert codes["9900"]["schemas"] == ["abrege", "micro"]
    assert "20/28" not in codes


def test_methodes_livrees(client: TestClient) -> None:
    assert [m["id"] for m in client.get("/api/methodes").json()][:4] == ["M1", "M2", "M3", "M4"]


def test_cycle_de_vie_dossier(client: TestClient) -> None:
    d = _creer(client)
    assert d["contexte"]["quote_part_evaluee"] == "1"
    did = d["id"]

    r = client.patch(
        f"/api/dossiers/{did}",
        json={
            "contexte": {
                "objet": "minoritaire",
                "profil": "pme_operationnelle",
                "quote_part_evaluee": "0.30",
                "date_evaluation": "2026-06-30",
            }
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["contexte"]["quote_part_evaluee"] == "0.30"
    assert r.json()["societe"]["denomination"] == "Alpha SRL"

    copie = client.post(f"/api/dossiers/{did}/dupliquer").json()
    assert copie["id"] != did
    assert copie["societe"]["denomination"] == "Alpha SRL (copie)"
    assert copie["contexte"]["objet"] == "minoritaire"

    assert len(client.get("/api/dossiers").json()) == 2
    assert client.delete(f"/api/dossiers/{did}").status_code == 204
    assert client.get(f"/api/dossiers/{did}").status_code == 404
    assert len(client.get("/api/dossiers").json()) == 1


def test_recherche(client: TestClient) -> None:
    _creer(client, denomination="Alpha SRL")
    _creer(client, denomination="Beta SA", bce=bce_valide("07654321"))
    assert [d["denomination"] for d in client.get("/api/dossiers?q=beta").json()] == ["Beta SA"]
    trouves = client.get("/api/dossiers", params={"q": bce_valide("07654321")[:6]}).json()
    assert [d["denomination"] for d in trouves] == ["Beta SA"]
    assert client.get("/api/dossiers?q=zzz").json() == []


def test_validation(client: TestClient) -> None:
    r = client.post("/api/dossiers", json={"societe": {"denomination": "X", "bce": "123"}})
    assert r.status_code == 422
    r = client.post(
        "/api/dossiers",
        json={"societe": {"denomination": "X"}, "contexte": {"quote_part_evaluee": 0.5}},
    )
    assert r.status_code == 422  # un montant en nombre JSON (float) est refusé
    assert "float interdit" in r.text


def test_dossier_introuvable(client: TestClient) -> None:
    assert client.get("/api/dossiers/999").status_code == 404
    assert client.patch("/api/dossiers/999", json={}).status_code == 404
    assert client.post("/api/dossiers/999/dupliquer").status_code == 404
    assert client.delete("/api/dossiers/999").status_code == 404


def test_archiver_puis_restaurer(client: TestClient) -> None:
    a = client.post("/api/dossiers", json={"societe": {"denomination": "Archivée SRL"}}).json()
    b = client.post("/api/dossiers", json={"societe": {"denomination": "En cours SA"}}).json()
    assert client.post(f"/api/dossiers/{a['id']}/archiver").status_code == 204
    # l'accueil n'affiche plus le dossier archivé ; la liste des archives, oui
    assert [d["id"] for d in client.get("/api/dossiers").json()] == [b["id"]]
    archives = client.get("/api/dossiers?archives=true").json()
    assert [d["id"] for d in archives] == [a["id"]] and archives[0]["archive_le"]
    assert client.get("/api/dossiers/archives/nombre").json() == {"nombre": 1}
    assert [d["id"] for d in client.get("/api/dossiers?archives=true&q=archiv").json()] == [a["id"]]
    # le dossier archivé reste consultable
    assert client.get(f"/api/dossiers/{a['id']}").status_code == 200
    assert client.post(f"/api/dossiers/{a['id']}/desarchiver").status_code == 204
    assert {d["id"] for d in client.get("/api/dossiers").json()} == {a["id"], b["id"]}
    assert client.get("/api/dossiers/archives/nombre").json() == {"nombre": 0}
    assert client.post("/api/dossiers/999/archiver").status_code == 404
