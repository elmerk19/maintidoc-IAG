# 🔧 MaintiDoc : assistant documentaire multimodal et agentique pour la maintenance

MaintiDoc aide les techniciens de maintenance. Il répond à des questions techniques à partir d'un manuel PDF (texte, tableaux, schémas), cite les pages sources, analyse des photos, consulte un historique d'interventions via MCP et prépare des tickets de maintenance. **Un ticket n'est créé qu'après une approbation humaine explicite.**

Projet réalisé à l'EMSI Casablanca (4IADA), cours d'IA générative multimodale et agentique.

> MaintiDoc est une aide documentaire. Il ne pilote aucun équipement, ne garantit aucun diagnostic et ne remplace ni les procédures de sécurité ni un technicien habilité. Les utilisateurs, l'historique et les tickets sont fictifs.

## Avancement

| Étape | Contenu | État |
|---|---|---|
| 1. Socle documentaire et RAG | Extraction, indexation PGVector, RAG, API FastAPI, interface Streamlit | Terminée |
| 2. Multimodalité et fine-tuning | Analyse de photos (VLM + CLIP) faite ; fusion, reranking et reranker adapté **reportés** | Partielle |
| 3. Agentique et MCP | Workflow LangGraph, serveur et client MCP, validation humaine | Terminée |
| 4. Bot, sécurité, déploiement | Bot Telegram, tests automatisés, Docker Compose, évaluation, documentation | Terminée, évaluation complète à finaliser |

## Fonctionnalités
- Questions en français sur le manuel, avec les pages sources
- Recherche dans le texte, les tableaux et les descriptions de figures
- Recherche d'images avec CLIP et affichage dans le chat
- Analyse d'une photo : verdict « moteur / pas un moteur / impossible de confirmer », incertitudes et figures proches du manuel (sortie validée avec Pydantic)
- Historique des interventions et tickets ouverts via un serveur MCP
- Brouillon de ticket, puis approbation ou annulation par l'utilisateur
- Interface web Streamlit et bot Telegram, avec identités et contrôle d'accès
- Tests automatisés (sécurité, approbation, injection de prompt) et script d'évaluation

## Architecture

```text
Streamlit / Telegram --> FastAPI --> Workflow LangGraph
                                       |-- Agent RAG (LangChain) --> PGVector (texte, tableaux, figures, CLIP)
                                       |-- Client MCP --> Serveur MCP (historique, tickets)
                                       |-- Approbation humaine (interruption du graphe)
Photo --> /analyze --> modèle de vision (qwen2.5vl:3b) + CLIP + validation Pydantic
```

## Technologies

| Rôle | Outil |
|---|---|
| Extraction | PyMuPDF |
| Indexation | LlamaIndex |
| Base vectorielle | PostgreSQL + PGVector (Docker) |
| Embeddings texte | nomic-embed-text (Ollama) |
| LLM | qwen2.5:7b (Ollama) |
| Vision | qwen2.5vl:3b (Ollama) |
| Recherche d'images | CLIP ViT-B/32 |
| Agent et workflow | LangChain, LangGraph |
| Outils de maintenance | MCP (serveur de démonstration) |
| API | FastAPI |
| Interfaces | Streamlit, bot Telegram |
| Tests | pytest |
| Déploiement | Docker Compose |

## Installation rapide

```powershell
python -m venv venv
venv\Scripts\activate
pip install --default-timeout=300 -r requirements.txt

ollama pull qwen2.5:7b
ollama pull nomic-embed-text
ollama pull qwen2.5vl:3b

docker compose up -d db
```

Le guide complet est dans [`docs/guide_installation.md`](docs/guide_installation.md).

## Utilisation

1. Placer le PDF dans `data/maintenance.pdf`.
2. Indexer (une seule fois) :
   ```powershell
   python index.py
   python describe_images.py
   python clip_index.py
   ```
3. Lancer l'API et l'interface, dans deux terminaux :
   ```powershell
   uvicorn api:app --reload
   streamlit run app.py
   ```
4. Ouvrir http://localhost:8501.
5. Bot Telegram (optionnel) : copier `.env.example` en `.env`, renseigner le jeton et les utilisateurs, puis `python bot.py`.

Les réponses prennent 2 à 4 minutes sur un processeur sans carte graphique.

## Exemples
- « Qu'est-ce que le MTBF ? »
- « Quelle teneur maximale en eau admet-on dans l'huile moteur ? »
- « Que montre la figure 22 ? »
- « Montre-moi l'image d'une pompe à combustible »
- « Quel est l'historique de POMPE-01 ? »
- « Prépare un ticket pour POMPE-01 », puis **Approuver** ou **Annuler**

