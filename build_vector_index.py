import os
import torch
import faiss
from sentence_transformers import SentenceTransformer

LIB_DIR = "/Users/ricardo/AgentK/libraries"
memory_path = os.path.join(LIB_DIR, "memory.md")
skills_path = os.path.join(LIB_DIR, "skills.md")

documents = []
for path in [memory_path, skills_path]:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
            chunks = [c.strip() for c in text.split("\n# ") if c.strip()]
            documents.extend(chunks)

if documents:
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer("all-MiniLM-L6-v2", device=device)
    embeddings = model.encode(documents, convert_to_tensor=True, show_progress_bar=False)
    
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(embeddings.cpu().numpy())
    print(f"[VectorPipeline] Successfully indexed {len(documents)} chunks from local libraries into FAISS.")
else:
    print("[VectorPipeline] No documents found to index.")
