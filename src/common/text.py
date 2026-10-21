"""Normalização de texto (DESIGN §3).

TEM de ser usada pelo Downloader (ao indexar) e pela Gateway (ao pesquisar):
se as duas normalizarem de forma diferente, as pesquisas não encontram nada.
"""


def normalize_words(text):
    """Texto livre -> lista de palavras normalizadas.

    TODO: minúsculas, tirar acentos, só tokens com 3+ letras.
    """
    raise NotImplementedError
