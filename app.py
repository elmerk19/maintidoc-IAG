import os, re
import requests
import streamlit as st
#app.py permet de créer une interface web pour interagir avec le modèle de question-réponse basé sur le document PDF indexé. Il utilise Streamlit pour l'interface utilisateur et permet aux utilisateurs de poser des questions sur le contenu du PDF.

API_URL = "http://localhost:8000"

def nettoyer(texte):
    # Supprime les liens et les chemins d'images écrits par le modèle
    texte = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", texte)        # images markdown
    texte = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texte)    # liens : on garde le texte
    texte = re.sub(r"data/images/\S+\.png", "", texte)        # chemins bruts
    return texte.strip()

def afficher_images(images):
    # Affiche les images directement dans le chat, jusqu'à 3 par ligne
    if not images:
        return
    cols = st.columns(min(len(images), 3))
    for i, path in enumerate(images):
        m = re.search(r"page(\d+)", path)
        legende = f"Page {m.group(1)}" if m else "Image"
        with cols[i % len(cols)]:
            st.image(path, caption=legende, use_container_width=True)

st.set_page_config(page_title="MaintiDoc", page_icon="🔧")
st.title("🔧 MaintiDoc")
st.caption("Assistant de maintenance : posez une question sur le document.")

# Chargement du PDF
os.makedirs("data", exist_ok=True)
uploaded = st.sidebar.file_uploader("Charger un PDF", type="pdf")
if uploaded:
    with open("data/maintenance.pdf", "wb") as f:
        f.write(uploaded.getbuffer())
    st.sidebar.success("PDF enregistré. Relancez index.py et describe_images.py pour l'indexer.")

# Historique de la conversation
if "history" not in st.session_state:
    st.session_state.history = []   # liste de (role, texte, pages, images)

for role, text, pages, images in st.session_state.history:
    with st.chat_message(role):
        st.write(text)
        if pages:
            st.caption("Pages sources : " + ", ".join(str(p) for p in pages))
        afficher_images(images)

# Question
question = st.chat_input("Votre question")

if question:
    with st.chat_message("user"):
        st.write(question)

    # Contexte envoyé à l'API
    history = [[r, t] for r, t, _, _ in st.session_state.history]

    try:
        with st.spinner("Recherche en cours..."):
            r = requests.post(
                f"{API_URL}/ask",
                json={"question": question, "history": history},
                timeout=300,
            )
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        st.error(f"Erreur : l'API ne répond pas. Vérifiez qu'uvicorn tourne. ({e})")
        st.stop()

    answer = nettoyer(data["answer"])
    pages, images = data["pages"], data["images"]

    with st.chat_message("assistant"):
        st.write(answer)
        if pages:
            st.caption("Pages sources : " + ", ".join(str(p) for p in pages))
        afficher_images(images)

    st.session_state.history.append(("user", question, [], []))
    st.session_state.history.append(("assistant", answer, pages, images))