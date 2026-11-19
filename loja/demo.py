from . import repository as repo
from .database import transaction


# Cada grupo está na mesma posição nas duas pranchas de imagens.
CATALOG = (
    ("T-shirts", "Algodão e símbolos da coleção.", (
        ("T-shirt Lua de Ferro", "T-shirt preta de algodão com uma espada e uma lua em marfim.", 2490, 18),
        ("T-shirt Rosa dos Ventos", "T-shirt verde-oliva com uma rosa dos ventos em marfim.", 2490, 14),
    )),
    ("Bonés", "Bonés bordados com fecho ajustável.", (
        ("Boné Estrela do Norte", "Boné preto de sarja com uma estrela bordada a dourado.", 1950, 12),
        ("Boné Lua de Bronze", "Boné bordeaux com um pequeno crescente bordado a bronze.", 1950, 10),
    )),
    ("Gorros", "Malha canelada com emblemas bordados.", (
        ("Gorro Torre da Vigia", "Gorro antracite de malha com uma torre bordada em cobre.", 1790, 11),
        ("Gorro Estrela de Inverno", "Gorro creme com uma estrela de quatro pontas.", 1790, 9),
    )),
    ("Patches", "Emblemas bordados para coser em tecido.", (
        ("Patch Leão Dourado", "Emblema redondo com um leão dourado sobre fundo vermelho.", 650, 30),
        ("Patch Torre de Bronze", "Emblema quadrado antracite com uma torre em bronze.", 650, 22),
    )),
    ("Playmats", "Tapetes de jogo com rebordo cosido.", (
        ("Playmat Atlas Carmesim", "Tapete de jogo bordeaux com traços de bússola e rebordo cosido.", 2990, 13),
        ("Playmat Cartografia Lunar", "Tapete de jogo preto com linhas de nível em prateado.", 2990, 8),
    )),
    ("Pins", "Pequenos emblemas em metal esmaltado.", (
        ("Pin Lua Rubra", "Lua crescente em esmalte vermelho com contorno dourado.", 790, 24),
        ("Pin Bússola Esmeralda", "Estrela de quatro pontas em metal dourado e esmalte verde.", 790, 20),
    )),
)


def load_demo():
    with transaction():
        if repo.demo_loaded():
            return False

        for position, (name, description, products) in enumerate(CATALOG):
            existing = repo.category_by_name(name)
            if existing and not existing["ativo"]:
                continue
            category_id = existing["id"] if existing else repo.insert_category(name, description, True)
            for variant, (product, details, cents, stock) in enumerate(products):
                if repo.product_by_name(category_id, product) is None:
                    repo.insert_product(category_id, product, details, cents, stock, f"demo-{variant}-{position}", True)

        repo.mark_demo_loaded()
        return True
