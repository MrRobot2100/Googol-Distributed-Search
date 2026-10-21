import re
import unicodedata


def normalize_words(text):
    """Texto livre -> lista de palavras normalizadas.
    Minúsculas, sem acentos, só palavras com 3 ou mais letras.
    """
    text = unicodedata.normalize("NFKD", text.lower())  # "Olá" -> "ola" + acento solto
    text = text.encode("ascii", "ignore").decode("ascii")  # deita fora os acentos soltos
    return re.findall(r"[a-z]{3,}", text)  # só sequências de 3+ letras