import json
import os
import secrets
import threading
import time
import traceback
import webbrowser
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from logica import PAGAMENTOS, ErroNegocio, Loja

PASTA = os.path.dirname(os.path.abspath(__file__))
PORTA = 8765
SESSAO_HORAS = 12

ESTATICOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/estilo.css": ("estilo.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

ROTAS = {
    ("GET", "/api/status"): ("r_status", None),
    ("POST", "/api/login"): ("r_login", None),
    ("POST", "/api/logout"): ("r_logout", None),
    ("GET", "/api/eu"): ("r_eu", "logado"),
    ("POST", "/api/trocar-senha"): ("r_trocar_senha", "logado"),
    ("GET", "/api/produtos"): ("r_produtos", "logado"),
    ("POST", "/api/produtos"): ("r_produto_novo", "admin"),
    ("POST", "/api/produtos/editar"): ("r_produto_editar", "admin"),
    ("POST", "/api/produtos/repor"): ("r_produto_repor", "admin"),
    ("POST", "/api/vendas"): ("r_venda_nova", "logado"),
    ("GET", "/api/vendas"): ("r_vendas", "admin"),
    ("POST", "/api/vendas/cancelar"): ("r_venda_cancelar", "admin"),
    ("GET", "/api/relatorio"): ("r_relatorio", "admin"),
    ("GET", "/api/usuarios"): ("r_usuarios", "admin"),
    ("POST", "/api/usuarios"): ("r_usuario_novo", "admin"),
    ("POST", "/api/usuarios/redefinir"): ("r_usuario_redefinir", "admin"),
}
LIVRES_NA_TROCA = {"r_eu", "r_trocar_senha", "r_logout"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def enviar(self, status, obj, cabecalhos=()):
        corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        for nome, valor in cabecalhos:
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def estatico(self, caminho):
        arquivo, tipo = ESTATICOS[caminho]
        with open(os.path.join(PASTA, "web", arquivo), "rb") as f:
            corpo = f.read()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(corpo)

    def sessao(self):
        try:
            c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        except cookies.CookieError:
            return None, None
        if "sessao" not in c:
            return None, None
        token = c["sessao"].value
        s = self.server.sessoes.get(token)
        if not s or time.time() - s["ts"] > SESSAO_HORAS * 3600:
            self.server.sessoes.pop(token, None)
            return None, None
        s["ts"] = time.time()
        try:
            return token, self.server.loja.publico(s["login"])
        except KeyError:
            return None, None

    def do_GET(self):
        self.tratar("GET")

    def do_POST(self):
        self.tratar("POST")

    def tratar(self, metodo):
        self.cabecalhos = []
        porta = self.server.porta
        if self.headers.get("Host", "") not in (f"127.0.0.1:{porta}", f"localhost:{porta}"):
            return self.enviar(403, {"erro": "Acesso negado."})

        url = urlparse(self.path)
        if metodo == "GET" and url.path in ESTATICOS:
            return self.estatico(url.path)
        rota = ROTAS.get((metodo, url.path))
        if not rota:
            return self.enviar(404, {"erro": "Página não encontrada."})
        nome, nivel = rota

        self.consulta = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.corpo = {}
        if metodo == "POST":
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self.enviar(415, {"erro": "Tipo de pedido não aceito."})
            try:
                tamanho = int(self.headers.get("Content-Length") or 0)
                if tamanho > 1_000_000:
                    return self.enviar(413, {"erro": "Pedido grande demais."})
                self.corpo = json.loads(self.rfile.read(tamanho) or b"{}")
                if not isinstance(self.corpo, dict):
                    raise ValueError
            except ValueError:
                return self.enviar(400, {"erro": "Pedido inválido."})

        with self.server.trava:
            self.loja = self.server.loja
            self.token, self.usuario = self.sessao()
            if nivel and not self.usuario:
                return self.enviar(401, {"erro": "Faça login para continuar."})
            if self.usuario and self.usuario["trocar_senha"] and nome not in LIVRES_NA_TROCA and nivel:
                return self.enviar(403, {"erro": "Crie uma nova senha antes de continuar.", "codigo": "trocar_senha"})
            if nivel == "admin" and self.usuario["perfil"] != "admin":
                return self.enviar(403, {"erro": "Apenas administradores podem fazer isso."})
            try:
                resposta = getattr(self, nome)()
            except ErroNegocio as e:
                return self.enviar(400, {"erro": str(e)})
            except Exception:
                traceback.print_exc()
                return self.enviar(500, {"erro": "Algo deu errado no sistema. Tente de novo."})
        self.enviar(200, resposta, self.cabecalhos)

    def r_status(self):
        return {"dica_login": self.loja.senha_inicial_ativa(), "pagamentos": PAGAMENTOS}

    def r_login(self):
        u = self.loja.autenticar(self.corpo.get("login", ""), self.corpo.get("senha", ""))
        token = secrets.token_urlsafe(32)
        self.server.sessoes[token] = {"login": u["login"], "ts": time.time()}
        self.cabecalhos.append(("Set-Cookie", f"sessao={token}; HttpOnly; SameSite=Strict; Path=/"))
        return u

    def r_logout(self):
        self.server.sessoes.pop(self.token, None)
        self.cabecalhos.append(("Set-Cookie", "sessao=; Max-Age=0; Path=/"))
        return {"ok": True}

    def r_eu(self):
        return self.usuario

    def r_trocar_senha(self):
        self.loja.trocar_senha(self.usuario["login"], str(self.corpo.get("atual", "")), str(self.corpo.get("nova", "")))
        return {"ok": True}

    def r_produtos(self):
        return self.loja.listar_produtos()

    def r_produto_novo(self):
        c = self.corpo
        return self.loja.cadastrar_produto(c.get("nome", ""), c.get("preco", ""), c.get("quantidade", 0), c.get("minimo", 5))

    def r_produto_editar(self):
        c = self.corpo
        return self.loja.editar_produto(c.get("id"), c.get("nome", ""), c.get("preco", ""), c.get("minimo", 0))

    def r_produto_repor(self):
        return self.loja.repor_estoque(self.corpo.get("id"), self.corpo.get("quantidade"))

    def r_venda_nova(self):
        c = self.corpo
        itens = c.get("itens")
        if not isinstance(itens, list) or not all(isinstance(i, dict) for i in itens):
            raise ErroNegocio("Pedido inválido.")
        return self.loja.registrar_venda(itens, c.get("desconto", 0), c.get("pagamento", ""), self.usuario["login"])

    def r_vendas(self):
        return self.loja.listar_vendas(self.consulta.get("inicio", ""), self.consulta.get("fim", ""))

    def r_venda_cancelar(self):
        return self.loja.cancelar_venda(self.corpo.get("id"), self.corpo.get("motivo", ""), self.usuario["login"])

    def r_relatorio(self):
        return self.loja.relatorio(self.consulta.get("inicio", ""), self.consulta.get("fim", ""))

    def r_usuarios(self):
        return self.loja.listar_usuarios()

    def r_usuario_novo(self):
        c = self.corpo
        self.loja.criar_usuario(c.get("login", ""), c.get("nome", ""), c.get("perfil", ""), str(c.get("senha", "")))
        return {"ok": True}

    def r_usuario_redefinir(self):
        login = str(self.corpo.get("login", ""))
        nova = self.loja.redefinir_senha(login)
        for t in [t for t, s in self.server.sessoes.items() if s["login"] == login]:
            del self.server.sessoes[t]
        return {"senha_provisoria": nova}


class Servidor(ThreadingHTTPServer):
    def __init__(self, caminho_dados, porta):
        super().__init__(("127.0.0.1", porta), Handler)
        self.porta = self.server_address[1]
        self.loja = Loja(caminho_dados)
        self.sessoes = {}
        self.trava = threading.Lock()


def main():
    url = f"http://localhost:{PORTA}"
    try:
        srv = Servidor(os.path.join(PASTA, "dados.json"), PORTA)
    except OSError:
        print(f"O sistema já parece estar aberto. Abrindo {url} ...")
        webbrowser.open(url)
        return
    except ErroNegocio as e:
        print(f"ERRO: {e}")
        input("Pressione Enter para sair.")
        return
    print(f"Sistema de Estoque e Vendas rodando em {url}")
    print("Deixe esta janela aberta enquanto usa o sistema. Para encerrar, feche-a (ou Ctrl+C).")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()
