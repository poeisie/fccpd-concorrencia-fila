"""
Ingestão concorrente de eventos de estoque: a condição de corrida no domínio.

Os pontos de coleta (produtores) mandam eventos de ENTRADA de lote e os canais
de venda (outros produtores) mandam eventos de SAÍDA para o mesmo
BufferLimitado. Várias threads consumidoras retiram os eventos e aplicam cada um
ao saldo do produto, guardado numa TabelaHash pelo código.

Aplicar uma venda é "ler o saldo -> conferir se dá -> gravar saldo - q"
(check-then-act). Sem lock, duas threads leem o mesmo saldo, as duas aprovam e
uma gravação apaga a outra: o saldo registrado deixa de bater com o que entrou
menos o que foi vendido. Se a gravação perdida foi uma venda, o sistema passa a
"ter" unidades que já saíram e vende a mais; se foi uma entrada, um lote some.
É a mesma corrida do checkout da Parte 1 (lá resolvida com SELECT ... FOR
UPDATE no Postgres), agora em memória e com threads.

Uso:
    python -m concorrencia.eventos_estoque
    python -m concorrencia.eventos_estoque --coletas 3 --vendas 3 --consumidores 4 --eventos 3000

Sai com código 1 se a versão com lock não bater (para usar no CI).
"""

import argparse
import random
import sys
import threading
import time

from concorrencia.buffer import BufferLimitado
from concorrencia.estatisticas import _troca_de_contexto
from estruturas import TabelaHash

ENTRADA = "entrada"
SAIDA = "saida"
FIM = object()


class Evento:
    __slots__ = ("tipo", "codigo", "quantidade")

    def __init__(self, tipo, codigo, quantidade):
        self.tipo = tipo
        self.codigo = codigo
        self.quantidade = quantidade


class SaldoInseguro:
    """Saldo por produto sem sincronização: aplicar() é ler -> decidir -> gravar."""

    def __init__(self, codigos):
        self._saldo = TabelaHash()
        for codigo in codigos:
            self._saldo.inserir(codigo, 0)

    def aplicar(self, evento):
        """Aplica o evento; devolve False se for uma venda sem saldo (recusada)."""
        saldo = self._saldo.obter(evento.codigo)
        _troca_de_contexto()
        if evento.tipo == SAIDA:
            if saldo < evento.quantidade:
                return False
            self._saldo.inserir(evento.codigo, saldo - evento.quantidade)
        else:
            self._saldo.inserir(evento.codigo, saldo + evento.quantidade)
        return True

    def saldo(self, codigo):
        return self._saldo.obter(codigo)

    def total(self):
        soma = 0
        for _, valor in self._saldo.itens():
            soma += valor
        return soma


class SaldoSeguro(SaldoInseguro):
    """Mesma regra; o lock torna "ler -> decidir -> gravar" uma seção crítica.

    É o mesmo padrão das rotas /estoque da api (app/estoque_rotas.py), que
    passam todas pelo mesmo Lock porque o FastAPI as roda em várias threads.
    """

    def __init__(self, codigos):
        super().__init__(codigos)
        self._lock = threading.Lock()

    def aplicar(self, evento):
        with self._lock:
            return super().aplicar(evento)


def gerar_eventos(tipo, codigos, quantidade, semente):
    """Eventos sintéticos de um produtor (semente fixa: mesma carga nas duas rodadas)."""
    rnd = random.Random(semente)
    eventos = [None] * quantidade
    for i in range(quantidade):
        eventos[i] = Evento(tipo, codigos[rnd.randrange(len(codigos))], rnd.randint(1, 3))
    return eventos


def produtor(buffer, eventos):
    for evento in eventos:
        buffer.colocar(evento)


def consumidor(buffer, saldo, contagem, indice):
    """Aplica eventos até o FIM.

    contagem[indice] é só desta thread (sem disputa): entradas, vendidas e
    recusadas, mais o saldo líquido que ela aplicou em cada produto.
    """
    entradas = vendidas = recusadas = 0
    liquido = TabelaHash()
    while True:
        evento = buffer.retirar()
        if evento is FIM:
            contagem[indice] = (entradas, vendidas, recusadas, liquido)
            return
        aceito = saldo.aplicar(evento)
        if evento.tipo == ENTRADA:
            entradas += evento.quantidade
            delta = evento.quantidade
        elif aceito:
            vendidas += evento.quantidade
            delta = -evento.quantidade
        else:
            recusadas += evento.quantidade
            continue
        liquido.inserir(evento.codigo, liquido.obter(evento.codigo, 0) + delta)


