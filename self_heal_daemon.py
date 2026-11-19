import time
import subprocess
import os
import logging

logging.basicConfig(
    filename="/Users/ricardo/AgentK/self_heal.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

TARGET_DAEMONS = [
    "/Users/ricardo/AgentK/crm_etl_daemon.py",
    "/Users/ricardo/AgentK/planetary_etl_daemon.py",
    "/Users/ricardo/AgentK/state_sync_daemon.py"
]

def check_and_heal():
    for daemon in TARGET_DAEMONS:
        if not os.path.exists(daemon):
            continue
        # Check if process is running via pgrep
        res = subprocess.run(["pgrep", "-f", daemon], capture_output=True, text=True)
        if res.returncode != 0:
            logging.warning(f"[SelfHeal] Daemon down: {daemon}. Restarting...")
            print(f"[SelfHeal] Daemon down: {daemon}. Restarting...")
            subprocess.Popen(["python3", daemon], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            logging.info(f"[SelfHeal] Daemon operational: {daemon}")

if __name__ == "__main__":
    print("[SelfHeal] Initializing Sovereign Self-Healing Processor Loop...")
    while True:
        try:
            check_and_heal()
        except Exception as e:
            logging.error(f"[SelfHeal] Exception in healing loop: {e}")
        time.sleep(10)
