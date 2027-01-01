import hashlib
import json
import os
import re
import secrets
import shutil
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PAGAMENTOS = ["Dinheiro", "Pix", "Cartão de débito", "Cartão de crédito"]
PERFIS = ["admin", "vendedor"]
SENHA_INICIAL = "admin123"
LIMITE_VALOR = 10_000_000 * 100


class ErroNegocio(Exception):
    """Erro que pode ser mostrado direto pro usuário."""


def para_centavos(texto):
    t = str(texto).replace("R$", "").replace(" ", "").strip()
    if "," in t or re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", t):
        t = t.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(t)
    except InvalidOperation:
        raise ErroNegocio("Valor inválido. Digite algo como 12,50.")
    if not valor.is_finite() or valor < 0:
        raise ErroNegocio("Valor inválido. Digite algo como 12,50.")
    centavos = int((valor * 100).quantize(Decimal(1), ROUND_HALF_UP))
    if centavos > LIMITE_VALOR:
        raise ErroNegocio("Valor alto demais.")
    return centavos


def formatar(centavos):
    reais, cent = divmod(centavos, 100)
    return "R$ " + f"{reais:,}".replace(",", ".") + f",{cent:02d}"


def inteiro(valor, nome, minimo=0):
    try:
        n = int(str(valor).strip())
    except ValueError:
        raise ErroNegocio(f"{nome} precisa ser um número inteiro.")
    if n < minimo:
        raise ErroNegocio(f"{nome} precisa ser pelo menos {minimo}.")
    if n > 1_000_000:
        raise ErroNegocio(f"{nome} está alto demais.")
    return n


def _hash(senha, sal):
    return hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), 200_000).hex()


def _dia(texto):
    if not texto:
        return None
    try:
        datetime.strptime(texto, "%Y-%m-%d")
    except ValueError:
        raise ErroNegocio("Data inválida.")
    return texto


