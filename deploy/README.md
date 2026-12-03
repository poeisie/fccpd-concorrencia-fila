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
- Sem os secrets configurados, ou com a VM parada (sessão do lab encerrada), o job `deploy`
  termina verde com um aviso ("Deploy pulado").

O que muda em produção ([`docker-compose.prod.yml`](../docker-compose.prod.yml)): imagem do
registro no lugar de build e código montado por volume; Postgres e Redis sem porta publicada;
`recomendacoes` e `monitor` só em `127.0.0.1` (painel por túnel SSH); api na porta 80.

## Ligar o deploy no AWS Academy Learner Lab (EC2)

Ambiente da disciplina: conta do **Learner Lab** (região **us-east-1**, crédito de US$ 50, sessão
de 4 h). É o cenário **baixo** do [plano de implantação](../docs/so-redes.md#6-plano-de-implantação-em-3-cenários-com-orçamento)
(1 VM com tudo), em EC2 em vez de Lightsail.

1. **Ligar o lab:** no curso, *Módulos → Iniciar os laboratórios → Start Lab*; quando a bolinha
   ficar verde, clicar em **AWS** (abre o console numa janela nova; se não abrir, liberar pop-ups).
2. **Chave SSH:** em *AWS Details → SSH key → Download PEM* (arquivo `labsuser.pem`; o par de
   chaves no EC2 se chama `vockey`).
3. **Criar a VM:** console → EC2 → *Launch instance*:
   - nome `origem`; imagem **Amazon Linux 2023**; tipo **t3.medium** (2 vCPU, 4 GB; a soma dos
     `mem_limit` é 2,3 GB);
   - *Key pair*: `vockey`;
   - *Network settings → Edit*: security group novo liberando **SSH (22)** e **HTTP (80)** de qualquer lugar;
   - *Configure storage*: **20 GB** gp3 (as imagens e o volume do Postgres não cabem nos 8 GB padrão);
   - *Advanced details → User data*: colar o conteúdo de [`preparar_vm.sh`](preparar_vm.sh)
     (instala Docker + compose e cria `~/origem/.env` com senha aleatória para o Postgres).
4. **IP fixo:** EC2 → *Elastic IPs → Allocate* → *Associate* com a instância `origem`. Sem isso o IP
   público muda toda vez que o lab é ligado de novo e o secret `DEPLOY_HOST` fica errado.
5. **Secrets no GitHub:** *Settings → Environments → New environment* `producao` e, nele:
   `DEPLOY_HOST` = Elastic IP, `DEPLOY_USER` = `ec2-user`, `DEPLOY_SSH_KEY` = conteúdo inteiro do
   `labsuser.pem`. Opcional: *Required reviewers* para aprovar cada deploy.
6. **Disparar:** push na `main` ou *Actions → CI → Run workflow* (na `main`). Com o lab ligado.

**Sessão de 4 h:** quando a sessão acaba, o lab **para** a instância (os dados no disco ficam). No
próximo *Start Lab* ela volta sozinha, com o mesmo Elastic IP, e o compose sobe os containers de novo
(`restart: always`). Se o CI rodar com o lab desligado, o job `deploy` não falha: avisa
"VM parada" e pula; basta rodar o workflow de novo depois do *Start Lab*.

**Custo no crédito de US$ 50** (preços de lista us-east-1): t3.medium US$ 0,0416/h + IPv4 público
US$ 0,005/h + 20 GB gp3 ~US$ 1,60/mês ≈ **US$ 0,19 por sessão de 4 h**. Clicar em **End Lab** ao
terminar para a VM não ficar ligada à toa.

**Por que us-east-1 e não São Paulo:** a conta do Learner Lab vem configurada em us-east-1 e restringe as regiões (ver *Region restriction* no Readme do lab). O plano de produção
continua em São Paulo pelo RTT medido (~72 ms contra ~121 ms para a Virgínia, requisito R5); a
diferença aparece nas sondas e deve ser lembrada ao comparar com o benchmark local.

Conferir depois:

```bash
chmod 400 labsuser.pem
curl http://<elastic-ip>/                                                   # api
ssh -i labsuser.pem -L 8002:localhost:8002 ec2-user@<elastic-ip>            # e abrir http://localhost:8002 (monitor)
ssh -i labsuser.pem ec2-user@<elastic-ip> 'cat ~/origem/.tag-atual'         # commit no ar
```

**Voltar para uma versão manualmente:** `ssh -i labsuser.pem ec2-user@<elastic-ip> 'bash ~/origem/implantar.sh <commit>'`.

**Seed em produção** (opcional, para as recomendações terem dados):
`ssh -i labsuser.pem ec2-user@<elastic-ip> 'cd ~/origem && docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api python -m app.seed'`.

## Fora da disciplina: Lightsail em São Paulo

Mesmo fluxo numa conta AWS própria: instância Lightsail de 4 GB em São Paulo (~US$ 24/mês) com
Ubuntu, [`preparar_vm.sh`](preparar_vm.sh) como *launch script*, IP estático, portas 22 e 80, e
`DEPLOY_USER` = `ubuntu` com uma chave gerada por `ssh-keygen -t ed25519`.

Próximos passos já previstos no plano: domínio + TLS (balanceador ou Caddy na frente da api) e,
no cenário moderado, `POSTGRES_HOST` no `.env` da VM apontando para o Postgres gerenciado.
