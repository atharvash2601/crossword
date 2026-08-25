from app.retrieval.embeddings import EmbeddingService


embedding_service = EmbeddingService()

vector = embedding_service.embed_query(
    "How long do I have to return an unused backpack?"
)

print("Embedding created successfully.")
print("Vector dimensions:", len(vector))
print("First 5 values:", vector[:5])