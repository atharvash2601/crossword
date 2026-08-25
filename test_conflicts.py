from app.retrieval.retriever import Retriever
from app.retrieval.conflicts import build_evidence_bundle


retriever = Retriever()
retriever.load_index()

query = "Can I put the entire Breeze Tumbler in the dishwasher?"

results = retriever.search(
    query,
    top_k=8,
)

print(f"\nQuery: {query}\n")

for result in results:
    print("=" * 70)
    print(f"Score: {result.score:.4f}")
    print(f"File: {result.filename}")
    print(f"Heading: {result.heading}")
    print(f"Status: {result.metadata.get('status')}")
    print(f"Authority: {result.metadata.get('policy_authority')}")


bundle = build_evidence_bundle(results)

print("\n" + "=" * 70)
print("AUTHORITATIVE RESULTS")
print("=" * 70)

for result in bundle.results:
    print(
        f"{result.filename} "
        f"→ {result.heading}"
    )

print("\nConflict detected:", bundle.conflict_detected)

if bundle.conflict_detected:
    print("\nConflict sources:")

    for result in bundle.conflict_sources:
        print(
            f"- {result.filename} "
            f"→ {result.heading}"
        )