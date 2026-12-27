# repõe · estoque que avisa

**Controle de estoque para pequeno varejo que prevê a demanda e diz o que comprar, quanto e de quem, antes de o produto faltar.**

[![CI](https://github.com/arthsz-ti/repoe/actions/workflows/ci.yml/badge.svg)](https://github.com/arthsz-ti/repoe/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB)
![Django](https://img.shields.io/badge/django-5.2-0C4B33)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)

<p align="center"><img src="docs/painel.png" alt="Painel do Repõe" width="880"></p>

Em loja pequena, o estoque vive em planilha ou na memória de quem faz o pedido. O resultado
é conhecido: falta o que mais vende e sobra o que encalha. O **Repõe** registra entradas e
saídas, aprende o ritmo de venda de cada produto e transforma isso em uma **lista de compra
por fornecedor**, já arredondada para o lote que o fornecedor vende.

## Funcionalidades

- **Previsão de demanda por produto** (suavização exponencial de Holt: nível + tendência)
- **Ponto de pedido e estoque de segurança** calculados com o prazo de cada fornecedor e o nível de serviço desejado
- **Situação de cada produto**: em falta, crítico (acaba antes do pedido chegar), repor, OK, excesso e sem giro
- **Lista de compra** agrupada por fornecedor, com custo estimado e exportação para CSV (abre direto no Excel)
- **Pedido pronto para o fornecedor**: o texto com as quantidades, para copiar ou abrir no WhatsApp
- **Calculadora de preço**: do custo, imposto, cartão, despesa e lucro sai o preço de venda, e para onde vai cada real
- **Etiquetas de gôndola** em folha A4, com código de barras Code 128 do SKU
- **Dinheiro parado**: produtos com estoque para meses
- **Registro de movimentos** (entrada, venda, perda, ajuste de inventário) sem recarregar a página, com HTMX
- **API REST** completa com autenticação por token, incluindo as **entregas do dia**, consumidas pelo projeto [Rotas](https://github.com/arthsz-ti/rotas-entrega)
- Saldo sempre consistente: cada movimento atualiza o estoque na mesma transação, com bloqueio de linha

| Produtos | Detalhe do produto |
|---|---|
| ![Produtos](docs/produtos.png) | ![Produto](docs/produto.png) |

| Calculadora de preço | Etiquetas |
|---|---|
| ![Calculadora de preço](docs/preco.png) | ![Etiquetas](docs/etiquetas.png) |

## Como o cálculo funciona

```
demanda/dia        = previsão de Holt sobre as vendas diárias das últimas 8 semanas
estoque segurança  = z(95%) × desvio dos erros de previsão × √prazo do fornecedor
ponto de pedido    = demanda prevista durante o prazo + estoque de segurança
estoque máximo     = ponto de pedido + demanda prevista para o ciclo de compra (7 dias)
comprar            = estoque máximo − saldo, arredondado para cima no lote mínimo
```

| Situação | Regra |
|---|---|
| Em falta | saldo ≤ 0 |
| Crítico | saldo menor que a demanda do prazo: acaba antes de o pedido chegar |
| Repor | saldo ≤ ponto de pedido |
| Excesso | cobertura maior que 4 × (prazo + ciclo) e maior que 45 dias |
| Sem giro | nenhuma venda na janela analisada |

O preço de venda divide o custo pelo que sobra depois das porcentagens, porque imposto, cartão,
despesa e lucro são cobrados sobre o preço, e não sobre o custo:

```
preço = custo ÷ (1 − (imposto + cartão + despesa + lucro))
R$ 42,00 ÷ (1 − 40%) = R$ 70,00      somar 40% ao custo daria R$ 58,80 e comeria o lucro
```

O motor fica em [`estoque/reposicao.py`](estoque/reposicao.py), em funções puras e sem banco
de dados, coberto por testes com resultados conhecidos. Janela, nível de serviço e ciclo de
compra são configuráveis por variável de ambiente.

## Rodando

### Com Docker (Postgres + Gunicorn)

```bash
git clone https://github.com/arthsz-ti/repoe.git
cd repoe
docker compose up --build -d
docker compose exec web python manage.py carregar_demo
```

Acesse http://localhost:8000 com **demo / demo1234**.

### Local (SQLite)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py carregar_demo        # 30 produtos, 10 semanas de histórico, entregas do dia
python manage.py runserver
```

## API

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/produtos/` | produtos com saldo, custo e preço |
| GET | `/api/produtos/{sku}/reposicao/` | previsão, ponto de pedido, situação e sugestão |
| GET | `/api/compras/` | lista de compra sugerida |
| GET, POST | `/api/movimentos/` | lista ou registra entrada, venda, perda ou ajuste |
| GET, PATCH | `/api/entregas/?data=AAAA-MM-DD` | entregas do dia (usadas pelo Rotas) |

```bash
python manage.py drf_create_token demo
curl -H "Authorization: Token <token>" http://localhost:8000/api/produtos/LAT-001/reposicao/
```

```json
{
  "situacao": "critico",
  "demanda_dia": 38.0,
  "estoque_seguranca": 27.3,
  "ponto_pedido": 102.3,
  "cobertura_dias": 0.76,
  "sugestao_compra": "336.000"
}
```

## Testes e qualidade

```bash
pytest          # 52 testes: motor de reposição, preço, etiquetas, saldo, telas, HTMX, API e carga de demonstração
ruff check .
```

O CI roda lint, verificação de migrações pendentes, os testes em **SQLite e PostgreSQL**
e o build da imagem Docker.

## Estrutura

```
config/                 settings por variável de ambiente, URLs
estoque/
├── models.py           Fornecedor, Categoria, Produto, Movimento, Entrega
├── reposicao.py        previsão de demanda e regras de reposição (funções puras)
├── precos.py           do custo ao preço de venda (funções puras)
├── servicos.py         séries de vendas a partir do banco e lista de compra
├── views.py            painel, produtos, detalhe, preço, etiquetas, lista de compra, CSV
├── api.py              Django REST Framework
├── templatetags/       formatação em R$ e mini-gráficos SVG
├── management/         comando carregar_demo
└── tests/
templates/, static/     HTML (Django + HTMX) e CSS próprio, sem framework
```

## Próximos passos

- [ ] Pedido de compra com status (enviado, recebido) e entrada automática no recebimento
- [ ] Sazonalidade semanal na previsão (Holt-Winters)
- [ ] Importação de vendas por CSV

> Loja, fornecedores, clientes e endereços são fictícios.

---

Feito por [Arthur Saraiva](https://github.com/arthsz-ti) · Licença MIT
