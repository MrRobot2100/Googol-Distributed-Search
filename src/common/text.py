import re
import unicodedata


# ---- Elemento A: normalização de palavras ----
def normalize_words(text):
    # normaliza as palavras
    text = unicodedata.normalize("NFKD", text.lower())  # "Olá" -> "ola" + acento solto
    text = text.encode("ascii", "ignore").decode("ascii")  # deita fora os acentos soltos
    return re.findall(r"[a-z]{3,}", text)  # só sequências de 3+ letras