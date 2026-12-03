#!/usr/bin/env bash
# Prepara uma VM nova para receber o deploy do CI.
#
# Funciona em Amazon Linux 2023 (EC2 do AWS Academy Learner Lab, usuário
# ec2-user) e em Ubuntu (Lightsail/EC2, usuário ubuntu). Pode ir como "user
# data" ao criar a instância no EC2 (ou "launch script" no Lightsail), ou
# rodar uma vez por SSH:  sudo bash preparar_vm.sh
#
# Instala Docker Engine + plugin compose, coloca o usuário padrão no grupo
# docker (o CI entra por SSH com ele e não usa sudo) e cria ~/origem com um
# .env de senha aleatória para o Postgres.
set -euo pipefail

if id ec2-user > /dev/null 2>&1; then
  usuario="${USUARIO_DEPLOY:-ec2-user}"
else
  usuario="${USUARIO_DEPLOY:-ubuntu}"
fi

if ! command -v docker > /dev/null; then
  if command -v dnf > /dev/null; then
    # Amazon Linux 2023: o Docker vem do repositório da própria Amazon; o
    # get.docker.com não reconhece essa distribuição.
    dnf install -y docker
  else
    curl -fsSL https://get.docker.com | sh
  fi
fi

# O pacote docker do Amazon Linux não traz o plugin compose (o get.docker.com traz).
if ! docker compose version > /dev/null 2>&1; then
  plugins=/usr/local/lib/docker/cli-plugins
  install -d "$plugins"
  curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
    -o "$plugins/docker-compose"
  chmod +x "$plugins/docker-compose"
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
echo "VM pronta: $(docker --version), $(docker compose version) e $pasta/.env criados"
