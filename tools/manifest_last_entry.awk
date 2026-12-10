# manifest_last_entry.awk — extrai de data/MANIFEST.sha256 a ULTIMA entrada de cada caminho, no formato do sha256sum.
# Aceita: "<sha>  <caminho>", "<sha>  <caminho>  # comentario" e "[etiqueta] <sha>  <caminho>".
# Ignora: linhas vazias, comentarios "# ..." e as linhas "rawchunk ..." (payloads de buffers brutos, nao sao arquivos do repo).
/^[[:space:]]*$/ { next }
/^#/ { next }
{
  line = $0
  sub(/^\[[^]]*\] /, "", line)                      # tira a etiqueta de data/etapa
  if (line !~ /^[0-9a-f]{64}  /) { print "LINHA NAO RECONHECIDA " NR ": " $0 > "/dev/stderr"; bad = 1; next }
  sha = substr(line, 1, 64)
  path = substr(line, 67)
  sub(/[[:space:]]+#.*$/, "", path)                 # tira o comentario de fim de linha
  if (path ~ /^rawchunk /) next
  last_sha[path] = sha; last_line[path] = NR
  if (!(path in seen)) { order[++n] = path; seen[path] = 1 }
}
END {
  for (i = 1; i <= n; i++) printf "%s  %s\n", last_sha[order[i]], order[i]
  exit bad
}
