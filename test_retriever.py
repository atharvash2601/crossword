from app.retrieval.retriever import Retriever


retriever = Retriever()

retriever.load_index()

query = ("A final-sale bag arrived with a broken zipper yesterday. Am I completely out of luck?")
results = retriever.search(
    query,
    top_k=5,
)

print(f"\nQuery: {query}\n")

for result in results:
    print("=" * 70)
    print(f"Score: {result.score:.4f}")
    print(f"File: {result.filename}")
    print(f"Heading: {result.heading}")
    print(f"Status: {result.metadata.get('status')}")
    print(
        f"Authority: "
        f"{result.metadata.get('policy_authority')}"
    )
    print(f"Text: {result.text[:300]}")