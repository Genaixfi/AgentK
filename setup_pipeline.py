import os
import torch
import torch.distributed as dist
from sentence_transformers import SentenceTransformer
import faiss

# 1. Initialize Shared Libraries Directory
LIB_DIR = "/opt/sovereign-vault/libraries"
os.makedirs(LIB_DIR, exist_ok=True)

for lib_file in ["memory.md", "skills.md"]:
    path = os.path.join(LIB_DIR, lib_file)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(f"# Initial {lib_file}\n- System node initialized.\n")

# 2. Vector Indexing Setup
device = "cuda:0" if torch.cuda.is_available() else "cpu"
model = SentenceTransformer("all-MiniLM-L6-v2", device=device)

with open(os.path.join(LIB_DIR, "memory.md"), "r") as f:
    memory_text = f.read()

chunks = [c.strip() for c in memory_text.split("\n# ") if c.strip()]
embeddings = model.encode(chunks, convert_to_tensor=True, show_progress_bar=False)

dimension = embeddings.shape[1]
index = faiss.IndexFlatL2(dimension)
index.add(embeddings.cpu().numpy())
print(f"[Pipeline] Indexed {len(chunks)} vectors into FAISS library.")

# 3. Multi-GPU NCCL Initialization Stub
def init_multi_gpu(rank: int, world_size: int):
    os.environ['MASTER_ADDR'] = 'localhost'
    os.environ['MASTER_PORT'] = '12355'
    if torch.cuda.is_available():
        dist.init_process_group("nccl", rank=rank, world_size=world_size)
        torch.cuda.set_device(rank)
        print(f"[Pipeline] NCCL sync initialized for GPU rank {rank}/{world_size}")
    else:
        print("[Pipeline] No CUDA devices detected; running CPU-only fallback.")

if __name__ == "__main__":
    world_size = torch.cuda.device_count() if torch.cuda.is_available() else 1
    init_multi_gpu(0, world_size)
