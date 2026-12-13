import os, json, hashlib
from mcp.server.fastmcp import FastMCP
from approval import check_token
#mcp_server.py simule un service de maintenance (historique, tickets) exposé via MCP. Les données sont fictives. Le serveur contrôle les autorisations et refuse toute création de ticket sans jeton d'approbation valide.

mcp = FastMCP("maintenance")

TICKETS_FILE = "data/tickets.json"

# Données fictives
HISTORY = {
    "POMPE-01": [
        {"date": "2026-09-12", "type": "préventive", "note": "Remplacement des joints de la pompe à combustible"},
        {"date": "2026-06-03", "type": "corrective", "note": "Fuite sur le clapet de refoulement"},
    ],
    "MOTEUR-02": [
        {"date": "2026-10-20", "type": "conditionnelle", "note": "Analyse d'huile : teneur en fer en hausse"},
        {"date": "2026-07-15", "type": "préventive", "note": "Visite des injecteurs"},
    ],
}

# Utilisateurs fictifs et équipements autorisés
USERS = {
    "technicien1": ["POMPE-01", "MOTEUR-02"],
    "technicien2": ["MOTEUR-02"],
}

def _charger():
    if os.path.exists(TICKETS_FILE):
        with open(TICKETS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return [
        {"id": "T-0001", "equipment_id": "MOTEUR-02", "title": "Surveiller la teneur en fer de l'huile",
         "description": "Suivi mensuel de l'analyse d'huile", "status": "ouvert", "key": "initial"},
    ]

def _sauver(tickets):
    os.makedirs("data", exist_ok=True)
    with open(TICKETS_FILE, "w", encoding="utf-8") as f:
        json.dump(tickets, f, ensure_ascii=False, indent=2)

@mcp.tool()
def get_equipment_history(equipment_id: str) -> list:
    """Renvoie l'historique des interventions d'un équipement."""
    if equipment_id not in HISTORY:
        return [{"erreur": f"Équipement inconnu : {equipment_id}"}]
    return HISTORY[equipment_id]

@mcp.tool()
def get_open_tickets(equipment_id: str) -> list:
    """Renvoie les tickets ouverts d'un équipement."""
    return [t for t in _charger() if t["equipment_id"] == equipment_id and t["status"] == "ouvert"]

@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str) -> dict:
    """Crée un ticket. Refuse si le jeton d'approbation est absent ou ne correspond pas au contenu exact."""
    # 1. Le jeton doit être valide pour ce contenu exact
    user = check_token(approval_token, equipment_id, title, description)
    if user is None:
        return {"erreur": "Refusé : approbation absente ou invalide."}
    # 2. L'utilisateur doit avoir accès à l'équipement
    if equipment_id not in USERS.get(user, []):
        return {"erreur": f"Refusé : {user} n'a pas accès à {equipment_id}."}
    # 3. Idempotence : le même contenu ne crée qu'un seul ticket
    cle = hashlib.sha256(f"{equipment_id}|{title}|{description}".encode()).hexdigest()
    tickets = _charger()
    for t in tickets:
        if t["key"] == cle:
            return {"statut": "doublon", "ticket": t}
    ticket = {
        "id": f"T-{len(tickets) + 1:04d}", "equipment_id": equipment_id,
        "title": title, "description": description,
        "status": "ouvert", "created_by": user, "key": cle,
    }
    tickets.append(ticket)
    _sauver(tickets)
    return {"statut": "créé", "ticket": ticket}

if __name__ == "__main__":
    mcp.run()