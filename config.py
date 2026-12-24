import os
#config.py regroupe les réglages de connexion. Les valeurs par défaut correspondent à un lancement sur le PC ; Docker Compose les remplace par des variables d'environnement.

PG_HOST = os.getenv("PG_HOST", "localhost")
PG_PORT = int(os.getenv("PG_PORT", "5433"))
PG_USER = os.getenv("PG_USER", "postgres")
PG_PASSWORD = os.getenv("PG_PASSWORD", "postgres")
PG_DB = os.getenv("PG_DB", "ragdb")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

def pg_store(table_name, embed_dim):
    # Connexion à PGVector pour une table donnée
    from llama_index.vector_stores.postgres import PGVectorStore
    return PGVectorStore.from_params(
        database=PG_DB, host=PG_HOST, port=PG_PORT,
        user=PG_USER, password=PG_PASSWORD,
        table_name=table_name, embed_dim=embed_dim,
    )