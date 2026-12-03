# Evidências do deploy em nuvem (Etapa 4 / bônus "CD para nuvem")

O pipeline do GitHub Actions publica a imagem e implanta na VM a cada push na `main`
(detalhes em [`deploy/README.md`](../../deploy/README.md)). A VM roda no AWS Academy Learner
Lab e só fica ligada durante a sessão do lab, então estas evidências registram o primeiro
deploy para quem abrir o repositório com o lab desligado.

| Evidência | Onde |
|---|---|
| Execução do pipeline com os 4 jobs verdes (testes → integração → publicar → deploy) | [Actions, run 47141430092](https://github.com/poeisie/fccpd-concorrencia-fila/actions/runs/47141430092) e seção 1 de [`deploy_nuvem.txt`](deploy_nuvem.txt) |
| Imagem no GitHub Container Registry, com a tag do commit e o digest | seção 2 |
| Log do `implantar.sh` na VM: login no registro, os 9 containers `Healthy` e "no ar" | seção 3 |
| Sondas de fora da AWS: `/`, `/estoque`, `/docs` respondendo HTTP 200 em ~0,2 s | seção 4 |
| Portas internas fechadas (Postgres, Redis, recomendacoes e monitor só pela rede interna ou túnel SSH) | seção 5 |

Ambiente: EC2 `t3.medium` (2 vCPU, 4 GB, 20 GB gp3), Amazon Linux 2023, região us-east-1,
Elastic IP `54.196.188.40`. Commit implantado: `0940c6c`.

Para ver ao vivo: *Start Lab* no AWS Academy, esperar ~2 min e abrir
<http://54.196.188.40/docs>. O painel do monitor abre por túnel SSH
(`ssh -i labsuser.pem -L 8002:localhost:8002 ec2-user@54.196.188.40` → <http://localhost:8002>).
