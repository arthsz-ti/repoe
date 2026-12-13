"""Carrega uma loja de demonstração com 10 semanas de histórico.

    python manage.py carregar_demo            # cria tudo (apaga dados anteriores)
    python manage.py carregar_demo --semente 7

Todos os nomes, fornecedores e clientes são fictícios.
"""

import math
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from estoque.models import Categoria, Entrega, Fornecedor, Movimento, Produto

FORNECEDORES = [
    ("Distribuidora Serra Azul", 3),
    ("Laticínios Vale Verde", 2),
    ("Hortifrúti Cinturão Verde", 1),
    ("Bebidas Planalto", 4),
    ("Atacado Casa Limpa", 7),
]

# sku, nome, categoria, fornecedor, unidade, custo, preço, vendas/dia, tendência, lote, cenário
PRODUTOS = [
    ("MER-001", "Arroz tipo 1 5 kg", "Mercearia", 0, "un", 21.40, 27.90, 14, 0.0, 10, "repor"),
    ("MER-002", "Feijão carioca 1 kg", "Mercearia", 0, "un", 6.10, 8.49, 18, 0.0, 10, "ok"),
    ("MER-003", "Açúcar refinado 1 kg", "Mercearia", 0, "un", 3.40, 4.99, 10, 0.0, 10, "ok"),
    ("MER-004", "Café torrado 500 g", "Mercearia", 0, "un", 13.90, 18.90, 12, 0.006, 12, "critico"),
    ("MER-005", "Óleo de soja 900 ml", "Mercearia", 0, "un", 5.20, 7.29, 9, 0.0, 20, "ok"),
    ("MER-006", "Macarrão espaguete 500 g", "Mercearia", 0, "un", 3.10, 4.59, 11, 0.0, 20, "ok"),
    ("MER-007", "Farinha de trigo 1 kg", "Mercearia", 0, "un", 3.80, 5.49, 3, 0.0, 10, "excesso"),
    ("MER-008", "Molho de tomate 340 g", "Mercearia", 0, "un", 1.90, 2.99, 8, 0.0, 24, "repor"),
    ("MER-009", "Biscoito recheado 140 g", "Mercearia", 0, "un", 1.70, 2.79, 7, 0.0, 30, "ok"),
    ("LAT-001", "Leite integral 1 L", "Laticínios", 1, "un", 3.90, 5.19, 40, 0.0, 12, "critico"),
    ("LAT-002", "Queijo muçarela", "Laticínios", 1, "kg", 34.00, 44.90, 3.5, 0.0, 1, "ok"),
    (
        "LAT-003",
        "Iogurte morango 170 g",
        "Laticínios",
        1,
        "un",
        1.80,
        2.99,
        9,
        0.012,
        12,
        "ruptura",
    ),
    ("LAT-004", "Manteiga 200 g", "Laticínios", 1, "un", 8.90, 12.90, 4, 0.0, 6, "ok"),
    ("LAT-005", "Requeijão 200 g", "Laticínios", 1, "un", 5.60, 8.49, 5, 0.0, 6, "repor"),
    ("HOR-001", "Banana prata", "Hortifrúti", 2, "kg", 3.90, 6.99, 16, 0.0, 5, "ok"),
    ("HOR-002", "Tomate", "Hortifrúti", 2, "kg", 5.10, 8.99, 12, 0.0, 5, "repor"),
    ("HOR-003", "Batata", "Hortifrúti", 2, "kg", 3.20, 5.99, 10, 0.0, 5, "ok"),
    ("HOR-004", "Alface crespa", "Hortifrúti", 2, "un", 1.60, 3.49, 8, 0.0, 6, "ruptura"),
    ("HOR-005", "Cebola", "Hortifrúti", 2, "kg", 3.10, 5.49, 7, 0.0, 5, "ok"),
    ("BEB-001", "Refrigerante cola 2 L", "Bebidas", 3, "un", 7.40, 10.99, 15, 0.01, 6, "critico"),
    ("BEB-002", "Água mineral 1,5 L", "Bebidas", 3, "un", 1.70, 3.29, 14, 0.008, 6, "ok"),
    ("BEB-003", "Cerveja lata 350 ml", "Bebidas", 3, "un", 2.90, 4.29, 36, 0.0, 12, "repor"),
    (
        "BEB-004",
        "Suco de uva integral 1 L",
        "Bebidas",
        3,
        "un",
        8.10,
        11.90,
        2,
        -0.01,
        6,
        "excesso",
    ),
    ("LIM-001", "Detergente 500 ml", "Limpeza", 4, "un", 1.80, 2.79, 8, 0.0, 24, "ok"),
    ("LIM-002", "Sabão em pó 1,6 kg", "Limpeza", 4, "un", 15.20, 21.90, 3, 0.0, 6, "ok"),
    ("LIM-003", "Papel higiênico 12 rolos", "Limpeza", 4, "un", 13.80, 19.90, 6, 0.0, 8, "repor"),
    ("LIM-004", "Água sanitária 2 L", "Limpeza", 4, "un", 4.10, 6.49, 4, 0.0, 12, "excesso"),
    ("HIG-001", "Creme dental 90 g", "Higiene", 4, "un", 2.80, 4.49, 5, 0.0, 12, "ok"),
    ("HIG-002", "Sabonete 85 g", "Higiene", 4, "un", 1.30, 2.29, 7, 0.0, 12, "ok"),
    ("HIG-003", "Shampoo 350 ml", "Higiene", 4, "un", 9.70, 14.90, 1, 0.0, 6, "excesso"),
]

