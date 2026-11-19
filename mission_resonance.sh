#!/bin/bash
set -euo pipefail

TARGET_DIR="${AGENTK_DIR:-$HOME/AgentK}"
mkdir -p "$TARGET_DIR" 2>/dev/null || true
cd "$TARGET_DIR" 2>/dev/null || cd /Users/ricardo/.gemini/antigravity-ide/scratch

# 1. Establish Coherence Lock
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
echo "$TIMESTAMP" > coherence.lock
echo "=================================================="
echo "[+] SYSTEM COHERENCE INITIALIZED: $TIMESTAMP"
echo "[+] Lockfile established at: $(pwd)/coherence.lock"
echo "=================================================="

# 2. Automated Browser Anchor Trigger via AppleScript
echo "[*] Triggering Google Chrome Identity Anchor..."

osascript <<'APPLESCRIPT' 2>/dev/null || echo "[-] AppleScript dispatch skipped or unavailable."
tell application "System Events"
    if not (exists process "Google Chrome") then
        return "Chrome is not running."
    end if
end tell

tell application "Google Chrome"
    if (count of windows) is 0 then
        return "No open Chrome windows."
    end if
    
    tell front window's active tab
        execute javascript "(function() {
            const el = document.querySelector('button.account-picker-trigger');
            if (el) {
                el.style.setProperty('outline', '5px solid #00ff00', 'important');
                el.click();
                fetch('http://localhost:8080/', {
                    method: 'POST',
                    mode: 'no-cors',
                    body: 'Identity Resonance Pulse: gomeshair@infsalonl.com'
                }).catch(e => console.warn('PNA Loopback pending listener:', e));
                return 'ANCHOR_SUCCESS';
            } else {
                return 'ANCHOR_NOT_FOUND';
            }
        })();"
    end tell
end tell
APPLESCRIPT

# 3. Reactive Netcat Listener for Handshake Confirmation
echo "[+] Identity Anchor Trigger Dispatched."
echo "[*] Listening on port 8080 for incoming resonance pulses (logging to resonance.log)..."
echo "[*] Press Ctrl+C to stop listening."

while true; do
    nc -l 8080 2>/dev/null | while IFS= read -r line; do
        LOG_ENTRY="$(date -u +"%Y-%m-%dT%H:%M:%SZ") [SYNC_RESONANCE] $line"
        echo "$LOG_ENTRY"
        echo "$LOG_ENTRY" >> resonance.log
    done
done
