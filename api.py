import io
import os
import re
import uuid
from fastapi import FastAPI, HTTPException, Header, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from PIL import Image
from langgraph.types import Command
from agent import agent
from workflow import graph
from vision import analyser
#api.py expose MaintiDoc via FastAPI : /ask (agent RAG seul), /chat + /approve (workflow LangGraph avec validation humaine) et /analyze (analyse d'une photo). Les clés d'API ci-dessous sont fictives (démonstration) ; une vraie authentification est prévue à l'étape 4.

# Création de l'API
app = FastAPI(
    title="MaintiDoc API",
    description="API de question-réponse sur les documents de maintenance",
    version="2.1"
)

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Utilisateurs fictifs : clé d'API -> identité
API_KEYS = {"cle-tech1": "technicien1", "cle-tech2": "technicien2"}

# Conversation en attente d'approbation : thread_id -> utilisateur qui a fait la demande
PENDING = {}

# Photos envoyées : types acceptés et taille maximale
UPLOAD_DIR = "data/uploads"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
TAILLE_MAX = 8 * 1024 * 1024

def identifier(cle: Optional[str]) -> str:
    user = API_KEYS.get(cle or "")
    if user is None:
        raise HTTPException(status_code=401, detail="Clé d'API invalide")
    return user

# Modèles de données
class QuestionRequest(BaseModel):
    question: str
    history: List[List[str]] = []

class ChatRequest(BaseModel):
    question: str

class ApproveRequest(BaseModel):
    thread_id: str
    approved: bool


# Route principale
@app.get("/")
def home():
    return {
        "message": "MaintiDoc API fonctionne correctement !"
    }


# Route de vérification
@app.get("/health")
def health():
    return {
        "status": "OK",
        "service": "MaintiDoc"
    }


# Route pour poser une question à l'agent RAG seul
@app.post("/ask")
def ask_question(request: QuestionRequest):

    try:
        # Préparation de l'historique
        messages = [
            (role, text)
            for role, text in request.history
        ]

        # Ajout de la nouvelle question
        messages.append(("user", request.question))

        # Appel de l'agent IA
        result = agent.invoke({
            "messages": messages
        })

        # Récupération de la réponse
        answer = result["messages"][-1].content

        # Récupération des images et des pages trouvées par les outils
        images = []
        pages = set()

        for message in result["messages"]:

            if getattr(message, "type", "") == "tool":

                # Sous Windows, les chemins contiennent des "\" : on les remplace par des "/"
                contenu = str(message.content).replace("\\", "/")

                pages.update(int(p) for p in re.findall(r"Page (\d+)", contenu))

                found_images = re.findall(
                    r"data/images/[^\s\"']+?\.png",
                    contenu
                )

                for path in found_images:

                    if path not in images and os.path.exists(path):
                        images.append(path)

        # Réponse JSON
        return {
            "answer": answer,
            "pages": sorted(pages),
            "images": images
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la recherche : {str(e)}"
        )


def _reponse(thread_id, out):
    # Transforme le résultat du graphe en réponse JSON
    if "__interrupt__" in out:
        return {
            "thread_id": thread_id,
            "status": "needs_approval",
            "draft": out["__interrupt__"][0].value["ticket"],
            "answer": out.get("answer", "") or "Voici un brouillon de ticket à vérifier avant création.",
            "pages": out.get("pages", []),
            "images": out.get("images", []),
        }
    return {
        "thread_id": thread_id,
        "status": "done",
        "answer": out.get("final", ""),
        "pages": out.get("pages", []),
        "images": out.get("images", []),
        "result": out.get("result"),
    }


# Route du workflow complet (RAG + historique MCP + brouillon de ticket)
@app.post("/chat")
def chat(request: ChatRequest, x_api_key: Optional[str] = Header(default=None)):
    user = identifier(x_api_key)
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    try:
        out = graph.invoke({"question": request.question, "user": user}, config)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur du workflow : {str(e)}")
    if "__interrupt__" in out:
        PENDING[thread_id] = user
    return _reponse(thread_id, out)


# Route d'approbation : seul l'utilisateur qui a demandé le ticket peut le valider
@app.post("/approve")
def approve(request: ApproveRequest, x_api_key: Optional[str] = Header(default=None)):
    user = identifier(x_api_key)
    proprietaire = PENDING.get(request.thread_id)
    if proprietaire is None:
        raise HTTPException(status_code=404, detail="Aucune approbation en attente")
    if proprietaire != user:
        raise HTTPException(status_code=403, detail="Seul l'auteur de la demande peut approuver")
    config = {"configurable": {"thread_id": request.thread_id}}
    try:
        out = graph.invoke(
            Command(resume={"approved": request.approved, "user": user}), config
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur du workflow : {str(e)}")
    del PENDING[request.thread_id]
    return _reponse(request.thread_id, out)


# Route d'analyse d'une photo : le modèle de vision et CLIP donnent leur avis
@app.post("/analyze")
def analyze(file: UploadFile = File(...), x_api_key: Optional[str] = Header(default=None)):
    identifier(x_api_key)

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in EXTENSIONS:
        raise HTTPException(status_code=400, detail="Format non accepté (jpg, png ou webp)")

    contenu = file.file.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(status_code=413, detail="Image trop lourde (8 Mo maximum)")

    # Vérifie que le fichier est bien une image
    try:
        Image.open(io.BytesIO(contenu)).verify()
    except Exception:
        raise HTTPException(status_code=400, detail="Fichier image invalide")

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    chemin = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}{ext}")
    with open(chemin, "wb") as f:
        f.write(contenu)

    try:
        return analyser(chemin)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de l'analyse : {str(e)}")