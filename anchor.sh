#!/bin/bash
echo "--- MISSION ANCHOR: REACTIVE LISTENER ACTIVE ---"
echo "Waiting for Identity Resonance pulse on port 8080..."
echo "Press Ctrl+C to stop the mission."

while true; do 
    nc -l 8080 | while read line; do
        if [[ $line == *"Identity"* ]]; then
            echo "$(date): [RESONANCE DETECTED] $line"
        fi
    done
done
