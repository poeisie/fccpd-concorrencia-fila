#!/usr/bin/env bash
# Implanta uma versão (tag da imagem = commit) na VM e volta para a anterior se falhar.
#
#   ~/origem/implantar.sh <tag>
#
# Roda NA VM, chamado pelo job "deploy" do CI (.github/workflows/ci.yml), que
# antes copia para ~/origem este script, o docker-compose.yml e o
# docker-compose.prod.yml. A senha do banco e afins ficam no ~/origem/.env da VM.
#
# Passos: baixa as imagens da tag -> sobe com `up --wait` (espera os health
# checks) -> sonda a api e o recomendacoes como o monitor faz. Se qualquer
# passo falhar, sobe de novo a última tag que deu certo (guardada em
# .tag-atual) e sai com erro, para o CI ficar vermelho.
set -euo pipefail

nova="${1:?uso: implantar.sh <tag>}"
cd "$(dirname "$0")"
compose=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
anterior="$(cat .tag-atual 2>/dev/null || true)"

subir() {
  TAG="$1" "${compose[@]}" pull --quiet &&
    TAG="$1" "${compose[@]}" up -d --wait --remove-orphans
}

sondar() {
  local tentativas=(--retry 10 --retry-delay 2 --retry-all-errors --max-time 3)
  curl -fsS "${tentativas[@]}" -o /dev/null http://127.0.0.1/ &&
    curl -fsS "${tentativas[@]}" -o /dev/null http://127.0.0.1:8001/
}

echo "implantando $nova (anterior: ${anterior:-nenhuma})"
if subir "$nova" && sondar; then
  echo "$nova" > .tag-atual
  docker image prune -f --filter "until=168h" > /dev/null
  echo "ok: $nova no ar"
  exit 0
fi

echo "falhou: $nova" >&2
"${compose[@]}" ps >&2 || true
if [ -n "$anterior" ] && [ "$anterior" != "$nova" ]; then
  echo "voltando para $anterior" >&2
  subir "$anterior" && sondar && echo "de volta em $anterior" >&2
fi
exit 1
