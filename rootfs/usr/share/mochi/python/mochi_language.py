"""The language of the apps: what there is, and what this person has chosen.

The choice is in ~/.config/locale.conf (LANG=fa_IR.UTF-8), and mochi-session reads it at login. Without one it is the system's language, the one from
the installer. Files, LibreOffice, Firefox and all the others follow it as far as somebody has translated them. Mochi's own menus are in English.

There is no Dari of its own in the C library that every Linux is built on: Dari and Persian share one, as they share their apps."""

import locale
import os
import re
import subprocess

FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "locale.conf")
HERE = ("en_US", "fa_IR", "ps_AF")               # the ones to be seen first; the rest is in a list
NO_PACK = ("en", "ps", "uz", "tg", "tk", "ckb", "ky")    # looked up at Fedora 45 on 27 December 2026
CHOICES = (
    ("en_US", "English", "United States"), ("en_GB", "English", "United Kingdom"), ("fa_IR", "فارسی · دری", "Persian and Dari"), ("ps_AF", "پښتو", "Pashto"),
    ("uz_UZ", "Oʻzbekcha", "Uzbek"), ("tg_TJ", "Тоҷикӣ", "Tajik"), ("tk_TM", "Türkmençe", "Turkmen"), ("ur_PK", "اردو", "Urdu"), ("ar_SA", "العربية", "Arabic"),
    ("tr_TR", "Türkçe", "Turkish"), ("ckb_IQ", "کوردیی ناوەندی", "Central Kurdish"), ("hi_IN", "हिन्दी", "Hindi"), ("pa_IN", "ਪੰਜਾਬੀ", "Punjabi"), ("bn_BD", "বাংলা", "Bengali"),
    ("ta_IN", "தமிழ்", "Tamil"), ("te_IN", "తెలుగు", "Telugu"), ("de_DE", "Deutsch", "German"), ("fr_FR", "Français", "French"), ("es_ES", "Español", "Spanish, Spain"),
    ("es_MX", "Español", "Spanish, Mexico"), ("pt_BR", "Português do Brasil", "Portuguese, Brazil"), ("pt_PT", "Português", "Portuguese, Portugal"), ("it_IT", "Italiano", "Italian"),
    ("nl_NL", "Nederlands", "Dutch"), ("pl_PL", "Polski", "Polish"), ("cs_CZ", "Čeština", "Czech"), ("sk_SK", "Slovenčina", "Slovak"), ("hu_HU", "Magyar", "Hungarian"),
    ("ro_RO", "Română", "Romanian"), ("bg_BG", "Български", "Bulgarian"), ("el_GR", "Ελληνικά", "Greek"), ("sr_RS", "Српски", "Serbian"), ("hr_HR", "Hrvatski", "Croatian"),
    ("sl_SI", "Slovenščina", "Slovenian"), ("ru_RU", "Русский", "Russian"), ("uk_UA", "Українська", "Ukrainian"), ("kk_KZ", "Қазақша", "Kazakh"), ("ky_KG", "Кыргызча", "Kyrgyz"),
    ("sv_SE", "Svenska", "Swedish"), ("nb_NO", "Norsk bokmål", "Norwegian"), ("da_DK", "Dansk", "Danish"), ("fi_FI", "Suomi", "Finnish"), ("et_EE", "Eesti", "Estonian"),
    ("lv_LV", "Latviešu", "Latvian"), ("lt_LT", "Lietuvių", "Lithuanian"), ("he_IL", "עברית", "Hebrew"), ("ka_GE", "ქართული", "Georgian"), ("th_TH", "ไทย", "Thai"),
    ("vi_VN", "Tiếng Việt", "Vietnamese"), ("id_ID", "Bahasa Indonesia", "Indonesian"), ("ms_MY", "Bahasa Melayu", "Malay"), ("zh_CN", "简体中文", "Chinese, simplified"),
    ("zh_TW", "繁體中文", "Chinese, traditional"), ("ja_JP", "日本語", "Japanese"), ("ko_KR", "한국어", "Korean"))


def bare(name):
    """fa_IR.UTF-8 -> fa_IR"""
    return re.split(r"[.@]", name or "")[0]


def installed():
    """The ones that this system has, in the order above."""
    try:
        have = {bare(n) for n in subprocess.run(["locale", "-a"], capture_output=True, text=True, timeout=10).stdout.split()}
    except (OSError, subprocess.SubprocessError):
        have = set()
    return [c for c in CHOICES if c[0] in have]


def words(code):
    """How it is called: "فارسی · دری (Persian and Dari)"."""
    for c, own, english in CHOICES:
        if c == code:
            return own if own == english else f"{own} ({english})"
    return code or "English"


def session():
    """What the apps speak now."""
    return bare(os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "en_US")


def chosen():
    """This person's own choice, or ""."""
    try:
        with open(FILE, encoding="utf-8") as fh:
            found = re.search(r"^LANG=\"?([\w.@-]+)", fh.read(), re.M)
    except OSError:
        return ""
    return bare(found[1]) if found else ""


def choose(code):
    """From the next login on. "": the system's language again."""
    if code and code not in [c[0] for c in CHOICES]:
        raise ValueError(code)
    if not code:
        if os.path.exists(FILE):
            os.unlink(FILE)
        return
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE + ".new", "w", encoding="utf-8") as fh:
        fh.write(f"# Chosen in Mochi: Settings > Keyboard & Language > Language\nLANG={code}.UTF-8\n")
    os.replace(FILE + ".new", FILE)


def pack(code):
    """Fedora's package with LibreOffice's words, the spelling and the fonts of a language, or "" where there is none."""
    if code.split("_")[0] in NO_PACK:
        return ""
    return "langpacks-" + {"zh_CN": "zh_CN", "zh_TW": "zh_TW", "pt_BR": "pt_BR", "pt_PT": "pt"}.get(code, code.split("_")[0])


def right_to_left(code):
    return code.split("_")[0] in ("fa", "ps", "ar", "ur", "ckb", "he")


if __name__ == "__main__":
    locale.setlocale(locale.LC_ALL, "")
    print(words(session()), "|", words(chosen()) if chosen() else "the system's")
