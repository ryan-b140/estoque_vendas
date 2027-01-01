# Estoque e Vendas

Sistema simples de controle de estoque e registro de vendas para pequenos comércios.
Roda no próprio computador, abre no navegador e **não precisa instalar nada além do Python**
(só biblioteca padrão, sem `pip install`).

## O que faz
- Cadastro de produtos (preço, estoque, estoque mínimo) e alerta de estoque baixo
- Tela de venda com busca (Enter adiciona), carrinho, desconto em % e pagamento em um clique
- Baixa automática do estoque; cancelamento de venda devolve os itens
- Relatórios por período: faturamento, ticket médio, formas de pagamento, mais vendidos
- Usuários com perfis (administrador e vendedor)

## Como usar
Requisito: Python 3.9 ou mais novo.

```bash
git clone https://github.com/ryan-b140/estoque-vendas.git
cd estoque-vendas
python servidor.py        # no Windows, também dá para clicar em iniciar.bat
```

O navegador abre em <http://localhost:8765>. Deixe a janela do terminal aberta enquanto usar.

### Primeiro acesso
Usuário `admin`, senha `admin123`. O sistema **obriga a trocar** essa senha no primeiro login.
Depois crie os vendedores na aba *Usuários*.

| Perfil | Pode |
|---|---|
| Administrador | tudo: produtos, estoque, relatórios, cancelar vendas, usuários |
| Vendedor | registrar vendas e consultar produtos |

## Estrutura
```
logica.py      regras de negócio (estoque, vendas, usuários, relatórios)
servidor.py    servidor local (http.server) e API JSON
web/           interface (HTML, CSS e JavaScript puros)
testes.py      testes automáticos
docs/          checklist de conformidade (LGPD, CDC, acessibilidade)
```

## Testes
```bash
python testes.py
```

## Segurança e dados
- O servidor escuta só em `127.0.0.1` (apenas o próprio computador acessa).
- Senhas guardadas com PBKDF2-SHA256 e sal; bloqueio temporário após 5 tentativas erradas.
- Os dados ficam em `dados.json` (criado automaticamente, **ignorado pelo Git**).
  Há uma cópia da gravação anterior em `dados.json.bak`. Faça backup com frequência.
- Não coloque este servidor exposto na internet sem HTTPS e sem revisão de segurança.

## Aviso legal
Este software é um **controle interno e não emite nota fiscal**. O comprovante exibido não tem
valor fiscal. Quem é obrigado a emitir NFC-e/NF-e deve usar um emissor fiscal à parte e confirmar
as regras com um contador. Veja [docs/CONFORMIDADE.md](docs/CONFORMIDADE.md).
Nada aqui é aconselhamento jurídico.

## Contribuindo
Issues e pull requests são bem-vindos. Antes de enviar, rode `python testes.py`.

## Licença
[MIT](LICENSE)
