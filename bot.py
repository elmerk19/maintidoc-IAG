import asyncio
import functools
import logging
import os
import re
import time
from collections import defaultdict, deque

import requests
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters
#bot.py relie MaintiDoc à Telegram. Le bot ne contient aucune logique métier : il transmet les demandes à l'API FastAPI avec la clé d'API de l'utilisateur. L'API vérifie les permissions (accès aux équipements, approbation réservée à l'auteur). Un compte Telegram absent de TELEGRAM_USERS est refusé.

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

API_URL = os.getenv("API_URL", "http://localhost:8000")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# Association compte Telegram -> clé d'API (donc identité applicative) : "id:clé,id:clé"
UTILISATEURS = {}
for element in os.getenv("TELEGRAM_USERS", "").split(","):
    if ":" in element:
        identifiant, cle = element.split(":", 1)
        try:
            UTILISATEURS[int(identifiant.strip())] = cle.strip()
        except ValueError:
            pass

# Quota par utilisateur : 20 demandes par heure
LIMITE, FENETRE = 20, 3600
APPELS = defaultdict(deque)

def limite_atteinte(uid):
    maintenant = time.time()
    file = APPELS[uid]
    while file and maintenant - file[0] > FENETRE:
        file.popleft()
    if len(file) >= LIMITE:
        return True
    file.append(maintenant)
    return False

def nettoyer(texte):
    texte = texte.replace("**", "")
    texte = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", texte)
    texte = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texte)
    texte = re.sub(r"data/images/\S+\.png", "", texte)
    return texte.strip()

# Appels à l'API (bloquants : exécutés dans un thread)
def _post_json(route, payload, cle):
    r = requests.post(f"{API_URL}{route}", json=payload, headers={"X-API-Key": cle}, timeout=900)
    r.raise_for_status()
    return r.json()

def _post_photo(octets, cle):
    r = requests.post(
        f"{API_URL}/analyze", files={"file": ("photo.jpg", octets, "image/jpeg")},
        headers={"X-API-Key": cle}, timeout=900,
    )
    r.raise_for_status()
    return r.json()

async def repondre(update, texte):
    # Envoie un message, découpé si besoin (limite Telegram : 4096 caractères)
    texte = texte or "(réponse vide)"
    for debut in range(0, len(texte), 4000):
        await update.effective_message.reply_text(texte[debut:debut + 4000])

def message_erreur(e):
    if isinstance(e, requests.HTTPError):
        code = e.response.status_code
        if code == 401:
            return "⛔ Clé d'API refusée. Contactez l'administrateur."
        if code == 403:
            return "⛔ Action non autorisée pour votre compte."
        if code == 404:
            return "Aucune approbation en attente (demande expirée ou déjà traitée)."
        if code in (400, 413):
            return "⛔ Fichier refusé (format ou taille)."
    logging.error("Erreur API : %s", type(e).__name__)
    return "⚠️ Le service ne répond pas pour le moment. Réessayez plus tard."

def autorise(fonction):
    # Refuse les comptes inconnus et applique le quota
    @functools.wraps(fonction)
    async def enveloppe(update: Update, context: ContextTypes.DEFAULT_TYPE):
        uid = update.effective_user.id
        cle = UTILISATEURS.get(uid)
        if cle is None:
            logging.info("Accès refusé : compte Telegram %s", uid)
            await repondre(update, "⛔ Accès non autorisé. Communiquez votre identifiant Telegram à l'administrateur avec /start.")
            return
        if limite_atteinte(uid):
            await repondre(update, "⏳ Trop de demandes. Réessayez dans un moment.")
            return
        context.user_data["cle"] = cle
        await fonction(update, context)
    return enveloppe

AIDE = (
    "Commandes :\n"
    "/ask <question> : question documentaire (ou écrivez directement)\n"
    "/analyze : analyser une photo (envoyez simplement la photo)\n"
    "/history <équipement> : historique d'un équipement\n"
    "/tickets <équipement> : tickets ouverts\n"
    "/create_ticket <équipement> [détail] : préparer un ticket\n"
    "/approve : approuver le ticket proposé\n"
    "/cancel : annuler l'action en attente\n\n"
    "Équipements de démonstration : POMPE-01, MOTEUR-02.\n"
    "Aide documentaire : le bot ne pilote aucun équipement et ne remplace pas un technicien habilité."
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in UTILISATEURS:
        await repondre(update, "🔧 Bienvenue dans MaintiDoc.\n\n" + AIDE)
    else:
        await repondre(update, f"🔧 MaintiDoc\nVotre identifiant Telegram : {uid}\nCommuniquez-le à l'administrateur pour obtenir l'accès.")

@autorise
async def aide(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await repondre(update, AIDE)

async def afficher(update, context, data):
    # Affiche la réponse, les sources, les images et, si besoin, le brouillon de ticket
    texte = nettoyer(data.get("answer", ""))
    if data.get("pages"):
        texte += "\n\nSources : pages " + ", ".join(str(p) for p in data["pages"])
    await repondre(update, texte)
    for chemin in data.get("images", [])[:3]:
        if os.path.exists(chemin):
            with open(chemin, "rb") as f:
                await update.effective_message.reply_photo(f, caption=os.path.basename(chemin))
    if data.get("status") == "needs_approval":
        d = data["draft"]
        context.user_data["pending"] = {"thread_id": data["thread_id"]}
        clavier = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approuver", callback_data="approve"),
            InlineKeyboardButton("❌ Annuler", callback_data="cancel"),
        ]])
        await update.effective_message.reply_text(
            "📝 Brouillon de ticket (approbation requise)\n"
            f"Équipement : {d['equipment_id']}\nTitre : {d['title']}\n\n{d['description']}\n\n"
            "Le ticket ne sera créé qu'après votre approbation (/approve ou bouton).",
            reply_markup=clavier,
        )

