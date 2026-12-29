"""Listas fixas usadas pelo gerador: cidades, categorias e marcas.

Ficam fora do gerador para que mudar uma lista não exija mexer na lógica.
"""

# 40 posições de loja em cidades brasileiras reais.
# Coordenadas aproximadas do centro de cada cidade (graus decimais, WGS84).
# Algumas cidades têm mais de uma loja (ex.: São Paulo tem 3).
# A região Sul tem 12 lojas, porque a política de linha da Fase 9
# e o filtro de região do painel dependem de várias lojas lá.
# Campos: (cidade, uf, regiao, latitude, longitude)
CIDADES_LOJAS = [
    # Sul (12)
    ("Curitiba", "PR", "Sul", -25.4284, -49.2733),
    ("Curitiba", "PR", "Sul", -25.4284, -49.2733),
    ("Londrina", "PR", "Sul", -23.3045, -51.1696),
    ("Maringá", "PR", "Sul", -23.4205, -51.9333),
    ("Porto Alegre", "RS", "Sul", -30.0346, -51.2177),
    ("Porto Alegre", "RS", "Sul", -30.0346, -51.2177),
    ("Caxias do Sul", "RS", "Sul", -29.1678, -51.1794),
    ("Pelotas", "RS", "Sul", -31.7654, -52.3376),
    ("Florianópolis", "SC", "Sul", -27.5954, -48.5480),
    ("Joinville", "SC", "Sul", -26.3045, -48.8487),
    ("Blumenau", "SC", "Sul", -26.9194, -49.0661),
    ("Chapecó", "SC", "Sul", -27.1004, -52.6152),
    # Sudeste (14)
    ("São Paulo", "SP", "Sudeste", -23.5505, -46.6333),
    ("São Paulo", "SP", "Sudeste", -23.5505, -46.6333),
    ("São Paulo", "SP", "Sudeste", -23.5505, -46.6333),
    ("Campinas", "SP", "Sudeste", -22.9099, -47.0626),
    ("Ribeirão Preto", "SP", "Sudeste", -21.1775, -47.8103),
    ("Santos", "SP", "Sudeste", -23.9608, -46.3336),
    ("Sorocaba", "SP", "Sudeste", -23.5015, -47.4526),
    ("Rio de Janeiro", "RJ", "Sudeste", -22.9068, -43.1729),
    ("Rio de Janeiro", "RJ", "Sudeste", -22.9068, -43.1729),
    ("Niterói", "RJ", "Sudeste", -22.8832, -43.1034),
    ("Belo Horizonte", "MG", "Sudeste", -19.9167, -43.9345),
    ("Belo Horizonte", "MG", "Sudeste", -19.9167, -43.9345),
    ("Uberlândia", "MG", "Sudeste", -18.9186, -48.2772),
    ("Vitória", "ES", "Sudeste", -20.3155, -40.3128),
    # Nordeste (7)
    ("Salvador", "BA", "Nordeste", -12.9777, -38.5016),
    ("Recife", "PE", "Nordeste", -8.0476, -34.8770),
    ("Fortaleza", "CE", "Nordeste", -3.7319, -38.5267),
    ("São Luís", "MA", "Nordeste", -2.5307, -44.3068),
    ("Natal", "RN", "Nordeste", -5.7945, -35.2110),
    ("João Pessoa", "PB", "Nordeste", -7.1195, -34.8450),
    ("Maceió", "AL", "Nordeste", -9.6658, -35.7353),
    # Centro-Oeste (4)
    ("Brasília", "DF", "Centro-Oeste", -15.7975, -47.8919),
    ("Goiânia", "GO", "Centro-Oeste", -16.6869, -49.2648),
    ("Campo Grande", "MS", "Centro-Oeste", -20.4697, -54.6201),
    ("Cuiabá", "MT", "Centro-Oeste", -15.6014, -56.0979),
    # Norte (3)
    ("Manaus", "AM", "Norte", -3.1190, -60.0217),
    ("Belém", "PA", "Norte", -1.4558, -48.4902),
    ("Porto Velho", "RO", "Norte", -8.7612, -63.9004),
]

