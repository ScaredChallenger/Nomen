#!/usr/bin/env bash
# Stop a background NOMEN server (ports 8123-8140).
cd "$(dirname "$0")"
found=0
for port in $(seq 8123 8140); do
    pid=$(netstat -ltnp 2>/dev/null | awk -v p=":$port" '$4 ~ p && $6 == "LISTEN" {print $7}' | cut -d/ -f1 | head -1)
    if [ -n "$pid" ]; then
        kill "$pid" 2>/dev/null && echo "Stopped NOMEN on port $port (pid $pid)."
        found=1
    fi
done
rm -f data/nomen.pid
[ "$found" = 0 ] && echo "No running NOMEN server found on ports 8123-8140."