def executar(classe, n_coletas=3, n_vendas=3, n_consumidores=4, eventos_por_produtor=2000,
             n_produtos=5, capacidade=16):
    """Roda a ingestão e devolve o balanço: o que entrou, saiu, ficou e a divergência."""
    codigos = [f"ORI-{i + 1}" for i in range(n_produtos)]
    saldo = classe(codigos)
    buffer = BufferLimitado(capacidade)
    lotes = [gerar_eventos(ENTRADA, codigos, eventos_por_produtor, 100 + i) for i in range(n_coletas)]
    vendas = [gerar_eventos(SAIDA, codigos, eventos_por_produtor, 200 + i) for i in range(n_vendas)]
    contagem = [None] * n_consumidores

    produtores = [threading.Thread(target=produtor, args=(buffer, ev)) for ev in lotes + vendas]
    consumidores = [
        threading.Thread(target=consumidor, args=(buffer, saldo, contagem, i)) for i in range(n_consumidores)
    ]
    inicio = time.perf_counter()
    for t in consumidores + produtores:
        t.start()
    for t in produtores:
        t.join()
    for _ in consumidores:
        buffer.colocar(FIM)
    for t in consumidores:
        t.join()
    duracao = time.perf_counter() - inicio

    entradas = vendidas = recusadas = 0
    for e, v, r, _ in contagem:
        entradas += e
        vendidas += v
        recusadas += r
    # Por produto: saldo registrado - (o que as threads de fato aplicaram).
    # Acima de zero, o estoque "tem" unidades que já foram vendidas (vende a
    # mais); abaixo, unidades que entraram sumiram. Soma em módulo para um
    # produto com sobra não esconder outro com falta.
    a_mais = a_menos = 0
    for codigo in codigos:
        esperado_produto = 0
        for _, _, _, liquido in contagem:
            esperado_produto += liquido.obter(codigo, 0)
        diferenca = saldo.saldo(codigo) - esperado_produto
        if diferenca > 0:
            a_mais += diferenca
        else:
            a_menos -= diferenca
    return {
        "entradas": entradas,
        "vendidas": vendidas,
        "recusadas": recusadas,
        "saldo_esperado": entradas - vendidas,
        "saldo_registrado": saldo.total(),
        "unidades_a_mais": a_mais,
        "unidades_sumidas": a_menos,
        "divergencia": a_mais + a_menos,
        "duracao": duracao,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--coletas", type=int, default=3, help="produtores de eventos de entrada (pontos de coleta)")
    parser.add_argument("--vendas", type=int, default=3, help="produtores de eventos de saída (canais de venda)")
    parser.add_argument("--consumidores", type=int, default=4)
    parser.add_argument("--eventos", type=int, default=2000, help="eventos por produtor")
    parser.add_argument("--produtos", type=int, default=5)
    parser.add_argument("--capacidade", type=int, default=16, help="capacidade do buffer")
    args = parser.parse_args()

    print(
        f"{args.coletas} pontos de coleta + {args.vendas} canais de venda x {args.eventos} eventos, "
        f"{args.consumidores} threads aplicando no saldo de {args.produtos} produtos\n"
    )
    corretos = {}
    for nome, classe in (("SEM lock", SaldoInseguro), ("COM lock", SaldoSeguro)):
        r = executar(classe, args.coletas, args.vendas, args.consumidores, args.eventos, args.produtos, args.capacidade)
        correto = r["divergencia"] == 0
        corretos[nome] = correto
        print(
            f"[{nome}] entraram={r['entradas']} vendidas={r['vendidas']} recusadas={r['recusadas']} "
            f"saldo esperado={r['saldo_esperado']} registrado={r['saldo_registrado']} "
            f"a mais={r['unidades_a_mais']} sumidas={r['unidades_sumidas']} tempo={r['duracao']:.2f}s -> "
            f"{'CORRETO' if correto else 'ERRADO (condição de corrida)'}"
        )
    return 0 if corretos["COM lock"] else 1


if __name__ == "__main__":
    sys.exit(main())
