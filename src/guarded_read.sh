#!/bin/sh
# uso: guarded_read.sh jobs.json outdir shafile log  — df antes; aborta se livre <15 GB
cd /workspace/seti
df -h /workspace | tee -a "$4"
FREE=$(df --output=avail -B1G /workspace | tail -1)
if [ "$FREE" -lt 15 ]; then echo "STOP: livre ${FREE}G < 15G" | tee -a "$4"; rm -f data/raw_tmp/*; exit 3; fi
.venv/bin/python src/read_partial_wide.py "$1" "$2" "$3" >> "$4" 2>&1
df -h /workspace | tee -a "$4"
