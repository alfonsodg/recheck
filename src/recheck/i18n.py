"""Spanish rendering tables; English is the default and the fallback."""

from __future__ import annotations

SUPPORTED = ("en", "es")

ES = {
    "✅ **TRUE**": "✅ **VERDADERO**",
    "❌ **FALSE**": "❌ **FALSO**",
    "⚠ **MISLEADING**": "⚠ **ENGAÑOSO**",
    "❔ **CANNOT VERIFY**": "❔ **NO VERIFICABLE**",
    "was": "fue",
    "above": "más de",
    "at least": "al menos",
    "below": "menos de",
    "at most": "como máximo",
    "the world": "el mundo",
    "points": "puntos",
    "latest": "último",
    "trillion": "billones",
    "billion": "mil millones",
    "million": "millones",
    "people": "personas",
    "years": "años",
    "current US$": "US$ corrientes",
    "Inflation, consumer prices": "Inflación, precios al consumidor",
    "GDP growth": "Crecimiento del PIB",
    "Unemployment rate": "Tasa de desempleo",
    "Population": "Población",
    "GDP": "PIB",
    "GDP per capita": "PIB per cápita",
    "Life expectancy": "Esperanza de vida",
    "Extreme poverty rate": "Tasa de pobreza extrema",
    "CO2 emissions per capita": "Emisiones de CO2 per cápita",
    "Annual CO2 emissions": "Emisiones anuales de CO2",
    "Share of electricity from renewables": "Electricidad de fuentes renovables",
    "Urban population share": "Población urbana",
    "Homicide rate": "Tasa de homicidios",
    "Child mortality (under 5)": "Mortalidad infantil (menores de 5)",
    "Internet users share": "Usuarios de internet",
    "Electricity generation": "Generación de electricidad",
    "per 100,000": "por 100 000",
    "Claim": "Afirmación",
    "World Bank value for": "Valor del Banco Mundial para",
    "Change": "Cambio",
    "claim": "afirmación",
    "highest": "mayor",
    "lowest": "menor",
    "of": "de",
    "vs": "frente a",
    "Source": "Fuente",
    "Not checked": "No verificado",
    "I could not check this claim": "No pude verificar esta afirmación",
    "Code run in the sandbox": "Código ejecutado en el sandbox",
    "I did not find a claim I can check.": "No encontré una afirmación que pueda verificar.",
    "Article check": "Verificación del artículo",
    "your text": "tu texto",
    "claims checked": "afirmaciones verificadas",
    "I found no claim I can check against open data.": (
        "No encontré afirmaciones que pueda contrastar con datos abiertos."
    ),
    "I could not open that page": "No pude abrir esa página",
    "Paste the article text and I will check it.": "Pega el texto del artículo y lo verificaré.",
    "coverage": (
        "Puedo verificar inflación, PIB, desempleo, población, esperanza de vida, pobreza, "
        "emisiones de CO2, electricidad renovable, población urbana, homicidios, mortalidad "
        "infantil, uso de internet y electricidad de cualquier país, con datos abiertos del "
        "Banco Mundial y Our World in Data."
    ),
}


def normalize(language: object) -> str:
    """Return a supported language code; anything else falls back to English."""
    code = str(language or "").strip().lower()[:2]
    return code if code in SUPPORTED else "en"


def tr(text: str, lang: str) -> str:
    """Translate a known phrase; unknown phrases and English stay unchanged."""
    return ES.get(text, text) if lang == "es" else text
