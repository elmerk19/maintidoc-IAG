import re
from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent
from llama_index.core.vector_stores import MetadataFilters, MetadataFilter
#agent.py permet de créer un agent conversationnel qui utilise les outils de recherche pour répondre aux questions sur le document PDF de maintenance. 
#Il combine les fonctionnalités de recherche dans le texte, les tableaux et les descriptions d'images pour fournir des réponses précises et contextualisées.
from config import OLLAMA_URL
from rag import index
from clip_search import search_images

# keep_alive garde le modèle en mémoire ; num_predict limite la longueur de la réponse ; num_ctx donne de la place aux extraits
llm = ChatOllama(model="qwen2.5:7b", temperature=0, keep_alive="30m", num_predict=400, num_ctx=4096, base_url=OLLAMA_URL)

# Détecte les caractères chinois (Qwen en produit parfois quand le contexte est incomplet)
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")

# Mots trop courants pour servir à repérer le bon passage
STOP = {"quelle", "quels", "quel", "quelles", "dans", "pour", "avec", "comment", "quand",
        "sont", "faut", "cette", "leurs", "tous", "combien", "temps", "qu'est", "peut"}

def _extrait(texte, question, taille=900):
    # Garde la partie du passage la plus proche de la question, au lieu de couper le début
    if len(texte) <= taille:
        return texte
    mots = {m[:5] for m in re.findall(r"\w+", question.lower()) if len(m) >= 4 and m not in STOP}
    bas = texte.lower()
    meilleur, debut_max = -1, 0
    for debut in range(0, max(1, len(texte) - taille + 100), 100):
        fenetre = bas[debut:debut + taille]
        score = sum(fenetre.count(m) for m in mots)
        if score > meilleur:
            meilleur, debut_max = score, debut
    return texte[debut_max:debut_max + taille]

def _search(question, type_):
    filters = MetadataFilters(filters=[MetadataFilter(key="type", value=type_)])
    engine = index.as_retriever(similarity_top_k=3, filters=filters)
    nodes = engine.retrieve(question)
    return "\n\n".join(
        f"[Page {n.metadata.get('page')}] {_extrait(n.text, question)}" for n in nodes
    )

@tool
def chercher_texte(question: str) -> str:
    """Cherche dans le texte et les tableaux du manuel de maintenance."""
    return _search(question, "texte") + "\n\n" + _search(question, "tableau")

@tool
def chercher_figures(question: str) -> str:
    """Cherche dans les descriptions des figures et schémas du manuel."""
    return _search(question, "image")

@tool
def chercher_images(description: str) -> str:
    """Cherche des images du manuel proches d'une description. Écrire la description en anglais."""
    res = search_images(description, k=3)
    return "\n".join(f"Page {p} : {path}" for p, path in res)

SYSTEM = (
    "Tu es MaintiDoc, assistant pour techniciens de maintenance. "
    "Réponds TOUJOURS en français, jamais en chinois ni en anglais. "
    "Pour toute question technique, appelle TOUJOURS un outil de recherche avant de répondre : "
    "chercher_texte pour les définitions, procédures et valeurs, "
    "chercher_figures pour les schémas, chercher_images pour montrer une image. "
    "Réponds uniquement à partir des résultats des outils et cite les pages sources. "
    "N'utilise pas tes connaissances générales. "
    "N'écris jamais de chemin de fichier ni de lien : les images sont affichées par l'interface. "
    "Si l'information est absente des résultats, dis-le sans rien inventer."
)

agent = create_react_agent(llm, [chercher_texte, chercher_figures, chercher_images], prompt=SYSTEM)

def _extraire(messages):
    # Pages et images trouvées par les outils
    pages, images = set(), []
    for m in messages:
        if getattr(m, "type", "") == "tool":
            contenu = str(m.content).replace("\\", "/")
            pages.update(int(p) for p in re.findall(r"Page (\d+)", contenu))
            for path in re.findall(r"data/images/[^\s\"']+?\.png", contenu):
                if path not in images:
                    images.append(path)
    return sorted(pages), images

def _reponse_depuis_extraits(question):
    # Répond en français uniquement à partir des extraits du manuel
    contexte = _search(question, "texte") + "\n\n" + _search(question, "tableau")
    pages = sorted({int(p) for p in re.findall(r"\[Page (\d+)\]", contexte)})
    invite = (
        "Réponds uniquement en français, sans aucun caractère chinois. "
        "Utilise seulement les extraits du manuel ci-dessous, sans tes connaissances générales. "
        "Cite les pages. Si la réponse n'est pas dans les extraits, dis-le clairement.\n\n"
        f"Extraits :\n{contexte}\n\nQuestion : {question}"
    )
    return llm.invoke(invite).content, pages

def repondre(question):
    # Interroge l'agent. S'il oublie le manuel ou répond dans une autre langue, on refait la réponse à partir des extraits.
    res = agent.invoke({"messages": [("user", question)]})
    pages, images = _extraire(res["messages"])
    answer = res["messages"][-1].content
    if (not pages and not images) or CJK.search(answer):
        answer, pages_extraits = _reponse_depuis_extraits(question)
        pages = pages or pages_extraits
        if CJK.search(answer):
            # Dernier recours : message clair plutôt qu'une réponse dans une autre langue
            answer = "Je n'ai pas pu formuler une réponse fiable en français. Reformulez la question ou consultez les pages indiquées."
    return {"answer": answer, "pages": pages, "images": images}

if __name__ == "__main__":
    history = []
    while True:
        q = input("Question (vide pour quitter) : ")
        if not q:
            break
        history.append(("user", q))
        result = agent.invoke({"messages": history})
        answer = result["messages"][-1].content
        history.append(("assistant", answer))
        print("\n", answer, "\n")