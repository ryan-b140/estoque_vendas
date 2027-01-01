import http.cookiejar
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import logica
from logica import ErroNegocio, Loja, formatar, para_centavos
from servidor import Servidor


class TestesDinheiro(unittest.TestCase):
    def test_conversao(self):
        self.assertEqual(para_centavos("12,50"), 1250)
        self.assertEqual(para_centavos("1.234,56"), 123456)
        self.assertEqual(para_centavos("12.5"), 1250)
        self.assertEqual(para_centavos("R$ 3"), 300)

    def test_ponto_de_milhar(self):
        self.assertEqual(para_centavos("1.234"), 123400)

    def test_invalidos(self):
        for ruim in ("abc", "-5", "NaN", "Infinity", "", "99999999999"):
            with self.assertRaises(ErroNegocio, msg=ruim):
                para_centavos(ruim)

    def test_formatar(self):
        self.assertEqual(formatar(123456), "R$ 1.234,56")
        self.assertEqual(formatar(5), "R$ 0,05")


class TestesLoja(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.arq = os.path.join(self.pasta.name, "dados.json")
        self.loja = Loja(self.arq)
        self.caneta = self.loja.cadastrar_produto("Caneta", "2,50", 100, 10)["id"]
        self.caderno = self.loja.cadastrar_produto("Caderno", "18,90", 12, 5)["id"]

    def tearDown(self):
        self.pasta.cleanup()

    def vender(self, itens, desc=0, pag="Pix"):
        return self.loja.registrar_venda([{"produto_id": p, "quantidade": q} for p, q in itens], desc, pag, "admin")

    def estoque(self, pid):
        return self.loja.d["produtos"][pid]["quantidade"]

    def test_venda_calcula_e_baixa_estoque(self):
        v = self.vender([(self.caneta, 10), (self.caderno, 8)], desc="10")
        self.assertEqual(v["subtotal"], 17620)
        self.assertEqual(v["desconto"], 1762)
        self.assertEqual(v["total"], 15858)
        self.assertEqual(self.estoque(self.caneta), 90)
        self.assertEqual(self.estoque(self.caderno), 4)

    def test_arredondamento_do_desconto(self):
        p = self.loja.cadastrar_produto("Bala", "3,33", 10, 1)["id"]
        self.assertEqual(self.vender([(p, 1)], desc="15")["desconto"], 50)

    def test_estoque_insuficiente_nao_altera_nada(self):
        with self.assertRaises(ErroNegocio):
            self.vender([(self.caneta, 5), (self.caderno, 13)])
        self.assertEqual(self.estoque(self.caneta), 100)
        self.assertEqual(self.estoque(self.caderno), 12)
        self.assertEqual(self.loja.d["vendas"], [])

    def test_mesmo_produto_em_duas_linhas_soma(self):
        with self.assertRaises(ErroNegocio):
            self.vender([(self.caderno, 7), (self.caderno, 6)])

    def test_validacoes_da_venda(self):
        with self.assertRaises(ErroNegocio):
            self.vender([])
        with self.assertRaises(ErroNegocio):
            self.vender([(self.caneta, 0)])
        with self.assertRaises(ErroNegocio):
            self.vender([(self.caneta, 1)], desc="101")
        with self.assertRaises(ErroNegocio):
            self.vender([(self.caneta, 1)], pag="Fiado")
        with self.assertRaises(ErroNegocio):
            self.vender([("999", 1)])

    def test_cancelar_devolve_estoque(self):
        v = self.vender([(self.caneta, 10)])
        self.loja.cancelar_venda(v["id"], "cliente desistiu", "admin")
        self.assertEqual(self.estoque(self.caneta), 100)
        with self.assertRaises(ErroNegocio):
            self.loja.cancelar_venda(v["id"], "de novo", "admin")
        with self.assertRaises(ErroNegocio):
            self.loja.cancelar_venda(v["id"], "  ", "admin")

    def test_relatorio_ignora_canceladas(self):
        self.vender([(self.caneta, 10)])
        v2 = self.vender([(self.caderno, 2)], pag="Dinheiro")
        self.loja.cancelar_venda(v2["id"], "erro", "admin")
        r = self.loja.relatorio()
        self.assertEqual((r["qtd_vendas"], r["canceladas"], r["faturamento"]), (1, 1, 2500))
        self.assertEqual(r["por_pagamento"], {"Pix": 2500})
        self.assertEqual(r["mais_vendidos"][0]["nome"], "Caneta")

    def test_estoque_baixo_e_repor(self):
        self.vender([(self.caderno, 8)])
        self.assertIn("Caderno", [p["nome"] for p in self.loja.relatorio()["estoque_baixo"]])
        self.loja.repor_estoque(self.caderno, 20)
        self.assertEqual(self.estoque(self.caderno), 24)
        with self.assertRaises(ErroNegocio):
            self.loja.repor_estoque(self.caderno, 0)

    def test_produto_duplicado_e_edicao(self):
        with self.assertRaises(ErroNegocio):
            self.loja.cadastrar_produto("caneta", "1", 1, 1)
        self.loja.editar_produto(self.caneta, "Caneta azul", "3,00", 4)
        self.assertEqual(self.loja.d["produtos"][self.caneta]["preco"], 300)

    def test_persistencia(self):
        self.vender([(self.caneta, 3)])
        de_novo = Loja(self.arq)
        self.assertEqual(de_novo.d["produtos"][self.caneta]["quantidade"], 97)
        self.assertEqual(len(de_novo.d["vendas"]), 1)

    def test_filtro_por_data(self):
        self.vender([(self.caneta, 1)])
        self.assertEqual(len(self.loja.listar_vendas("2000-01-01", "2000-01-02")), 0)
        self.assertEqual(len(self.loja.listar_vendas("2000-01-01", "")), 1)
        with self.assertRaises(ErroNegocio):
            self.loja.listar_vendas("ontem", "")

    def test_login_admin_inicial(self):
        self.assertTrue(self.loja.senha_inicial_ativa())
        u = self.loja.autenticar("ADMIN", logica.SENHA_INICIAL)
        self.assertTrue(u["trocar_senha"])
        self.loja.trocar_senha("admin", logica.SENHA_INICIAL, "minhasenha")
        self.assertFalse(self.loja.senha_inicial_ativa())
        self.assertFalse(self.loja.autenticar("admin", "minhasenha")["trocar_senha"])

    def test_regras_de_senha(self):
        with self.assertRaises(ErroNegocio):
            self.loja.trocar_senha("admin", "errada", "novasenha")
        with self.assertRaises(ErroNegocio):
            self.loja.trocar_senha("admin", logica.SENHA_INICIAL, "123")
        with self.assertRaises(ErroNegocio):
            self.loja.trocar_senha("admin", logica.SENHA_INICIAL, logica.SENHA_INICIAL)

    def test_bloqueio_apos_erros(self):
        for _ in range(5):
            with self.assertRaises(ErroNegocio):
                self.loja.autenticar("admin", "errada")
        with self.assertRaises(ErroNegocio) as c:
            self.loja.autenticar("admin", logica.SENHA_INICIAL)
        self.assertIn("Aguarde", str(c.exception))

    def test_senha_nao_fica_em_texto_puro(self):
        with open(self.arq, encoding="utf-8") as f:
            self.assertNotIn(logica.SENHA_INICIAL, f.read())

    def test_usuarios(self):
        self.loja.criar_usuario("maria", "Maria", "vendedor", "abc123")
        with self.assertRaises(ErroNegocio):
            self.loja.criar_usuario("maria", "Outra", "vendedor", "abc123")
        with self.assertRaises(ErroNegocio):
            self.loja.criar_usuario("a b", "X", "vendedor", "abc123")
        nova = self.loja.redefinir_senha("maria")
        self.assertTrue(self.loja.autenticar("maria", nova)["trocar_senha"])

    def test_arquivo_corrompido_usa_backup(self):
        self.vender([(self.caneta, 1)])
        self.vender([(self.caneta, 1)])
        with open(self.arq, "w") as f:
            f.write("{quebrado")
        self.assertEqual(len(Loja(self.arq).d["vendas"]), 1)


class Cliente:
    """Cliente HTTP simples com cookie, pra testar a API de verdade."""

    def __init__(self, porta):
        self.base = f"http://127.0.0.1:{porta}"
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def chamar(self, caminho, corpo=None, headers=None):
        dados = None if corpo is None else json.dumps(corpo).encode()
        h = {"Content-Type": "application/json"} if corpo is not None else {}
        h.update(headers or {})
        req = urllib.request.Request(self.base + caminho, data=dados, headers=h)
        try:
            with self.op.open(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")


class TestesApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.srv = Servidor(os.path.join(cls.pasta.name, "dados.json"), 0)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.pasta.cleanup()

    def novo(self):
        return Cliente(self.srv.porta)

    def entrar_admin(self):
        c = self.novo()
        s, u = c.chamar("/api/login", {"login": "admin", "senha": "admin123"})
        if s == 200 and u["trocar_senha"]:
            c.chamar("/api/trocar-senha", {"atual": "admin123", "nova": "senhaforte1"})
        elif s != 200:
            s, u = c.chamar("/api/login", {"login": "admin", "senha": "senhaforte1"})
        return c

    def test_fluxo_completo(self):
        c = self.novo()
        self.assertEqual(c.chamar("/api/produtos")[0], 401)

        s, u = c.chamar("/api/login", {"login": "admin", "senha": "admin123"})
        self.assertEqual((s, u["trocar_senha"]), (200, True))
        s, r = c.chamar("/api/produtos")
        self.assertEqual((s, r.get("codigo")), (403, "trocar_senha"))
        self.assertEqual(c.chamar("/api/trocar-senha", {"atual": "admin123", "nova": "senhaforte1"})[0], 200)
        self.assertEqual(c.chamar("/api/produtos")[0], 200)

        s, p = c.chamar("/api/produtos", {"nome": "Pilha", "preco": "4,90", "quantidade": 20, "minimo": 3})
        self.assertEqual(s, 200)
        s, v = c.chamar("/api/vendas", {"itens": [{"produto_id": p["id"], "quantidade": 3}], "desconto": "10", "pagamento": "Pix"})
        self.assertEqual((s, v["total"]), (200, 1323))
        s, rel = c.chamar("/api/relatorio")
        self.assertEqual((s, rel["qtd_vendas"]), (200, 1))
        self.assertEqual(c.chamar("/api/vendas/cancelar", {"id": v["id"], "motivo": "teste"})[0], 200)
        self.assertEqual(c.chamar("/api/produtos")[1][0]["quantidade"], 20)

    def test_vendedor_tem_acesso_limitado(self):
        adm = self.entrar_admin()
        self.assertEqual(adm.chamar("/api/usuarios", {"login": "joao", "nome": "João", "perfil": "vendedor", "senha": "provisoria1"})[0], 200)
        adm.chamar("/api/produtos", {"nome": "Borracha", "preco": "1", "quantidade": 5, "minimo": 1})

        v = self.novo()
        self.assertEqual(v.chamar("/api/login", {"login": "joao", "senha": "provisoria1"})[0], 200)
        self.assertEqual(v.chamar("/api/trocar-senha", {"atual": "provisoria1", "nova": "joaosenha1"})[0], 200)
        produtos = v.chamar("/api/produtos")[1]
        self.assertEqual(v.chamar("/api/vendas", {"itens": [{"produto_id": produtos[0]["id"], "quantidade": 1}], "pagamento": "Dinheiro"})[0], 200)
        for caminho, corpo in (("/api/relatorio", None), ("/api/usuarios", None), ("/api/vendas", None),
                               ("/api/produtos", {"nome": "X", "preco": "1", "quantidade": 1, "minimo": 1}),
                               ("/api/produtos/repor", {"id": "1", "quantidade": 5})):
            self.assertEqual(v.chamar(caminho, corpo)[0], 403, caminho)

    def test_protecoes(self):
        c = self.novo()
        s, _ = c.chamar("/api/status", headers={"Host": "site-malicioso.com"})
        self.assertEqual(s, 403)
        req = urllib.request.Request(c.base + "/api/login", data=b"login=admin&senha=x",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 415)
        self.assertEqual(c.chamar("/api/login", {"login": "admin", "senha": "errada"})[0], 400)

    def test_paginas_estaticas(self):
        for caminho in ("/", "/app.js", "/estilo.css"):
            with urllib.request.urlopen(self.srv_url(caminho)) as r:
                self.assertEqual(r.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(self.srv_url("/logica.py"))
        self.assertEqual(e.exception.code, 404)

    def srv_url(self, caminho):
        return f"http://127.0.0.1:{self.srv.porta}{caminho}"


if __name__ == "__main__":
    unittest.main(verbosity=2)
