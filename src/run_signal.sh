#!/bin/sh
# uso: run_signal.sh SIG snippetdir seed_inj  -> turbo principal, eventos, rotulagens, injecao
cd /workspace/seti; S=$1; D=$2; SEED=$3
F=$(ls $D/*.h5 | sort)
.venv/bin/python src/run_turbo.py $S 10 runs/${S}_snr10 $F > runs/${S}_snr10.log 2>&1
.venv/bin/python src/run_turbo.py $S 5 runs/${S}_snr5 $F > runs/${S}_snr5.log 2>&1
for t in 1 2 3; do .venv/bin/python src/run_events.py runs/${S}_snr10 $t > runs/${S}_snr10/events_thr$t.log 2>&1; done
.venv/bin/python src/permute_labelings.py $S > runs/${S}_perm.log 2>&1
.venv/bin/python src/inject_generic.py "$D/*.h5" runs/inject_$S/h5 $SEED ${4:--0.11} > runs/inject_$S.log 2>&1
.venv/bin/python src/run_turbo.py $S 10 runs/inject_$S/snr10 $(ls runs/inject_$S/h5/*.h5|sort) >> runs/inject_$S.log 2>&1
echo DONE
