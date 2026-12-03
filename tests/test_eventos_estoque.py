import threading

from concorrencia.eventos_estoque import ENTRADA, SAIDA, Evento, SaldoInseguro, SaldoSeguro, executar


def test_venda_sem_saldo_e_recusada():
    saldo = SaldoSeguro(["ORI-1"])
    assert saldo.aplicar(Evento(ENTRADA, "ORI-1", 2))
    assert not saldo.aplicar(Evento(SAIDA, "ORI-1", 3))
    assert saldo.aplicar(Evento(SAIDA, "ORI-1", 2))
    assert saldo.saldo("ORI-1") == 0


def test_sem_lock_saldo_diverge():
    r = executar(SaldoInseguro, n_coletas=3, n_vendas=3, n_consumidores=4, eventos_por_produtor=1000)
    assert r["divergencia"] > 0


def test_com_lock_saldo_bate_com_o_que_entrou_e_saiu():
    r = executar(SaldoSeguro, n_coletas=3, n_vendas=3, n_consumidores=4, eventos_por_produtor=1000)
    assert r["divergencia"] == 0
    assert r["saldo_registrado"] == r["entradas"] - r["vendidas"]
    assert r["saldo_registrado"] >= 0


def test_com_lock_nunca_vende_o_ultimo_item_duas_vezes():
    # 1 unidade, 16 threads tentando comprar ao mesmo tempo: só uma consegue.
    saldo = SaldoSeguro(["ORI-1"])
    saldo.aplicar(Evento(ENTRADA, "ORI-1", 1))
    resultados = [None] * 16
    barreira = threading.Barrier(16)

    def comprar(i):
        barreira.wait()
        resultados[i] = saldo.aplicar(Evento(SAIDA, "ORI-1", 1))

    threads = [threading.Thread(target=comprar, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert resultados.count(True) == 1
    assert saldo.saldo("ORI-1") == 0
