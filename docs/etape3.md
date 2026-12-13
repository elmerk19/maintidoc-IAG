# MaintiDoc : étape 3, orchestration agentique et MCP (V3)

## 1. Objectif
Intégrer la consultation d'outils et la préparation de tickets dans un workflow contrôlé. Le ticket n'est créé qu'après une approbation humaine explicite.

## 2. Architecture

```text
Streamlit --> FastAPI (/chat, /approve) --> Workflow LangGraph
                                               |
        analyser --> rechercher (agent RAG) --> historique (MCP) --> brouillon
                                                                        |
                                                             approbation humaine
                                                                        |
                                                              création du ticket (MCP)
```

Le serveur MCP (`mcp_server.py`) simule un service de maintenance. Ses données sont fictives.

## 3. Workflow LangGraph (L3.1)

| Nœud | Rôle |
|---|---|
| analyser | Reconnaît l'équipement (POMPE-01, MOTEUR-02) et l'intention (historique, ticket) |
| rechercher | Interroge l'agent RAG sur le manuel (texte, figures, images) |
| historique | Appelle `get_equipment_history` et `get_open_tickets` via MCP |
| brouillon | Prépare le ticket à partir de la demande et de l'historique réel |
| approbation | Interrompt le workflow jusqu'à la décision de l'utilisateur |
| creer | Appelle `create_ticket` via MCP si la demande est approuvée |
| final | Assemble la réponse |

Une demande de ticket ne passe pas par le modèle de recherche. Le brouillon vient uniquement de l'historique réel, ce qui évite les champs inventés.

Budget : 3 appels MCP au maximum par demande (2 pour l'historique, 1 pour la création).

## 4. Serveur MCP (L3.2) et client MCP (L3.3)

| Outil | Fonction |
|---|---|
| get_equipment_history(equipment_id) | Historique des interventions |
| get_open_tickets(equipment_id) | Tickets ouverts |
| create_ticket(equipment_id, title, description, approval_token) | Création, sous conditions |

Le client MCP est la fonction `call_mcp` de `workflow.py`. Elle lance le serveur, appelle l'outil et renvoie le résultat.

## 5. Validation humaine et contrôles (L3.4 et L3.5)
- Le brouillon est affiché dans Streamlit avec les boutons Approuver et Annuler.
- Le jeton d'approbation (`approval.py`) est une signature HMAC de l'utilisateur et du contenu exact. Si le contenu change, le jeton devient invalide.
- Le serveur MCP vérifie à chaque appel : le jeton, puis l'accès de l'utilisateur à l'équipement.
- Seul l'utilisateur qui a demandé le ticket peut l'approuver (vérifié par FastAPI).
- Une clé d'idempotence (hash du contenu) empêche les doublons.

## 6. Scénarios de démonstration (L3.6)

| N° | Scénario | Résultat observé |
|---|---|---|
| 1 | technicien1 demande l'historique de POMPE-01 | Les 2 interventions sont affichées |
| 2 | technicien1 demande un ticket pour POMPE-01 et approuve | Ticket créé |
| 3 | Même demande approuvée une seconde fois | Statut « doublon » |
| 4 | technicien2 demande un ticket pour POMPE-01 et approuve | Refusé : pas d'accès |
| 5 | technicien1 demande un ticket pour MOTEUR-02 et annule | Statut « annulé » |
| 6 | Question documentaire sur le MTBF | Réponse avec pages sources |

Captures d'écran : à ajouter dans `docs/captures/`.

## 7. Analyse de photo
L'interface propose une zone « Analyser une photo » (route `/analyze`). Le modèle de vision (qwen2.5vl:3b) décrit l'image et dit s'il s'agit d'un moteur. CLIP donne un second avis et retrouve les figures du manuel les plus proches. La sortie est validée avec Pydantic et indique les incertitudes. Le résultat reste un avis indicatif, jamais un diagnostic.

## 8. Limites
- Les utilisateurs, les clés d'API, l'historique et les tickets sont fictifs. Une vraie authentification est prévue à l'étape 4.
- Le secret de signature par défaut est un secret de démonstration. En usage réel, il doit venir d'une variable d'environnement.
- Les demandes en attente d'approbation sont gardées en mémoire : elles disparaissent si l'API redémarre.
- L'analyse de la demande repose sur des règles simples (mots-clés). Elle reconnaît seulement deux équipements.
- Une partie de la réponse documentaire peut être hors sujet pour une question d'historique.
- Le modèle de vision est petit (3 milliards de paramètres) et peut se tromper sur les photos.
- Les tests de sécurité (injection de prompt) et le jeu de 150 scénarios sont prévus à l'étape 4.
- L'étape 2 (reranker adapté) est reportée.