# Categorias de produto: tipos de item, tamanhos e faixa de preço (R$).
CATEGORIAS = {
    "Mercearia": {
        "tipos": [
            "Arroz",
            "Feijão",
            "Macarrão",
            "Açúcar",
            "Café",
            "Farinha",
            "Óleo",
            "Molho de tomate",
            "Biscoito",
            "Achocolatado",
        ],
        "tamanhos": ["500 g", "1 kg", "2 kg", "5 kg"],
        "preco": (3.50, 38.00),
    },
    "Bebidas": {
        "tipos": [
            "Refrigerante",
            "Suco",
            "Água mineral",
            "Cerveja",
            "Chá gelado",
            "Energético",
        ],
        "tamanhos": ["350 ml", "600 ml", "1 L", "2 L"],
        "preco": (2.50, 18.00),
    },
    "Laticínios": {
        "tipos": [
            "Leite",
            "Iogurte",
            "Queijo muçarela",
            "Manteiga",
            "Requeijão",
            "Creme de leite",
        ],
        "tamanhos": ["170 g", "200 g", "500 g", "1 L"],
        "preco": (3.00, 45.00),
    },
    "Hortifruti": {
        "tipos": [
            "Banana",
            "Maçã",
            "Tomate",
            "Batata",
            "Cebola",
            "Alface",
            "Cenoura",
            "Laranja",
        ],
        "tamanhos": ["unidade", "500 g", "1 kg", "bandeja"],
        "preco": (1.50, 14.00),
    },
    "Carnes": {
        "tipos": [
            "Peito de frango",
            "Carne moída",
            "Linguiça",
            "Coxa de frango",
            "Alcatra",
            "Costela suína",
        ],
        "tamanhos": ["500 g", "1 kg", "bandeja"],
        "preco": (12.00, 75.00),
    },
    "Padaria": {
        "tipos": ["Pão francês", "Pão de forma", "Bolo", "Torrada", "Pão de queijo"],
        "tamanhos": ["unidade", "300 g", "500 g"],
        "preco": (2.00, 22.00),
    },
    "Limpeza": {
        "tipos": [
            "Detergente",
            "Sabão em pó",
            "Amaciante",
            "Água sanitária",
            "Desinfetante",
            "Esponja",
        ],
        "tamanhos": ["500 ml", "1 L", "2 L", "1 kg"],
        "preco": (2.00, 35.00),
    },
    "Higiene": {
        "tipos": [
            "Sabonete",
            "Shampoo",
            "Creme dental",
            "Papel higiênico",
            "Desodorante",
            "Fio dental",
        ],
        "tamanhos": ["90 g", "200 ml", "350 ml", "12 rolos"],
        "preco": (2.50, 32.00),
    },
    "Congelados": {
        "tipos": [
            "Pizza",
            "Lasanha",
            "Hambúrguer",
            "Batata frita",
            "Sorvete",
            "Nuggets",
        ],
        "tamanhos": ["300 g", "600 g", "1 kg", "1,5 L"],
        "preco": (8.00, 40.00),
    },
    "Pet": {
        "tipos": ["Ração para cães", "Ração para gatos", "Petisco", "Areia sanitária"],
        "tamanhos": ["1 kg", "3 kg", "10 kg"],
        "preco": (9.00, 120.00),
    },
}

# Marcas fictícias (nenhuma marca real, para não confundir com dado verdadeiro).
MARCAS = [
    "Sabiá",
    "Bom Grão",
    "Vale Verde",
    "Serra Azul",
    "Campo Bom",
    "Dona Nina",
    "Pomar Feliz",
    "Rio Claro",
    "Boa Mesa",
    "Três Irmãos",
    "Ponto Certo",
    "Sol Nascente",
]
