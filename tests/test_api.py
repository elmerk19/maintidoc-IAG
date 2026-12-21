import io
import pytest
from types import SimpleNamespace
from fastapi.testclient import TestClient
from langgraph.types import Command
from PIL import Image
import api
#test_api.py teste l'API FastAPI : authentification, approbation réservée à l'auteur de la demande, protection contre le rejeu et contrôle des photos envoyées. Le workflow est remplacé par un double.

TECH1 = {"X-API-Key": "cle-tech1"}
TECH2 = {"X-API-Key": "cle-tech2"}
BROUILLON = {"equipment_id": "POMPE-01", "title": "Intervention à prévoir sur POMPE-01", "description": "Demande : test"}

class FauxGraphe:
    def __init__(self):
        self.reprises = []

    def invoke(self, entree, config):
        if isinstance(entree, Command):
            self.reprises.append(entree.resume)
            return {"final": "Ticket traité", "result": {"statut": "créé"}}
        if "ticket" in entree["question"].lower():
            return {"__interrupt__": [SimpleNamespace(value={"ticket": BROUILLON})]}
        return {"final": "Réponse", "pages": [3], "images": []}

def png():
    tampon = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(tampon, format="PNG")
    return tampon.getvalue()

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "graph", FauxGraphe())
    monkeypatch.setattr(api, "PENDING", {})
    monkeypatch.setattr(api, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(api, "analyser", lambda chemin: {"est_un_moteur": "non", "description": "test"})
    return TestClient(api.app)

def demander_ticket(client, headers=TECH1):
    return client.post("/chat", json={"question": "Prépare un ticket pour POMPE-01"}, headers=headers).json()

def test_health(client):
    assert client.get("/health").status_code == 200

def test_chat_sans_cle(client):
    assert client.post("/chat", json={"question": "test"}).status_code == 401

def test_chat_cle_invalide(client):
    assert client.post("/chat", json={"question": "test"}, headers={"X-API-Key": "pirate"}).status_code == 401

def test_chat_question_normale(client):
    data = client.post("/chat", json={"question": "Qu'est-ce que le MTBF ?"}, headers=TECH1).json()
    assert data["status"] == "done" and data["pages"] == [3]

def test_chat_ticket_demande_une_approbation(client):
    data = demander_ticket(client)
    assert data["status"] == "needs_approval"
    assert data["draft"]["equipment_id"] == "POMPE-01"
    assert data["thread_id"]

def test_approbation_sans_cle(client):
    data = demander_ticket(client)
    r = client.post("/approve", json={"thread_id": data["thread_id"], "approved": True})
    assert r.status_code == 401

def test_approbation_par_un_autre_utilisateur(client):
    data = demander_ticket(client, TECH1)
    r = client.post("/approve", json={"thread_id": data["thread_id"], "approved": True}, headers=TECH2)
    assert r.status_code == 403
    assert api.graph.reprises == []   # le workflow n'a pas été repris

def test_approbation_inconnue(client):
    r = client.post("/approve", json={"thread_id": "inexistant", "approved": True}, headers=TECH1)
    assert r.status_code == 404

def test_approbation_par_l_auteur(client):
    data = demander_ticket(client)
    r = client.post("/approve", json={"thread_id": data["thread_id"], "approved": True}, headers=TECH1)
    assert r.status_code == 200 and r.json()["status"] == "done"
    # L'identité transmise au workflow vient de la clé d'API, pas du corps de la requête
    assert api.graph.reprises == [{"approved": True, "user": "technicien1"}]

def test_approbation_rejouee(client):
    data = demander_ticket(client)
    corps = {"thread_id": data["thread_id"], "approved": True}
    assert client.post("/approve", json=corps, headers=TECH1).status_code == 200
    assert client.post("/approve", json=corps, headers=TECH1).status_code == 404

def test_annulation(client):
    data = demander_ticket(client)
    client.post("/approve", json={"thread_id": data["thread_id"], "approved": False}, headers=TECH1)
    assert api.graph.reprises[0]["approved"] is False

def test_analyse_sans_cle(client):
    r = client.post("/analyze", files={"file": ("photo.png", png(), "image/png")})
    assert r.status_code == 401

def test_analyse_extension_refusee(client):
    r = client.post("/analyze", files={"file": ("virus.exe", b"MZ", "application/octet-stream")}, headers=TECH1)
    assert r.status_code == 400

def test_analyse_faux_fichier_image(client):
    r = client.post("/analyze", files={"file": ("photo.png", b"ceci n'est pas une image", "image/png")}, headers=TECH1)
    assert r.status_code == 400

def test_analyse_image_trop_lourde(client):
    gros = b"0" * (8 * 1024 * 1024 + 10)
    r = client.post("/analyze", files={"file": ("photo.png", gros, "image/png")}, headers=TECH1)
    assert r.status_code == 413

def test_analyse_valide(client):
    r = client.post("/analyze", files={"file": ("photo.png", png(), "image/png")}, headers=TECH1)
    assert r.status_code == 200 and r.json()["est_un_moteur"] == "non"