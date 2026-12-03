#!/usr/bin/env bash
# Prepara uma VM Ubuntu nova (Lightsail/EC2) para receber o deploy do CI.
#
# Pode ir como "launch script" ao criar a instância no Lightsail, ou rodar uma
# vez por SSH:  curl -fsSL <raw deste arquivo> | sudo bash
#
# Instala Docker Engine + plugin compose, coloca o usuário padrão (ubuntu) no
# grupo docker (o CI entra por SSH com ele e não usa sudo) e cria ~/origem com
# um .env de senha aleatória para o Postgres.
set -euo pipefail

usuario="${USUARIO_DEPLOY:-ubuntu}"

if ! command -v docker > /dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
usermod -aG docker "$usuario"
systemctl enable --now docker

pasta="/home/$usuario/origem"
install -d -o "$usuario" -g "$usuario" "$pasta"
if [ ! -f "$pasta/.env" ]; then
  umask 077
  printf 'POSTGRES_USER=fccpd\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 16)" > "$pasta/.env"
  chown "$usuario:$usuario" "$pasta/.env"
fi
echo "VM pronta: Docker $(docker --version | cut -d' ' -f3) e $pasta/.env criados"