## Commandes Telegram

| Commande | Fonction |
|---|---|
| /start | Initialise la session |
| /ask | Question documentaire |
| /analyze | Analyse d'une photo (envoyer la photo) |
| /history | Historique d'un équipement |
| /tickets | Tickets ouverts |
| /create_ticket | Préparer un ticket |
| /approve | Approuver le contenu exact |
| /cancel | Annuler l'action en attente |

## Sécurité
- Clé d'API par utilisateur ; comptes Telegram associés à une identité applicative, comptes inconnus refusés
- Jeton d'approbation signé (HMAC), lié à l'utilisateur et au contenu exact du ticket
- Contrôle des autorisations côté serveur MCP à chaque appel
- Approbation réservée à l'auteur de la demande ; rejeu refusé
- Clé d'idempotence contre les doublons
- Le modèle de langage n'a aucun outil de création de ticket
- Textes de documents et résultats d'outils traités comme des données
- Photos limitées en format (jpg, png, webp) et en taille (8 Mo)
- Quota de 20 demandes par heure et par utilisateur sur Telegram ; 3 appels MCP maximum par demande
- Secrets dans `.env`, exclu de Git

## Tests et évaluation

```powershell
python -m pytest tests -v
python evaluate.py --rapide
python evaluate.py
```

La dernière exécution de `pytest` a réussi 46 tests en 6,5 secondes. L'évaluation écrit `docs/rapport_evaluation.md`. Ces résultats sont des observations, pas des garanties.

## Docker Compose

```powershell
docker compose up -d db                          # base seule
docker compose --profile app up --build -d       # API + interface
docker compose --profile app --profile bot up --build -d   # avec le bot
```

Ollama reste sur le PC.

## Structure du projet

```text
projet_academique/
├── data/                  # PDF, images extraites, descriptions, tickets (non versionnés)
├── docs/                  # note de cadrage, étape 3, guides, rapports, captures
├── tests/                 # tests automatisés (MCP, workflow, API)
├── .streamlit/config.toml # thème de l'interface
├── extract.py             # extraction texte, tableaux, images
├── index.py               # indexation du texte et des tableaux
├── describe_images.py     # descriptions des figures par le modèle de vision
├── clip_index.py          # indexation CLIP
├── clip_search.py         # recherche d'images
├── config.py              # réglages de connexion
├── rag.py                 # pipeline RAG simple
├── agent.py               # agent LangChain et outils de recherche
├── workflow.py            # graphe LangGraph
├── mcp_server.py          # serveur MCP de démonstration
├── approval.py            # jeton d'approbation
├── vision.py              # analyse des photos
├── api.py                 # API FastAPI
├── app.py                 # interface Streamlit
├── bot.py                 # bot Telegram
├── evaluate.py            # évaluation
├── test_rag.py            # tests documentaires de l'étape 1
├── Dockerfile, docker-compose.yml, .env.example
└── requirements.txt, requirements-dev.txt
```

## Documentation
- [Guide d'installation](docs/guide_installation.md)
- [Documentation utilisateur et technique](docs/documentation.md)
- [Note de cadrage](docs/note_cadrage.md)
- [Étape 3 : orchestration agentique et MCP](docs/etape3.md)
- [Rapport de tests documentaires](docs/rapport_tests.md)
- [Rapport d'évaluation](docs/rapport_evaluation.md) (généré par `evaluate.py`)

## Limites connues
- Un seul document (17 pages) et deux équipements fictifs ; pas de gestion des groupes d'accès par document.
- Clés d'API et mot de passe de la base : valeurs de démonstration, à remplacer avant tout usage réel.
- Étape 2 non terminée : pas de fusion des résultats, de reranking ni de reranker adapté, et pas de comparaison avec une version texte seul.
- Jeu d'évaluation plus petit que les 150 scénarios prévus ; plusieurs contrôles sont des heuristiques.
- Budgets non appliqués : 6 appels de modèle et 60 secondes par demande.
- Les modèles sont petits (7 et 3 milliards de paramètres) et peuvent se tromper ; une ressemblance visuelle ne confirme pas un diagnostic.
- Les demandes d'approbation en attente sont gardées en mémoire (perdues au redémarrage de l'API).

## Source du document
« Maintenance des machines et des moteurs », G. Duchemin, Techniques de l'Ingénieur (BM 4 188). Document utilisé à titre pédagogique, non redistribué dans ce dépôt.

## Auteur
KIMATH Elmer, Etudiant à l'EMSI Casablanca, 5IADA