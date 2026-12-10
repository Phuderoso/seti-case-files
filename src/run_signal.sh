#!/bin/sh
# uso: run_signal.sh SIG snippetdir seed_inj drift_hz_s  -> turbo principal, eventos, rotulagens, injecao
# A deriva de injecao (4o argumento) e OBRIGATORIA: nao ha valor padrao (ver CORRECTIONS.md C1 e C5).
cd "$(dirname "$0")/.." || exit 1; S=$1; D=$2; SEED=$3; DRIFT=$4
if [ $# -lt 4 ] || [ -z "$DRIFT" ]; then
  echo "erro: falta a deriva de injecao (4o argumento, Hz/s). Este script nao tem valor padrao: passe a deriva do sinal explicitamente, p.ex. a deriva da Tabela 1 lida de FILES.md." >&2
  echo "uso: run_signal.sh SIG snippetdir seed_inj drift_hz_s" >&2
  exit 2
fi
F=$(ls $D/*.h5 | sort)
.venv/bin/python src/run_turbo.py $S 10 runs/${S}_snr10 $F > runs/${S}_snr10.log 2>&1
.venv/bin/python src/run_turbo.py $S 5 runs/${S}_snr5 $F > runs/${S}_snr5.log 2>&1
for t in 1 2 3; do .venv/bin/python src/run_events.py runs/${S}_snr10 $t > runs/${S}_snr10/events_thr$t.log 2>&1; done
.venv/bin/python src/permute_labelings.py $S > runs/${S}_perm.log 2>&1
.venv/bin/python src/inject_generic.py "$D/*.h5" runs/inject_$S/h5 $SEED "$DRIFT" > runs/inject_$S.log 2>&1
.venv/bin/python src/run_turbo.py $S 10 runs/inject_$S/snr10 $(ls runs/inject_$S/h5/*.h5|sort) >> runs/inject_$S.log 2>&1
echo DONE