# fator de movimento por dia da semana (segunda = 0)
SEMANA = [0.85, 0.8, 0.9, 0.95, 1.15, 1.45, 1.0]

CLIENTES = [
    "Ana Paula",
    "Bruno",
    "Carla",
    "Diego",
    "Elisa",
    "Fábio",
    "Gabriela",
    "Hugo",
    "Isabela",
    "João Pedro",
    "Karina",
    "Lucas",
    "Marina",
    "Nelson",
    "Olívia",
    "Paulo",
    "Renata",
    "Sérgio",
    "Tatiane",
    "Vítor",
]
RUAS = [
    "Rua das Palmeiras",
    "Av. dos Ipês",
    "Rua do Comércio",
    "Rua Sete de Setembro",
    "Rua das Acácias",
    "Av. Central",
    "Rua Boa Vista",
    "Rua dos Girassóis",
    "Rua Bela Cintra",
    "Rua das Hortênsias",
]
# Centro aproximado de uma cidade média do interior paulista (coordenadas ilustrativas).
CENTRO = (-23.1857, -46.8978)


def _poisson(rng: random.Random, media: float) -> int:
    if media <= 0:
        return 0
    if media > 30:  # aproximação normal, mais rápida
        return max(0, round(rng.gauss(media, math.sqrt(media))))
    limite, k, p = math.exp(-media), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limite:
            return k
        k += 1


