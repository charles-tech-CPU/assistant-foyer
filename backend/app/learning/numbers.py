"""Nombres en lettres (0 a 100), orthographe traditionnelle : « soixante et onze », « quatre-vingts »."""

UNITS = (
    "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize "
    "dix-sept dix-huit dix-neuf"
).split()
TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def in_words(n: int) -> str:
    """71 -> 'soixante et onze', 80 -> 'quatre-vingts', 92 -> 'quatre-vingt-douze'."""
    if not 0 <= n <= 100:
        raise ValueError(f"Nombre hors de 0..100 : {n}")
    if n < 20:
        return UNITS[n]
    if n == 100:
        return "cent"
    tens, unit = divmod(n, 10)
    if tens in (7, 9):  # 70-79 = soixante + 10..19 ; 90-99 = quatre-vingt + 10..19
        base = "soixante" if tens == 7 else "quatre-vingt"
        rest = UNITS[10 + unit]
        return f"{base} et {rest}" if n == 71 else f"{base}-{rest}"
    if tens == 8:
        return "quatre-vingts" if unit == 0 else f"quatre-vingt-{UNITS[unit]}"
    if unit == 0:
        return TENS[tens]
    if unit == 1:
        return f"{TENS[tens]} et un"
    return f"{TENS[tens]}-{UNITS[unit]}"


def spellings(n: int) -> list[str]:
    """Ecritures acceptees : traditionnelle et rectifiee de 1990 (traits d'union partout : 'vingt-et-un')."""
    word = in_words(n)
    reformed = word.replace(" ", "-")
    return [word] if reformed == word else [word, reformed]
