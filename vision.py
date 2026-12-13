import json, os
from typing import List, Literal
import ollama
import torch
from PIL import Image
from pydantic import BaseModel
from llama_index.core.vector_stores import VectorStoreQuery
from clip_search import model, processor, store, to_tensor
#vision.py analyse une photo envoyée par l'utilisateur : le modèle de vision (qwen2.5vl) décrit l'image et dit si c'est un moteur, CLIP donne un second avis et retrouve les figures du manuel les plus proches. Résultat indicatif, à confirmer par un technicien.

VLM = "qwen2.5vl:3b"

PROMPT = (
    "Tu aides un technicien de maintenance. Analyse cette photo. "
    "Réponds uniquement en JSON avec ces clés : "
    "est_un_moteur (\"oui\", \"non\" ou \"incertain\"), "
    "equipement (type d'équipement visible, ou \"inconnu\"), "
    "description (2 phrases en français), "
    "elements_visibles (liste des composants que tu vois vraiment), "
    "incertitudes (liste de ce qui est flou ou impossible à confirmer). "
    "Ne devine pas : si l'image est floue ou ne montre pas de machine, "
    "réponds \"incertain\" ou \"non\"."
)

# Étiquettes pour le second avis de CLIP : (texte anglais, nom français)
LABELS = [
    ("a diesel engine", "moteur diesel"),
    ("an electric motor", "moteur électrique"),
    ("a pump", "pompe"),
    ("a control panel with warning lights", "panneau de commande"),
    ("a gearbox or gears", "engrenages / réducteur"),
    ("a pipe or a valve", "tuyauterie / vanne"),
    ("a person or a face", "personne"),
    ("a landscape, an animal or food", "image sans rapport (paysage, animal, nourriture)"),
    ("an ordinary everyday object", "objet ordinaire"),
]

# Sortie structurée validée avec Pydantic
class AnalyseImage(BaseModel):
    est_un_moteur: Literal["oui", "non", "incertain"] = "incertain"
    equipement: str = ""
    description: str = ""
    elements_visibles: List[str] = []
    incertitudes: List[str] = []

def _reduire(path, taille=768):
    # Réduit l'image pour accélérer le modèle de vision sur CPU
    img = Image.open(path).convert("RGB")
    img.thumbnail((taille, taille))
    petit = path + ".small.jpg"
    img.save(petit, quality=88)
    return petit

def _decrire(path):
    petit = _reduire(path)
    r = ollama.chat(
        model=VLM,
        messages=[{"role": "user", "content": PROMPT, "images": [petit]}],
        format="json",
        options={"num_predict": 350, "temperature": 0},
    )
    brut = r["message"]["content"]
    try:
        data = json.loads(brut)
        data["est_un_moteur"] = str(data.get("est_un_moteur", "incertain")).lower()
        if data["est_un_moteur"] not in ("oui", "non", "incertain"):
            data["est_un_moteur"] = "incertain"
        return AnalyseImage.model_validate(data)
    except Exception:
        # Réponse illisible : on garde le texte brut et on déclare l'incertitude
        return AnalyseImage(
            est_un_moteur="incertain",
            description=brut[:400],
            incertitudes=["La réponse du modèle n'a pas pu être lue correctement."],
        )

def _clip(path):
    # Second avis de CLIP et figures proches du manuel
    img = Image.open(path).convert("RGB")
    with torch.no_grad():
        emb = to_tensor(model.get_image_features(**processor(images=img, return_tensors="pt")), model.visual_projection)
        emb = emb / emb.norm(dim=-1, keepdim=True)
        textes = processor(text=[f"a photo of {en}" for en, _ in LABELS], return_tensors="pt", padding=True)
        txt = to_tensor(model.get_text_features(**textes), model.text_projection)
        txt = txt / txt.norm(dim=-1, keepdim=True)
    scores = (emb @ txt.T)[0]
    ordre = scores.argsort(descending=True).tolist()
    classement = [LABELS[i][1] for i in ordre[:3]]

    res = store.query(VectorStoreQuery(query_embedding=emb[0].tolist(), similarity_top_k=4))
    similaires, vus = [], set()
    for n in res.nodes:
        chemin = str(n.metadata.get("image_path", "")).replace("\\", "/")
        if chemin and chemin not in vus and os.path.exists(chemin):
            vus.add(chemin)
            similaires.append({"page": n.metadata.get("page"), "image": chemin})
    return classement, similaires

def analyser(path):
    vlm = _decrire(path)
    classement, similaires = _clip(path)
    resultat = vlm.model_dump()
    resultat["clip_classement"] = classement
    resultat["similaires"] = similaires
    return resultat