class Command(BaseCommand):
    help = "Apaga os dados e carrega a loja de demonstração."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=70)
        parser.add_argument("--semente", type=int, default=2026)
        parser.add_argument(
            "--sem-usuario", action="store_true", help="não cria o usuário demo/demo1234"
        )

    @transaction.atomic
    def handle(self, *args, dias, semente, sem_usuario, **opcoes):
        rng = random.Random(semente)
        Movimento.objects.all().delete()
        Entrega.objects.all().delete()
        Produto.objects.all().delete()
        Categoria.objects.all().delete()
        Fornecedor.objects.all().delete()

        fornecedores = [
            Fornecedor.objects.create(nome=n, prazo_entrega_dias=p, contato="(11) 4000-0000")
            for n, p in FORNECEDORES
        ]
        categorias = {}
        hoje = timezone.localdate()
        inicio = hoje - timedelta(days=dias)
        movimentos = []

        for sku, nome, cat, forn, un, custo, preco, base, tend, lote, cenario in PRODUTOS:
            if cat not in categorias:
                categorias[cat] = Categoria.objects.create(nome=cat)
            categoria = categorias[cat]
            fornecedor = fornecedores[forn]
            produto = Produto.objects.create(
                sku=sku,
                nome=nome,
                categoria=categoria,
                fornecedor=fornecedor,
                unidade=un,
                custo=Decimal(str(custo)),
                preco=Decimal(str(preco)),
                lote_minimo=Decimal(str(lote)),
            )
            granel = un == "kg"
            saldo = base * (fornecedor.prazo_entrega_dias + 10)
            movimentos.append(self._mov(produto, "E", saldo, inicio, time(7, 0), "saldo inicial"))

            for d in range(dias):
                dia = inicio + timedelta(days=d)
                media = base * (1 + tend) ** d * SEMANA[dia.weekday()]
                vendido = (
                    round(max(rng.gauss(media, media * 0.25), 0), 1)
                    if granel
                    else _poisson(rng, media)
                )
                vendido = min(vendido, saldo)
                if vendido > 0:
                    saldo -= vendido
                    movimentos.append(
                        self._mov(produto, "S", vendido, dia, time(20, 0), "vendas do dia")
                    )
                if rng.random() < 0.02 and saldo > 2:
                    perda = 1 if not granel else round(rng.uniform(0.3, 1.2), 1)
                    saldo -= perda
                    movimentos.append(self._mov(produto, "P", perda, dia, time(19, 0), "avaria"))
                # reposição semanal "no olho", como a loja fazia antes do sistema
                if dia.weekday() == 1 and d < dias - 7:
                    alvo = base * (1 + tend) ** d * (fornecedor.prazo_entrega_dias + 9)
                    if cenario == "excesso":
                        alvo *= 5
                    compra = max(alvo - saldo, 0)
                    if compra > 0:
                        compra = math.ceil(compra / lote) * lote
                        saldo += compra
                        movimentos.append(
                            self._mov(
                                produto,
                                "E",
                                compra,
                                dia,
                                time(8, 0),
                                f"pedido {rng.randint(1000, 9999)}",
                            )
                        )

            alvo_final = self._saldo_do_cenario(
                cenario, base, fornecedor.prazo_entrega_dias, saldo, rng
            )
            if round(alvo_final, 3) != round(saldo, 3):
                movimentos.append(
                    self._mov(
                        produto,
                        "A",
                        alvo_final,
                        hoje - timedelta(days=1),
                        time(21, 0),
                        "inventário",
                    )
                )
                saldo = alvo_final
            produto.saldo = Decimal(str(round(saldo, 3)))
            produto.save(update_fields=["saldo"])

        Movimento.objects.bulk_create(movimentos, batch_size=2000)
        entregas = self._entregas(rng, hoje)

        if not sem_usuario:
            usuario, _ = get_user_model().objects.get_or_create(
                username="demo", defaults={"is_staff": True, "is_superuser": True}
            )
            usuario.set_password("demo1234")
            usuario.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"{len(PRODUTOS)} produtos, {len(movimentos)} movimentos e {entregas} entregas "
                f"carregados ({inicio:%d/%m} a {hoje:%d/%m}). Usuário: demo / demo1234"
            )
        )

    @staticmethod
    def _mov(produto, tipo, quantidade, dia, hora, obs):
        quando = timezone.make_aware(datetime.combine(dia, hora))
        return Movimento(
            produto=produto,
            tipo=tipo,
            data=quando,
            observacao=obs,
            quantidade=Decimal(str(round(quantidade, 3))),
        )

    @staticmethod
    def _saldo_do_cenario(cenario, base, prazo, atual, rng):
        """Ajuste de inventário final para a demonstração mostrar todas as situações."""
        if cenario == "ruptura":
            return 0
        if cenario == "critico":
            return round(base * prazo * rng.uniform(0.35, 0.7))
        if cenario == "repor":
            return round(base * prazo * rng.uniform(1.08, 1.2) + 1)
        if cenario == "excesso":
            return max(atual, base * 90)
        return max(atual, base * (prazo + 6))

    @staticmethod
    def _entregas(rng, hoje):
        total = 0
        for dia in (hoje, hoje + timedelta(days=1)):
            for _ in range(rng.randint(14, 18)):
                lat = CENTRO[0] + rng.uniform(-0.035, 0.035)
                lng = CENTRO[1] + rng.uniform(-0.04, 0.04)
                inicio_janela = rng.choice([None, time(9), time(13), time(16)])
                Entrega.objects.create(
                    cliente=rng.choice(CLIENTES),
                    endereco=f"{rng.choice(RUAS)}, {rng.randint(10, 1500)}",
                    latitude=Decimal(f"{lat:.6f}"),
                    longitude=Decimal(f"{lng:.6f}"),
                    data=dia,
                    peso_kg=Decimal(f"{rng.uniform(2, 18):.1f}"),
                    janela_inicio=inicio_janela,
                    janela_fim=(time(inicio_janela.hour + 3) if inicio_janela else None),
                )
                total += 1
        return total
