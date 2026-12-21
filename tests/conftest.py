import os
import sys
import types
from types import SimpleNamespace
#conftest.py prépare les tests : il remplace les modules lourds (agent, vision) par des doubles, pour tester sans Ollama ni base de données.

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
os.chdir(RACINE)

agent_double = types.ModuleType("agent")
agent_double.agent = SimpleNamespace(invoke=lambda *a, **k: {"messages": []})
agent_double.repondre = lambda question: {"answer": "Réponse de test", "pages": [3], "images": []}
sys.modules["agent"] = agent_double

vision_double = types.ModuleType("vision")
vision_double.analyser = lambda chemin: {"est_un_moteur": "non"}
sys.modules["vision"] = vision_double