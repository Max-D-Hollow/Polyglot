"""Catálogo de idiomas.

Tres códigos por idioma, porque cada motor tiene el suyo:

- `nllb`    código FLORES-200 (motor de traducción)
- `whisper` código ISO-639-1 (reconocimiento de voz) — `None` si Whisper no lo cubre
- `kokoro`  voz integrada de Kokoro — `None` si Kokoro no tiene voz para ese idioma
           (en ese caso el TTS cae a la voz del navegador)

Terminología tomada de las consolas de interpretación (Bosch DCN IDESK):
`sala` (floor) es el idioma del orador, `canal` es un idioma de destino.
"""
from __future__ import annotations

from typing import TypedDict


class Language(TypedDict):
    code: str
    es: str
    en: str
    nllb: str
    whisper: str | None
    kokoro: str | None
    rtl: bool


def _l(code: str, es: str, en: str, nllb: str, whisper: str | None = None,
       kokoro: str | None = None, rtl: bool = False) -> Language:
    return {"code": code, "es": es, "en": en, "nllb": nllb,
            "whisper": whisper or code, "kokoro": kokoro, "rtl": rtl}


# Orden: primero los idiomas de conferencia (ONU / UE) y los más usados.
LANGUAGES: tuple[Language, ...] = (
    # ── Idiomas oficiales ONU / UE ───────────────────────────────────────
    _l("es", "Español", "Spanish", "spa_Latn", kokoro="ef_dora"),
    _l("en", "Inglés", "English", "eng_Latn", kokoro="af_heart"),
    _l("fr", "Francés", "French", "fra_Latn", kokoro="ff_siwis"),
    _l("de", "Alemán", "German", "deu_Latn"),
    _l("it", "Italiano", "Italian", "ita_Latn", kokoro="if_sara"),
    _l("pt", "Portugués", "Portuguese", "por_Latn", kokoro="pf_dora"),
    _l("zh", "Chino simplificado", "Chinese (Simplified)", "zho_Hans", "zh", "zf_xiaobei"),
    _l("zh-TW", "Chino tradicional", "Chinese (Traditional)", "zho_Hant", "zh"),
    _l("ar", "Árabe", "Arabic", "arb_Arab", "ar", rtl=True),
    _l("ru", "Ruso", "Russian", "rus_Cyrl", "ru"),
    # ── Resto de la UE ───────────────────────────────────────────────────
    _l("nl", "Neerlandés", "Dutch", "nld_Latn"),
    _l("pl", "Polaco", "Polish", "pol_Latn"),
    _l("ro", "Rumano", "Romanian", "ron_Latn"),
    _l("el", "Griego", "Greek", "ell_Grek", "el"),
    _l("sv", "Sueco", "Swedish", "swe_Latn"),
    _l("da", "Danés", "Danish", "dan_Latn"),
    _l("fi", "Finés", "Finnish", "fin_Latn"),
    _l("cs", "Checo", "Czech", "ces_Latn"),
    _l("sk", "Eslovaco", "Slovak", "slk_Latn"),
    _l("hu", "Húngaro", "Hungarian", "hun_Latn"),
    _l("bg", "Búlgaro", "Bulgarian", "bul_Cyrl"),
    _l("hr", "Croata", "Croatian", "hrv_Latn"),
    _l("sl", "Esloveno", "Slovenian", "slv_Latn"),
    _l("lt", "Lituano", "Lithuanian", "lit_Latn"),
    _l("lv", "Letón", "Latvian", "lvs_Latn"),
    _l("et", "Estonio", "Estonian", "est_Latn"),
    _l("ga", "Irlandés", "Irish", "gle_Latn"),
    _l("mt", "Maltés", "Maltese", "mlt_Latn"),
    _l("ca", "Catalán", "Catalan", "cat_Latn"),
    _l("gl", "Gallego", "Galician", "glg_Latn"),
    _l("eu", "Euskera", "Basque", "eus_Latn"),
    # ── Asia y Pacífico ──────────────────────────────────────────────────
    _l("ja", "Japonés", "Japanese", "jpn_Jpan", "ja"),
    _l("ko", "Coreano", "Korean", "kor_Hang", "ko"),
    _l("hi", "Hindi", "Hindi", "hin_Deva", "hi", "hf_alpha"),
    _l("bn", "Bengalí", "Bengali", "ben_Beng"),
    _l("ta", "Tamil", "Tamil", "tam_Taml"),
    _l("te", "Telugu", "Telugu", "tel_Telu"),
    _l("mr", "Maratí", "Marathi", "mar_Deva"),
    _l("gu", "Guyaratí", "Gujarati", "guj_Gujr"),
    _l("kn", "Canarés", "Kannada", "kan_Knda"),
    _l("ml", "Malayalam", "Malayalam", "mal_Mlym"),
    _l("pa", "Panyabí", "Punjabi", "pan_Guru"),
    _l("ur", "Urdu", "Urdu", "urd_Arab", "ur", rtl=True),
    _l("ne", "Nepalí", "Nepali", "npi_Deva"),
    _l("si", "Cingalés", "Sinhala", "sin_Sinh"),
    _l("id", "Indonesio", "Indonesian", "ind_Latn"),
    _l("ms", "Malayo", "Malay", "zsm_Latn"),
    _l("vi", "Vietnamita", "Vietnamese", "vie_Latn"),
    _l("th", "Tailandés", "Thai", "tha_Thai"),
    _l("tl", "Filipino", "Filipino", "tgl_Latn"),
    _l("km", "Jemer", "Khmer", "khm_Khmr"),
    _l("lo", "Lao", "Lao", "lao_Laoo"),
    _l("my", "Birmano", "Burmese", "mya_Mymr"),
    _l("ceb", "Cebuano", "Cebuano", "ceb_Latn"),
    # ── Oriente Medio / Asia central ─────────────────────────────────────
    _l("tr", "Turco", "Turkish", "tur_Latn"),
    _l("fa", "Persa", "Persian", "pes_Arab", "fa", rtl=True),
    _l("he", "Hebreo", "Hebrew", "heb_Hebr", "he", rtl=True),
    _l("ka", "Georgiano", "Georgian", "kat_Geor"),
    _l("hy", "Armenio", "Armenian", "hye_Armn"),
    _l("az", "Azerí", "Azerbaijani", "azj_Latn"),
    _l("kk", "Kazajo", "Kazakh", "kaz_Cyrl"),
    _l("uz", "Uzbeko", "Uzbek", "uzn_Latn"),
    _l("mn", "Mongol", "Mongolian", "khk_Cyrl"),
    # ── Europa del Este / Balcanes ───────────────────────────────────────
    _l("uk", "Ucraniano", "Ukrainian", "ukr_Cyrl"),
    _l("be", "Bielorruso", "Belarusian", "bel_Cyrl"),
    _l("sr", "Serbio", "Serbian", "srp_Cyrl"),
    _l("bs", "Bosnio", "Bosnian", "bos_Latn"),
    _l("mk", "Macedonio", "Macedonian", "mkd_Cyrl"),
    _l("sq", "Albanés", "Albanian", "als_Latn"),
    # ── África ───────────────────────────────────────────────────────────
    _l("sw", "Suajili", "Swahili", "swh_Latn"),
    _l("am", "Amárico", "Amharic", "amh_Ethi"),
    _l("ha", "Hausa", "Hausa", "hau_Latn"),
    _l("yo", "Yoruba", "Yoruba", "yor_Latn"),
    _l("zu", "Zulú", "Zulu", "zul_Latn"),
    _l("af", "Afrikáans", "Afrikaans", "afr_Latn"),
    # ── Otros ────────────────────────────────────────────────────────────
    _l("is", "Islandés", "Icelandic", "isl_Latn"),
    _l("no", "Noruego", "Norwegian", "nob_Latn"),
    _l("cy", "Galés", "Welsh", "cym_Latn"),
    _l("eo", "Esperanto", "Esperanto", "epo_Latn"),
)

BY_CODE: dict[str, Language] = {lang["code"]: lang for lang in LANGUAGES}

# Idiomas que puede reconocer Whisper → candidatos a idioma de sala
FLOOR_CODES: tuple[str, ...] = tuple(
    lang["code"] for lang in LANGUAGES if lang["whisper"]
)

# Idiomas con traducción directa desde/hacia cualquier otro (NLLB-200)
ALL_CODES: tuple[str, ...] = tuple(lang["code"] for lang in LANGUAGES)


def get(code: str) -> Language:
    lang = BY_CODE.get(code)
    if lang is None:
        raise KeyError(f"idioma desconocido: {code}")
    return lang


def nllb(code: str) -> str:
    return get(code)["nllb"]


def catalog() -> list[dict]:
    """Catálogo serializable para la UI."""
    return [
        {
            "code": lang["code"],
            "es": lang["es"],
            "en": lang["en"],
            "floor": bool(lang["whisper"]),
            "kokoro": lang["kokoro"],
            "rtl": lang["rtl"],
        }
        for lang in LANGUAGES
    ]
