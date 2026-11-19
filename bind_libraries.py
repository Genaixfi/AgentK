import os

GENESIS_PATH = "/Users/ricardo/AgentK/genesis_memory.py"
LIB_DIR = "/Users/ricardo/AgentK/libraries"

os.makedirs(LIB_DIR, exist_ok=True)

for lib in ["memory.md", "skills.md"]:
    path = os.path.join(LIB_DIR, lib)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(f"# Sovereign {lib}\n- Initialized for unified pipeline access.\n")

with open(GENESIS_PATH, "r", encoding="utf-8") as f:
    content = f.read()

binding_code = f"""
# --- Public Libraries Binding ---
SHARED_MEMORY_PATH = "{LIB_DIR}/memory.md"
SHARED_SKILLS_PATH = "{LIB_DIR}/skills.md"

def load_shared_libraries():
    mem = open(SHARED_MEMORY_PATH, "r").read() if os.path.exists(SHARED_MEMORY_PATH) else ""
    skills = open(SHARED_SKILLS_PATH, "r").read() if os.path.exists(SHARED_SKILLS_PATH) else ""
    return {{"memory": mem, "skills": skills}}
"""

if "SHARED_MEMORY_PATH" not in content:
    with open(GENESIS_PATH, "a", encoding="utf-8") as f:
        f.write(binding_code)
    print("[Genesis] Successfully bound shared memory and skills libraries locally.")
else:
    print("[Genesis] Libraries already bound.")
