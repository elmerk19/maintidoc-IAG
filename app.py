import os, re, html
import requests
import streamlit as st
#app.py permet de créer une interface web pour interagir avec le modèle de question-réponse basé sur le document PDF indexé. Il utilise Streamlit pour l'interface utilisateur et permet aux utilisateurs de poser des questions sur le contenu du PDF.

API_URL = "http://localhost:8000"

# Utilisateurs fictifs (démonstration) : nom -> clé d'API
USERS = {"technicien1": "cle-tech1", "technicien2": "cle-tech2"}

# Questions d'exemple affichées à l'accueil
EXEMPLES = [
    "Qu'est-ce que le MTBF ?",
    "Quel est l'historique de POMPE-01 ?",
    "Prépare un ticket pour POMPE-01",
    "Montre-moi l'image d'une pompe à combustible",
]

st.set_page_config(page_title="MaintiDoc", page_icon="🔧", layout="centered")

# Style de l'application
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

#MainMenu, footer, .stDeployButton { display: none; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2rem; max-width: 820px; }

/* Bannière */
.hero {
    background: linear-gradient(135deg, #1E293B 0%, #0F172A 55%, #7C2D12 140%);
    border: 1px solid #334155; border-radius: 18px;
    padding: 22px 26px; margin-bottom: 18px;
}
.hero h1 { margin: 0; font-size: 1.8rem; color: #F8FAFC; }
.hero p { margin: 6px 0 0; color: #94A3B8; font-size: .95rem; }

/* Pastilles */
.badge {
    display: inline-block; padding: 2px 10px; border-radius: 999px;
    font-size: .75rem; font-weight: 600;
    background: rgba(249,115,22,.15); color: #FDBA74;
    border: 1px solid rgba(249,115,22,.35);
}
.ok { color: #4ADE80; font-weight: 600; }
.ko { color: #F87171; font-weight: 600; }

/* Verdict de l'analyse d'image */
.verdict {
    display: inline-block; padding: 6px 14px; border-radius: 12px;
    font-weight: 700; font-size: 1rem; margin: 4px 0 8px;
}
.verdict-oui { background: rgba(74,222,128,.15); color: #4ADE80; border: 1px solid rgba(74,222,128,.4); }
.verdict-non { background: rgba(248,113,113,.15); color: #F87171; border: 1px solid rgba(248,113,113,.4); }
.verdict-incertain { background: rgba(250,204,21,.15); color: #FACC15; border: 1px solid rgba(250,204,21,.4); }

/* Messages du chat */
[data-testid="stChatMessage"] {
    background: #1E293B; border: 1px solid #334155;
    border-radius: 16px; padding: 14px 16px; margin-bottom: 10px;
    animation: apparition .35s ease;
}
@keyframes apparition {
    from { opacity: 0; transform: translateY(6px); }
    to { opacity: 1; transform: none; }
}

/* Boutons */
.stButton > button {
    border-radius: 12px; border: 1px solid #334155;
    background: #1E293B; color: #E2E8F0; font-weight: 500;
    transition: all .15s ease;
}
.stButton > button:hover {
    border-color: #F97316; color: #FDBA74; transform: translateY(-1px);
}

/* Images */
[data-testid="stImage"] img { border-radius: 12px; border: 1px solid #334155; }

/* Barre latérale */
[data-testid="stSidebar"] { background: #0B1220; border-right: 1px solid #1E293B; }

/* Carte du ticket */
.ticket {
    background: linear-gradient(180deg, #1E293B, #172033);
    border: 1px solid #F97316; border-radius: 16px;
    padding: 16px 18px; margin: 4px 0 10px;
}
.ticket h4 { margin: 10px 0 4px; color: #F8FAFC; }
.ticket .meta { color: #94A3B8; margin: 0 0 8px; font-size: .9rem; }
.ticket .desc {
    background: #0F172A; border-radius: 10px; padding: 10px 12px;
    color: #CBD5E1; font-size: .88rem; line-height: 1.5;
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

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

def afficher_pages(pages):
    # Affiche les pages sources sous forme de pastilles
    if pages:
        pastilles = " ".join(f'<span class="badge">Page {p}</span>' for p in pages)
        st.markdown(f"Sources : {pastilles}", unsafe_allow_html=True)

def appeler(route, payload, user):
    r = requests.post(
        f"{API_URL}{route}", json=payload,
        headers={"X-API-Key": USERS[user]}, timeout=900,
    )
    r.raise_for_status()
    return r.json()

def envoyer_photo(fichier, user):
    # Envoie la photo à l'API pour analyse
    r = requests.post(
        f"{API_URL}/analyze",
        files={"file": (fichier.name, fichier.getvalue(), fichier.type or "image/jpeg")},
        headers={"X-API-Key": USERS[user]}, timeout=900,
    )
    r.raise_for_status()
    return r.json()

def api_disponible():
    try:
        return requests.get(f"{API_URL}/health", timeout=2).ok
    except Exception:
        return False

def afficher_analyse(a):
    # Affiche le résultat de l'analyse d'une photo
    verdicts = {
        "oui": ("✅ C'est un moteur", "verdict-oui"),
        "non": ("❌ Ce n'est pas un moteur", "verdict-non"),
        "incertain": ("⚠️ Impossible de confirmer", "verdict-incertain"),
    }
    texte, classe = verdicts.get(a["est_un_moteur"], verdicts["incertain"])
    st.markdown(f'<span class="verdict {classe}">{texte}</span>', unsafe_allow_html=True)
    if a.get("equipement") and a["equipement"].lower() != "inconnu":
        st.write(f"**Équipement vu :** {a['equipement']}")
    if a.get("description"):
        st.write(a["description"])
    if a.get("elements_visibles"):
        st.write("**Éléments visibles :** " + ", ".join(a["elements_visibles"]))
    if a.get("incertitudes"):
        st.write("**Incertitudes :** " + " ; ".join(a["incertitudes"]))
    if a.get("clip_classement"):
        st.caption("Second avis de CLIP (indicatif) : " + " > ".join(a["clip_classement"]))
    if a.get("similaires"):
        st.markdown("**Figures du manuel les plus proches**")
        afficher_images([s["image"] for s in a["similaires"]])
    st.caption("Analyse indicative : une ressemblance visuelle ne confirme pas un diagnostic. À vérifier par un technicien habilité.")

# États de la session
if "history" not in st.session_state:
    st.session_state.history = []   # liste de (role, texte, pages, images)
if "pending" not in st.session_state:
    st.session_state.pending = None  # brouillon en attente d'approbation
if "analyse" not in st.session_state:
    st.session_state.analyse = None  # résultat de l'analyse d'une photo

# Barre latérale : identité (fictive), état de l'API et chargement du PDF
st.sidebar.markdown("### 🔧 MaintiDoc")
user = st.sidebar.selectbox("Utilisateur", list(USERS))
if api_disponible():
    st.sidebar.markdown('<span class="ok">● API connectée</span>', unsafe_allow_html=True)
else:
    st.sidebar.markdown('<span class="ko">● API non disponible</span>', unsafe_allow_html=True)

os.makedirs("data", exist_ok=True)
uploaded = st.sidebar.file_uploader("Charger un PDF", type="pdf")
if uploaded:
    with open("data/maintenance.pdf", "wb") as f:
        f.write(uploaded.getbuffer())
    st.sidebar.success("PDF enregistré. Relancez index.py et describe_images.py pour l'indexer.")

if st.sidebar.button("🗑️ Nouvelle conversation"):
    st.session_state.history = []
    st.session_state.pending = None
    st.session_state.analyse = None
    st.rerun()

st.sidebar.caption("Aide documentaire : ne pilote aucun équipement et ne remplace pas un technicien habilité.")

# Bannière
st.markdown(
    """
    <div class="hero">
        <h1>🔧 MaintiDoc</h1>
        <p>Assistant de maintenance : réponses sourcées, analyse de photos, historique des équipements et tickets validés par un humain.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Zone d'analyse d'une photo
ouvert = st.session_state.analyse is not None or not st.session_state.history
with st.expander("📷 Analyser une photo", expanded=ouvert):
    photo = st.file_uploader("Déposez une photo (jpg, png ou webp)", type=["jpg", "jpeg", "png", "webp"], key="photo")
    if photo:
        st.image(photo, caption="Photo à analyser", width=320)
        if st.button("🔍 Analyser la photo"):
            try:
                with st.spinner("Analyse en cours (1 à 3 minutes sur CPU)..."):
                    st.session_state.analyse = envoyer_photo(photo, user)
            except Exception as e:
                st.error(f"Erreur pendant l'analyse : {e}")
    if st.session_state.analyse:
        afficher_analyse(st.session_state.analyse)

pending = st.session_state.pending
queued = st.session_state.pop("queued", None)   # question choisie parmi les exemples

# Question (la barre de saisie reste en bas de la page)
saisie = st.chat_input("Posez votre question...", disabled=pending is not None)
question = saisie or queued

AVATARS = {"user": "🧑‍🔧", "assistant": "🔧"}

for role, text, pages, images in st.session_state.history:
    with st.chat_message(role, avatar=AVATARS[role]):
        st.write(text)
        afficher_pages(pages)
        afficher_images(images)

def ajouter_reponse(data):
    answer = nettoyer(data["answer"])
    pages, images = data.get("pages", []), data.get("images", [])
    st.session_state.history.append(("assistant", answer, pages, images))
    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        st.write(answer)
        afficher_pages(pages)
        afficher_images(images)

# Écran d'accueil : questions d'exemple
if not st.session_state.history and not pending and not question:
    st.markdown("##### Essayez une de ces questions")
    cols = st.columns(2)
    for i, ex in enumerate(EXEMPLES):
        if cols[i % 2].button(ex, key=f"ex{i}", use_container_width=True):
            st.session_state.queued = ex
            st.rerun()

# Brouillon de ticket en attente : l'utilisateur doit approuver le contenu exact
if pending:
    d = pending["draft"]
    description = html.escape(d["description"]).replace("\n", "<br>")
    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        st.markdown(
            '<div class="ticket">'
            '<span class="badge">Brouillon de ticket : approbation requise</span>'
            f'<h4>{html.escape(d["title"])}</h4>'
            f'<p class="meta">Équipement : <b>{html.escape(d["equipment_id"])}</b></p>'
            f'<div class="desc">{description}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        ok = c1.button("✅ Approuver", use_container_width=True)
        non = c2.button("❌ Annuler", use_container_width=True)
    if ok or non:
        try:
            with st.spinner("Traitement..."):
                data = appeler("/approve", {"thread_id": pending["thread_id"], "approved": ok}, pending["user"])
        except Exception as e:
            st.error(f"Erreur : {e}")
            st.stop()
        st.session_state.pending = None
        ajouter_reponse(data)
        st.rerun()

# Traitement de la question
if question:
    with st.chat_message("user", avatar=AVATARS["user"]):
        st.write(question)
    st.session_state.history.append(("user", question, [], []))

    try:
        with st.spinner("MaintiDoc analyse le manuel..."):
            data = appeler("/chat", {"question": question}, user)
    except Exception as e:
        st.error(f"Erreur : l'API ne répond pas. Vérifiez qu'uvicorn tourne. ({e})")
        st.stop()

    ajouter_reponse(data)
    if data["status"] == "needs_approval":
        st.session_state.pending = {"thread_id": data["thread_id"], "draft": data["draft"], "user": user}
        st.rerun()