import asyncio, json, re, sys
from typing import TypedDict, Optional
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from agent import repondre
from approval import make_token
#workflow.py orchestre MaintiDoc avec LangGraph : analyse de la demande, recherche documentaire (agent RAG), consultation de l'historique via MCP, brouillon de ticket, pause pour l'approbation humaine, puis création du ticket via MCP. Budget : 3 appels MCP maximum par demande.

EQUIPEMENTS = ["POMPE-01", "MOTEUR-02"]

def trouver_equipement(texte):
    # Reconnaît "POMPE-01", "pompe 01", "pompe01", "moteur 2", etc.
    m = re.search(r"(pompe|moteur)\s*[-_ ]?\s*0*(\d+)", texte.lower())
    if not m:
        return None
    eq = f"{m.group(1).upper()}-{int(m.group(2)):02d}"
    return eq if eq in EQUIPEMENTS else None

# Client MCP : lance le serveur, appelle un outil, renvoie les résultats
def call_mcp(tool, args):
    async def _run():
        params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                res = await s.call_tool(tool, args)
                return [json.loads(c.text) for c in res.content]
    return asyncio.run(_run())

class State(TypedDict, total=False):
    question: str
    user: str
    equipment_id: Optional[str]
    want_ticket: bool
    want_history: bool
    answer: str
    pages: list
    images: list
    history: list
    open_tickets: list
    draft: dict
    decision: dict
    result: dict
    final: str

def analyser(state: State):
    # Règles simples : plus fiables et plus rapides qu'un appel au modèle
    low = state["question"].lower()
    eq = trouver_equipement(low)
    want_ticket = "ticket" in low
    want_history = want_ticket or "historique" in low or (eq is not None and "intervention" in low)
    return {"equipment_id": eq, "want_ticket": want_ticket, "want_history": want_history}

def rechercher(state: State):
    # Recherche documentaire : l'agent RAG, avec recherche forcée s'il oublie le manuel
    res = repondre(state["question"])
    return {"answer": res["answer"], "pages": res["pages"], "images": res["images"]}

def historique(state: State):
    # 2 appels MCP
    eq = state["equipment_id"]
    hist = call_mcp("get_equipment_history", {"equipment_id": eq})
    tickets = call_mcp("get_open_tickets", {"equipment_id": eq})
    return {"history": hist, "open_tickets": tickets}

def brouillon(state: State):
    # Le brouillon vient seulement de la demande et de l'historique réel : rien n'est inventé.
    # Le contenu reste identique pour la même demande, ce qui permet de détecter les doublons.
    hist = state.get("history") or [{}]
    derniere = hist[0].get("note", "aucune")
    description = (
        f"Demande : {state['question']}\n"
        f"Dernière intervention : {derniere}"
    )
    draft = {
        "equipment_id": state["equipment_id"],
        "title": f"Intervention à prévoir sur {state['equipment_id']}",
        "description": description,
    }
    return {"draft": draft}

def approbation(state: State):
    # Le workflow s'arrête ici jusqu'à la décision de l'humain
    decision = interrupt({"ticket": state["draft"]})
    return {"decision": decision}

def creer(state: State):
    d, dec = state["draft"], state["decision"]
    if not dec.get("approved"):
        return {"result": {"statut": "annulé"}}
    # Le jeton lie l'approbation à l'utilisateur et au contenu exact
    token = make_token(dec["user"], d["equipment_id"], d["title"], d["description"])
    res = call_mcp("create_ticket", {**d, "approval_token": token})   # 3e appel MCP
    return {"result": res[0]}

def _texte_ticket(res):
    # Message lisible pour le résultat de la création
    statut = res.get("statut")
    t = res.get("ticket", {})
    if statut == "créé":
        return f"✅ Ticket {t.get('id')} créé pour {t.get('equipment_id')} : {t.get('title')}"
    if statut == "doublon":
        return f"⚠️ Doublon : le ticket {t.get('id')} existe déjà avec ce contenu. Aucun nouveau ticket n'a été créé."
    if statut == "annulé":
        return "❌ Création annulée : aucun ticket n'a été créé."
    return f"⛔ {res.get('erreur', 'Ticket non créé.')}"

def final(state: State):
    parties = []
    if state.get("answer"):
        parties.append(state["answer"])
    if (state.get("want_ticket") or state.get("want_history")) and not state.get("equipment_id"):
        parties.append("Précisez l'équipement concerné : " + ", ".join(EQUIPEMENTS) + ".")
    if state.get("history"):
        lignes = [
            f"- {h.get('date', '?')} ({h.get('type', '?')}) : {h.get('note', h.get('erreur', ''))}"
            for h in state["history"]
        ]
        parties.append(f"**Historique de {state.get('equipment_id')}**\n" + "\n".join(lignes))
    if state.get("open_tickets"):
        lignes = [f"- {t.get('id')} : {t.get('title')}" for t in state["open_tickets"]]
        parties.append("**Tickets ouverts**\n" + "\n".join(lignes))
    if state.get("result"):
        parties.append(_texte_ticket(state["result"]))
    return {"final": "\n\n".join(parties)}

# Routage
def apres_analyser(state: State):
    # Historique ou ticket : on interroge directement MCP, sans passer par le manuel
    if state.get("want_history"):
        return "historique" if state.get("equipment_id") else "final"
    return "rechercher"

def apres_historique(state: State):
    return "brouillon" if state.get("want_ticket") else "final"

g = StateGraph(State)
for nom, fn in [("analyser", analyser), ("rechercher", rechercher), ("historique", historique),
                ("brouillon", brouillon), ("approbation", approbation), ("creer", creer), ("final", final)]:
    g.add_node(nom, fn)
g.add_edge(START, "analyser")
g.add_conditional_edges("analyser", apres_analyser, ["historique", "rechercher", "final"])
g.add_edge("rechercher", "final")
g.add_conditional_edges("historique", apres_historique, ["brouillon", "final"])
g.add_edge("brouillon", "approbation")
g.add_edge("approbation", "creer")
g.add_edge("creer", "final")
g.add_edge("final", END)

graph = g.compile(checkpointer=MemorySaver())

def demo():
    config = {"configurable": {"thread_id": "demo-1"}}
    q = input("Question : ")
    out = graph.invoke({"question": q, "user": "technicien1"}, config)
    if "__interrupt__" in out:
        draft = out["__interrupt__"][0].value["ticket"]
        print("\n--- BROUILLON DE TICKET ---")
        print("Équipement :", draft["equipment_id"])
        print("Titre      :", draft["title"])
        print("Description:", draft["description"])
        rep = input("\nApprouver ce ticket ? (oui/non) : ")
        out = graph.invoke(
            Command(resume={"approved": rep.strip().lower() == "oui", "user": "technicien1"}),
            config,
        )
    print("\n", out["final"])

if __name__ == "__main__":
    demo()