class Loja:
    def __init__(self, caminho):
        self.caminho = caminho
        self.falhas = {}
        self.d = self._carregar()
        if "admin" not in self.d["usuarios"]:
            self._novo_usuario("admin", "Administrador", "admin", SENHA_INICIAL, provisoria=True)
            self.salvar()

    def _carregar(self):
        vazio = {"produtos": {}, "vendas": [], "usuarios": {}, "prox_produto": 1, "prox_venda": 1}
        if not os.path.exists(self.caminho):
            return vazio
        for arq in (self.caminho, self.caminho + ".bak"):
            try:
                with open(arq, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                continue
        raise ErroNegocio(f"Não consegui ler {self.caminho}. Confira o arquivo (existe uma cópia .bak).")

    def salvar(self):
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(self.caminho):
            shutil.copy2(self.caminho, self.caminho + ".bak")
        os.replace(tmp, self.caminho)

    def _novo_usuario(self, login, nome, perfil, senha, provisoria):
        sal = secrets.token_hex(16)
        self.d["usuarios"][login] = {
            "nome": nome, "perfil": perfil, "sal": sal,
            "hash": _hash(senha, sal), "trocar_senha": provisoria,
        }

    def publico(self, login):
        u = self.d["usuarios"][login]
        return {"login": login, "nome": u["nome"], "perfil": u["perfil"], "trocar_senha": u["trocar_senha"]}

    def senha_inicial_ativa(self):
        u = self.d["usuarios"].get("admin")
        return bool(u) and u["trocar_senha"] and secrets.compare_digest(u["hash"], _hash(SENHA_INICIAL, u["sal"]))

    def autenticar(self, login, senha):
        login = str(login).strip().lower()
        tentativas, ate = self.falhas.get(login, (0, 0))
        if tentativas >= 5 and time.time() < ate:
            raise ErroNegocio("Muitas tentativas erradas. Aguarde 1 minuto e tente de novo.")
        u = self.d["usuarios"].get(login)
        sal = u["sal"] if u else "00" * 16
        confere = secrets.compare_digest(_hash(str(senha), sal), u["hash"] if u else "x")
        if not (u and confere):
            self.falhas[login] = (tentativas + 1, time.time() + 60)
            raise ErroNegocio("Usuário ou senha incorretos.")
        self.falhas.pop(login, None)
        return self.publico(login)

    def trocar_senha(self, login, atual, nova):
        u = self.d["usuarios"][login]
        if not secrets.compare_digest(_hash(str(atual), u["sal"]), u["hash"]):
            raise ErroNegocio("A senha atual está incorreta.")
        if len(nova) < 6:
            raise ErroNegocio("A nova senha precisa ter pelo menos 6 caracteres.")
        if nova == SENHA_INICIAL or nova == atual:
            raise ErroNegocio("Escolha uma senha diferente da anterior.")
        u["sal"] = secrets.token_hex(16)
        u["hash"] = _hash(nova, u["sal"])
        u["trocar_senha"] = False
        self.salvar()

    def criar_usuario(self, login, nome, perfil, senha):
        login = str(login).strip().lower()
        nome = str(nome).strip()
        if not (3 <= len(login) <= 20 and login.isalnum()):
            raise ErroNegocio("Usuário: de 3 a 20 letras ou números, sem espaços.")
        if login in self.d["usuarios"]:
            raise ErroNegocio("Esse usuário já existe.")
        if not nome:
            raise ErroNegocio("Informe o nome da pessoa.")
        if perfil not in PERFIS:
            raise ErroNegocio("Perfil inválido.")
        if len(senha) < 6:
            raise ErroNegocio("A senha provisória precisa ter pelo menos 6 caracteres.")
        self._novo_usuario(login, nome, perfil, senha, provisoria=True)
        self.salvar()

    def redefinir_senha(self, login):
        if login not in self.d["usuarios"]:
            raise ErroNegocio("Usuário não encontrado.")
        provisoria = secrets.token_hex(3)
        self._novo_usuario(login, self.d["usuarios"][login]["nome"],
                           self.d["usuarios"][login]["perfil"], provisoria, provisoria=True)
        self.salvar()
        return provisoria

    def listar_usuarios(self):
        return [self.publico(l) for l in sorted(self.d["usuarios"])]

    def listar_produtos(self):
        return sorted(self.d["produtos"].values(), key=lambda p: p["nome"].lower())

    def _validar_nome(self, nome, ignorar_id=None):
        nome = str(nome).strip()
        if not nome or len(nome) > 60:
            raise ErroNegocio("O nome do produto deve ter de 1 a 60 caracteres.")
        for p in self.d["produtos"].values():
            if p["id"] != ignorar_id and p["nome"].lower() == nome.lower():
                raise ErroNegocio("Já existe um produto com esse nome.")
        return nome

    def _preco(self, texto):
        centavos = para_centavos(texto)
        if centavos == 0:
            raise ErroNegocio("O preço precisa ser maior que zero.")
        return centavos

    def cadastrar_produto(self, nome, preco, quantidade, minimo):
        nome = self._validar_nome(nome)
        pid = str(self.d["prox_produto"])
        self.d["produtos"][pid] = {
            "id": pid, "nome": nome, "preco": self._preco(preco),
            "quantidade": inteiro(quantidade, "Quantidade"), "minimo": inteiro(minimo, "Estoque mínimo"),
        }
        self.d["prox_produto"] += 1
        self.salvar()
        return self.d["produtos"][pid]

    def editar_produto(self, pid, nome, preco, minimo):
        p = self._produto(pid)
        p.update(nome=self._validar_nome(nome, ignorar_id=p["id"]), preco=self._preco(preco),
                 minimo=inteiro(minimo, "Estoque mínimo"))
        self.salvar()
        return p

    def repor_estoque(self, pid, quantidade):
        p = self._produto(pid)
        p["quantidade"] += inteiro(quantidade, "Quantidade", 1)
        self.salvar()
        return p

    def _produto(self, pid):
        p = self.d["produtos"].get(str(pid))
        if not p:
            raise ErroNegocio("Produto não encontrado.")
        return p

    def registrar_venda(self, itens, desconto_pct, pagamento, vendedor):
        if not itens:
            raise ErroNegocio("Adicione ao menos um produto à venda.")
        if pagamento not in PAGAMENTOS:
            raise ErroNegocio("Escolha a forma de pagamento.")
        try:
            pct = Decimal(str(desconto_pct or 0).replace(",", "."))
        except InvalidOperation:
            raise ErroNegocio("Desconto inválido.")
        if not pct.is_finite() or not 0 <= pct <= 100:
            raise ErroNegocio("O desconto precisa estar entre 0% e 100%.")

        pedido = {}
        for item in itens:
            p = self._produto(item.get("produto_id"))
            pedido[p["id"]] = pedido.get(p["id"], 0) + inteiro(item.get("quantidade"), "Quantidade", 1)

        linhas, subtotal = [], 0
        for pid, qtd in pedido.items():
            p = self.d["produtos"][pid]
            if p["quantidade"] < qtd:
                raise ErroNegocio(f"Estoque insuficiente de {p['nome']} (restam {p['quantidade']}).")
            total = p["preco"] * qtd
            subtotal += total
            linhas.append({"produto_id": pid, "nome": p["nome"], "quantidade": qtd,
                           "preco_unitario": p["preco"], "total": total})

        desconto = int((Decimal(subtotal) * pct / 100).quantize(Decimal(1), ROUND_HALF_UP))
        for pid, qtd in pedido.items():
            self.d["produtos"][pid]["quantidade"] -= qtd

        venda = {
            "id": self.d["prox_venda"], "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "itens": linhas, "subtotal": subtotal, "desconto": desconto,
            "total": subtotal - desconto, "pagamento": pagamento,
            "vendedor": vendedor, "status": "concluida",
        }
        self.d["prox_venda"] += 1
        self.d["vendas"].append(venda)
        self.salvar()
        return venda

    def cancelar_venda(self, vid, motivo, por):
        motivo = str(motivo).strip()
        if not motivo:
            raise ErroNegocio("Informe o motivo do cancelamento.")
        venda = next((v for v in self.d["vendas"] if v["id"] == inteiro(vid, "Venda", 1)), None)
        if not venda:
            raise ErroNegocio("Venda não encontrada.")
        if venda["status"] == "cancelada":
            raise ErroNegocio("Essa venda já foi cancelada.")
        for i in venda["itens"]:
            self.d["produtos"][i["produto_id"]]["quantidade"] += i["quantidade"]
        venda.update(status="cancelada", motivo=motivo, cancelada_por=por,
                     cancelada_em=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.salvar()
        return venda

    def listar_vendas(self, inicio="", fim=""):
        inicio, fim = _dia(inicio), _dia(fim)
        return [v for v in reversed(self.d["vendas"])
                if (not inicio or v["data"][:10] >= inicio) and (not fim or v["data"][:10] <= fim)]

    def relatorio(self, inicio="", fim=""):
        todas = self.listar_vendas(inicio, fim)
        ok = [v for v in todas if v["status"] == "concluida"]
        faturamento = sum(v["total"] for v in ok)
        por_pagamento, ranking = {}, {}
        for v in ok:
            por_pagamento[v["pagamento"]] = por_pagamento.get(v["pagamento"], 0) + v["total"]
            for i in v["itens"]:
                r = ranking.setdefault(i["nome"], {"nome": i["nome"], "quantidade": 0, "total": 0})
                r["quantidade"] += i["quantidade"]
                r["total"] += i["total"]
        produtos = self.listar_produtos()
        return {
            "qtd_vendas": len(ok),
            "canceladas": len(todas) - len(ok),
            "faturamento": faturamento,
            "descontos": sum(v["desconto"] for v in ok),
            "ticket_medio": faturamento // len(ok) if ok else 0,
            "por_pagamento": por_pagamento,
            "mais_vendidos": sorted(ranking.values(), key=lambda r: r["quantidade"], reverse=True)[:10],
            "valor_estoque": sum(p["preco"] * p["quantidade"] for p in produtos),
            "estoque_baixo": [p for p in produtos if p["quantidade"] <= p["minimo"]],
        }
