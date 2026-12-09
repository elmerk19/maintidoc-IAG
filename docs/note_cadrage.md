# MaintiDoc : note de cadrage et architecture (V1)

## 1. Résumé
MaintiDoc est un assistant pour techniciens de maintenance. Il répond à des questions techniques à partir de manuels PDF (texte, tableaux, schémas), avec des références vérifiables (pages sources).

Il constitue une aide documentaire. Il ne pilote aucun équipement, ne garantit aucun diagnostic et ne remplace ni les procédures de sécurité ni un technicien habilité.

## 2. Périmètre de la V1

| Élément | Périmètre actuel |
|---|---|
| Utilisateurs | Techniciens et responsables de maintenance |
| Corpus | 1 manuel : « Maintenance des machines et des moteurs » (BM 4 188, 17 pages) |
| Entrées | Questions en français ; PDF |
| Sorties | Réponses en français avec pages sources et images associées |
| Hors périmètre V1 | Photographies en entrée, outil MCP, tickets, gestion des droits d'accès |
| Hors périmètre général | Pilotage de machines, diagnostic garanti, interventions autonomes |

Écart assumé : la feuille de route prévoit 30 à 50 documents. La V1 valide le pipeline sur un seul document. L'extension du corpus se fera ensuite.

## 3. Architecture

```text
PDF
 |
extract.py (PyMuPDF) : texte, tableaux, images, pages rendues
 |
 +-- Texte et tableaux --> nomic-embed-text --> PGVector (table maintenance)
 +-- Pages --> qwen2.5vl:3b (descriptions) --> nomic-embed-text --> PGVector
 +-- Images --> CLIP --> PGVector (table clip_images)

Streamlit --> FastAPI --> Agent LangChain/LangGraph (qwen2.5:7b)
                               |-- chercher_texte
                               |-- chercher_figures
                               |-- chercher_images (CLIP)
```

## 4. Choix techniques

| Composant | Choix | Remarque |
|---|---|---|
| Extraction | PyMuPDF | Pas d'OCR : le PDF est natif |
| Découpage | LlamaIndex, passages de 512 tokens | Métadonnées : page, type, chemin de l'image |
| Embeddings texte | nomic-embed-text (768) | Open source, via Ollama |
| Base vectorielle | PostgreSQL + PGVector (Docker, port 5433) | Imposé par la Partie I |
| LLM | qwen2.5:7b via Ollama | Open source, exécuté en local |
| Vision | qwen2.5vl:3b via Ollama | Version 3B, choisie pour les ressources limitées |
| Recherche d'images | CLIP ViT-B/32 (512) | Surtout anglais |
| Orchestration | LangChain + LangGraph (agent ReAct) | Mémoire de la conversation |
| API | FastAPI | Route POST /ask |
| Interface | Streamlit | Appelle l'API |

## 5. Références et fiabilité
- Chaque passage garde sa page. Les pages sources sont renvoyées avec la réponse.
- L'agent répond uniquement à partir des résultats de ses outils et dit quand l'information est absente.
- Les figures sont retrouvées par leur description et par CLIP.

## 6. Risques et limites connues

| Risque | Mesure ou état |
|---|---|
| Descriptions d'images erronées (petit modèle 3B) | Pages sources et images affichées pour vérification |
| CLIP peu adapté aux schémas techniques et au français | Requêtes d'images en anglais ; encodeur multilingue prévu plus tard |
| Réponse fausse du LLM | Réponse limitée au contexte ; vérification manuelle des citations |
| Documents non fiables ou injection de prompt | Non traité en V1 (étape 4) |
| Accès aux documents par utilisateur | Non traité en V1 |
| Latence élevée sur CPU | Descriptions mises en cache ; modèles locaux |

## 7. Suite prévue
- Étape 2 : fusion des résultats, reranking, sorties structurées (Pydantic), jeu d'adaptation.
- Étape 3 : graphe LangGraph complet, serveur MCP, validation humaine des tickets.
- Étape 4 : bot Telegram ou Discord, sécurité, Docker Compose, évaluation.