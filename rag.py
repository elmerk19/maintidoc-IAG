from llama_index.core import VectorStoreIndex, Settings
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.llms.ollama import Ollama
from config import OLLAMA_URL, pg_store
#rag.py construit le pipeline RAG simple : recherche des passages dans PGVector puis réponse de Qwen (Ollama) à partir du contexte retrouvé.

Settings.embed_model = OllamaEmbedding(model_name="nomic-embed-text", base_url=OLLAMA_URL)
Settings.llm = Ollama(model="qwen2.5:7b", request_timeout=300, base_url=OLLAMA_URL)

vector_store = pg_store("maintenance", 768)

index = VectorStoreIndex.from_vector_store(vector_store)

PROMPT = (
    "Réponds en français, uniquement à partir du contexte fourni. "
    "Si l'information n'y est pas, dis-le. "
    "Cite la page source pour chaque information."
)

query_engine = index.as_query_engine(similarity_top_k=5, system_prompt=PROMPT)

def ask(question):
    r = query_engine.query(question)
    pages = sorted({n.metadata.get("page") for n in r.source_nodes})
    return str(r), pages, r.source_nodes

if __name__ == "__main__":
    answer, pages, _ = ask("Quelle est la différence entre maintenance corrective et préventive ?")
    print(answer)
    print("Pages sources :", pages)