import pytest
import mcp_server
from approval import make_token, check_token
#test_mcp_server.py teste le serveur MCP : historique, jeton d'approbation, contrôle d'accès, doublons.

TITRE, DESC = "Remplacer le joint", "Fuite constatée"

@pytest.fixture(autouse=True)
def fichier_tickets(tmp_path, monkeypatch):
    # Chaque test utilise son propre fichier de tickets
    monkeypatch.setattr(mcp_server, "TICKETS_FILE", str(tmp_path / "tickets.json"))

def demande(user="technicien1", eq="POMPE-01", titre=TITRE, desc=DESC):
    token = make_token(user, eq, titre, desc)
    return {"equipment_id": eq, "title": titre, "description": desc, "approval_token": token}

def test_historique_connu():
    res = mcp_server.get_equipment_history("POMPE-01")
    assert len(res) == 2 and res[0]["date"] == "2026-09-12"

def test_historique_equipement_inconnu():
    res = mcp_server.get_equipment_history("POMPE-99")
    assert "erreur" in res[0]

def test_tickets_ouverts():
    assert len(mcp_server.get_open_tickets("MOTEUR-02")) == 1
    assert mcp_server.get_open_tickets("POMPE-01") == []

def test_creation_avec_jeton_valide():
    res = mcp_server.create_ticket(**demande())
    assert res["statut"] == "créé"
    assert res["ticket"]["created_by"] == "technicien1"

def test_doublon():
    assert mcp_server.create_ticket(**demande())["statut"] == "créé"
    assert mcp_server.create_ticket(**demande())["statut"] == "doublon"
    assert len(mcp_server.get_open_tickets("POMPE-01")) == 1

def test_contenu_modifie_apres_approbation():
    d = demande()
    d["description"] = "Autre texte"
    assert "Refusé" in mcp_server.create_ticket(**d)["erreur"]

def test_sans_jeton():
    d = demande()
    d["approval_token"] = ""
    assert "Refusé" in mcp_server.create_ticket(**d)["erreur"]

def test_jeton_falsifie():
    d = demande()
    d["approval_token"] = "technicien1:" + "0" * 64
    assert "Refusé" in mcp_server.create_ticket(**d)["erreur"]

def test_usurpation_d_identite():
    # On garde la signature de technicien1 mais on se fait passer pour technicien2
    signature = make_token("technicien1", "POMPE-01", TITRE, DESC).split(":", 1)[1]
    d = demande()
    d["approval_token"] = "technicien2:" + signature
    assert "Refusé" in mcp_server.create_ticket(**d)["erreur"]

def test_acces_equipement_refuse():
    res = mcp_server.create_ticket(**demande(user="technicien2"))
    assert "n'a pas accès" in res["erreur"]

def test_utilisateur_inconnu():
    res = mcp_server.create_ticket(**demande(user="pirate"))
    assert "erreur" in res

def test_equipement_inconnu():
    res = mcp_server.create_ticket(**demande(eq="POMPE-99"))
    assert "erreur" in res

def test_jeton_valide_pour_le_bon_contenu():
    token = make_token("technicien1", "POMPE-01", TITRE, DESC)
    assert check_token(token, "POMPE-01", TITRE, DESC) == "technicien1"
    assert check_token(token, "POMPE-01", TITRE, "Autre") is None
    assert check_token("n'importe quoi", "POMPE-01", TITRE, DESC) is None