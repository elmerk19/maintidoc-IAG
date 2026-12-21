# MaintiDoc : guide d'installation

## 1. Prérequis
- Python 3.11 ou plus (ajouté au PATH)
- Docker Desktop
- Ollama
- Environ 10 Go d'espace disque

## 2. Installation

```powershell
python -m venv venv
venv\Scripts\activate
pip install --default-timeout=300 -r requirements.txt
pip install --default-timeout=300 -r requirements-dev.txt

ollama pull qwen2.5:7b
ollama pull nomic-embed-text
ollama pull qwen2.5vl:3b
```

## 3. Base de données

```powershell
docker compose up -d db
```

La base écoute sur le port 5433. Si un ancien conteneur `pgvector` existe, supprimez-le d'abord : `docker rm -f pgvector`. Les données seront alors à réindexer.

## 4. Indexation (une seule fois)
1. Placer le PDF dans `data/maintenance.pdf`.
2. `python index.py` : texte et tableaux.
3. `python describe_images.py` : descriptions des pages (long sur CPU, résultats mis en cache).
4. `python clip_index.py` : images avec CLIP.

## 5. Lancement sans Docker
Dans deux terminaux :

```powershell
uvicorn api:app --reload
streamlit run app.py
```

Interface : http://localhost:8501. API : http://localhost:8000/docs.

## 6. Lancement avec Docker Compose

```powershell
docker compose --profile app up --build -d
```

La construction est longue la première fois (PyTorch version CPU). Arrêtez d'abord uvicorn et Streamlit s'ils tournent sur le PC. Ollama reste sur le PC. Si l'API ne joint pas Ollama, définissez la variable d'environnement Windows `OLLAMA_HOST=0.0.0.0`, puis redémarrez Ollama.

## 7. Bot Telegram
1. Créer le bot avec @BotFather (`/newbot`) et copier le jeton.
2. Copier `.env.example` en `.env`, puis renseigner `TELEGRAM_BOT_TOKEN` et `TELEGRAM_USERS` (`id_telegram:clé_api`).
3. Lancer : `python bot.py`, ou `docker compose --profile app --profile bot up -d`.
4. Écrire `/start` au bot. Un compte absent de `TELEGRAM_USERS` est refusé.

## 8. Tests et évaluation

```powershell
python -m pytest tests -v
python evaluate.py --rapide
python evaluate.py
```

## 9. Dépannage
| Problème | Solution |
|---|---|
| `python` introuvable | Réinstaller Python avec « Add to PATH » |
| Authentification refusée sur le port 5432 | Un PostgreSQL local occupe le port : utiliser 5433 |
| `No module named 'mcp.server.fastmcp'` | Installer `mcp<2` |
| Erreur 500 de l'API | Vérifier Ollama, Docker et le terminal d'uvicorn |
| Réponses très lentes | Normal sur CPU : 2 à 4 minutes par question |
| Pip : timeout | Ajouter `--default-timeout=300` |