async def demander(update, context, question):
    # Envoie une question au workflow de l'API
    if context.user_data.get("pending"):
        await repondre(update, "Une approbation est déjà en attente. Faites /approve ou /cancel d'abord.")
        return None
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        data = await asyncio.to_thread(_post_json, "/chat", {"question": question}, context.user_data["cle"])
    except Exception as e:
        await repondre(update, message_erreur(e))
        return None
    return data

@autorise
async def ask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = " ".join(context.args)
    if not question:
        await repondre(update, "Usage : /ask <votre question>")
        return
    data = await demander(update, context, question)
    if data:
        await afficher(update, context, data)

@autorise
async def texte_libre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = await demander(update, context, update.message.text)
    if data:
        await afficher(update, context, data)

@autorise
async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await repondre(update, "Usage : /history <équipement>, par exemple /history POMPE-01")
        return
    data = await demander(update, context, f"Quel est l'historique de {context.args[0]} ?")
    if data:
        await afficher(update, context, data)

@autorise
async def tickets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await repondre(update, "Usage : /tickets <équipement>, par exemple /tickets MOTEUR-02")
        return
    equipement = context.args[0]
    data = await demander(update, context, f"Quel est l'historique de {equipement} ?")
    if not data:
        return
    reponse = data.get("answer", "")
    if "**Tickets ouverts**" in reponse:
        await repondre(update, f"Tickets ouverts de {equipement} :" + nettoyer(reponse.split("**Tickets ouverts**", 1)[1]).join(["\n", ""]))
    elif "Précisez l'équipement" in reponse:
        await repondre(update, nettoyer(reponse))
    else:
        await repondre(update, f"Aucun ticket ouvert pour {equipement}.")

@autorise
async def create_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await repondre(update, "Usage : /create_ticket <équipement> [détail], par exemple /create_ticket POMPE-01 fuite constatée")
        return
    data = await demander(update, context, "Prépare un ticket pour " + " ".join(context.args))
    if data:
        await afficher(update, context, data)

async def decider(update, context, approuve):
    pending = context.user_data.get("pending")
    if not pending:
        await repondre(update, "Aucune action en attente.")
        return
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        data = await asyncio.to_thread(
            _post_json, "/approve", {"thread_id": pending["thread_id"], "approved": approuve}, context.user_data["cle"]
        )
    except Exception as e:
        context.user_data.pop("pending", None)
        await repondre(update, message_erreur(e))
        return
    context.user_data.pop("pending", None)
    await afficher(update, context, data)

@autorise
async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await decider(update, context, True)

@autorise
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await decider(update, context, False)

@autorise
async def bouton(update: Update, context: ContextTypes.DEFAULT_TYPE):
    requete = update.callback_query
    await requete.answer()
    await requete.edit_message_reply_markup(reply_markup=None)
    await decider(update, context, requete.data == "approve")

@autorise
async def analyze(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await repondre(update, "📷 Envoyez simplement une photo de l'équipement dans cette conversation.")

@autorise
async def photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        fichier = await update.message.photo[-1].get_file()
        octets = bytes(await fichier.download_as_bytearray())
        a = await asyncio.to_thread(_post_photo, octets, context.user_data["cle"])
    except Exception as e:
        await repondre(update, message_erreur(e))
        return
    verdicts = {"oui": "✅ C'est un moteur", "non": "❌ Ce n'est pas un moteur", "incertain": "⚠️ Impossible de confirmer"}
    lignes = [verdicts.get(a.get("est_un_moteur"), verdicts["incertain"])]
    if a.get("equipement") and a["equipement"].lower() != "inconnu":
        lignes.append(f"Équipement vu : {a['equipement']}")
    if a.get("description"):
        lignes.append(a["description"])
    if a.get("incertitudes"):
        lignes.append("Incertitudes : " + " ; ".join(a["incertitudes"]))
        lignes.append("Pouvez-vous envoyer une photo plus nette ou la plaque signalétique ?")
    pages = sorted({s["page"] for s in a.get("similaires", []) if s.get("page") is not None})
    if pages:
        lignes.append("Figures proches du manuel : pages " + ", ".join(str(p) for p in pages))
    lignes.append("Analyse indicative, à vérifier par un technicien habilité.")
    await repondre(update, "\n".join(lignes))

def main():
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN manquant : voir .env.example")
    if not UTILISATEURS:
        logging.warning("TELEGRAM_USERS est vide : tous les comptes seront refusés.")
    app = Application.builder().token(TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", aide))
    app.add_handler(CommandHandler("ask", ask))
    app.add_handler(CommandHandler("analyze", analyze))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(CommandHandler("tickets", tickets))
    app.add_handler(CommandHandler("create_ticket", create_ticket))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(bouton, pattern="^(approve|cancel)$"))
    app.add_handler(MessageHandler(filters.PHOTO, photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, texte_libre))
    logging.info("Bot MaintiDoc démarré")
    app.run_polling()

if __name__ == "__main__":
    main()