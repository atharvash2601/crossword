from app.retrieval.ingest import load_knowledge_base


chunks = load_knowledge_base()

print(f"Total chunks: {len(chunks)}")

for chunk in chunks[:10]:
    print("\n--------------------")
    print("File:", chunk["filename"])
    print("Heading:", chunk["heading"])
    print("Status:", chunk["status"])
    print("Authority:", chunk["policy_authority"])
    print("Text:", chunk["text"][:200])