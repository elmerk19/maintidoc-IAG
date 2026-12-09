import os
import re
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List
from agent import agent

# Création de l'API
app = FastAPI(
    title="MaintiDoc API",
    description="API de question-réponse sur les documents de maintenance",
    version="1.0"
)

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Modèle de données
class QuestionRequest(BaseModel):
    question: str
    history: List[List[str]] = []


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


# Route pour poser une question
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

                # Pages sources
                pages.update(int(p) for p in re.findall(r"Page (\d+)", contenu))

                # Images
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