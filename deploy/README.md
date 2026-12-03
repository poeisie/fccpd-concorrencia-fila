# Deploy em nuvem (CI/CD)

O pipeline ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) tem quatro jobs:

```mermaid
flowchart LR
    t["testes<br/>pytest, demos de corrida,<br/>sintaxe, compose de produção"] --> i["integracao<br/>docker compose up, seed,<br/>concorrência, comunicação"]
    i -- "só push na main" --> p["publicar<br/>build + push da imagem<br/>ghcr.io/poeisie/fccpd-concorrencia-fila:&lt;commit&gt;"]
    p --> d["deploy<br/>SSH na VM → implantar.sh<br/>→ sondas → volta atrás se falhar"]
```

- **publicar:** uma imagem só (api, worker, reconciliador, recomendacoes e monitor mudam apenas
  o comando), com a tag do commit e `latest`, no GitHub Container Registry. Usa o `GITHUB_TOKEN`
  do próprio Actions; não precisa de conta externa.
- **deploy:** copia `docker-compose.yml`, [`docker-compose.prod.yml`](../docker-compose.prod.yml) e
  [`implantar.sh`](implantar.sh) para `~/origem` na VM e roda o script com a tag do commit. O script
  sobe a versão nova com `up --wait` (espera os health checks), sonda a api e o recomendacoes e,
  se algo falhar, **sobe de novo a última versão que funcionou** e deixa o CI vermelho.
- Sem os secrets configurados, o job `deploy` termina verde com um aviso ("Deploy pulado").

O que muda em produção ([`docker-compose.prod.yml`](../docker-compose.prod.yml)): imagem do
registro no lugar de build e código montado por volume; Postgres e Redis sem porta publicada;
`recomendacoes` e `monitor` só em `127.0.0.1` (painel por túnel SSH); api na porta 80.

## Ligar o deploy (uma vez)

É o cenário **baixo** do [plano de implantação](../docs/so-redes.md#6-plano-de-implantação-em-3-cenários-com-orçamento):
1 VM Lightsail de 4 GB em São Paulo (~US$ 24/mês).

1. **Criar a VM:** Lightsail → *Create instance* → região São Paulo → Linux, *OS only*, Ubuntu 24.04
   → plano 4 GB. Em *Launch script*, colar o conteúdo de [`preparar_vm.sh`](preparar_vm.sh)
   (instala o Docker e cria `~/origem/.env` com uma senha aleatória para o Postgres).
2. **Rede:** em *Networking*, criar um IP estático e deixar abertas só as portas 22 (SSH) e 80 (HTTP).
3. **Chave de deploy** (na sua máquina):
   ```bash
   ssh-keygen -t ed25519 -N "" -f origem_deploy -C "github-actions"
   ssh-copy-id -i origem_deploy.pub ubuntu@<ip-da-vm>   # ou colar o .pub em ~/.ssh/authorized_keys
   ```
4. **Secrets no GitHub:** *Settings → Environments → New environment* `producao` e, nele, os secrets
   `DEPLOY_HOST` (IP estático), `DEPLOY_USER` (`ubuntu`) e `DEPLOY_SSH_KEY` (conteúdo do arquivo
   `origem_deploy`, a chave privada). Opcional: em *Required reviewers*, exigir aprovação antes de cada deploy.
5. **Disparar:** qualquer push na `main` (ou *Actions → CI → Run workflow* na `main`).

Conferir depois:

```bash
curl http://<ip-da-vm>/                                  # api
ssh -L 8002:localhost:8002 ubuntu@<ip-da-vm>             # e abrir http://localhost:8002 (monitor)
ssh ubuntu@<ip-da-vm> 'cat ~/origem/.tag-atual'          # commit no ar
```

**Voltar para uma versão manualmente:** `ssh ubuntu@<ip-da-vm> 'bash ~/origem/implantar.sh <commit>'`.

**Seed em produção** (opcional, para as recomendações terem dados):
`ssh ubuntu@<ip-da-vm> 'cd ~/origem && docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api python -m app.seed'`.

Próximos passos já previstos no plano: domínio + TLS (balanceador do Lightsail ou Caddy na
frente da api) e, no cenário moderado, `POSTGRES_HOST` no `.env` da VM apontando para o
Postgres gerenciado.
