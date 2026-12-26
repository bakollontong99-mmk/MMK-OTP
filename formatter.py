import html
import re
from datetime import datetime, timedelta, timezone
from config import COPY_OTP_WITH_DASH, MASK_NUMBER, MASK_TEXT, TIMEZONE_OFFSET_HOURS

# Pemetaan nama negara -> (bendera, kode_iso, nama_negara)
COUNTRY_NAME_MAP = {
    "dr of congo": ("🇨🇩", "CD", "DR Congo"),
    "dr congo": ("🇨🇩", "CD", "DR Congo"),
    "democratic republic of congo": ("🇨🇩", "CD", "DR Congo"),
    "democratic republic": ("🇨🇩", "CD", "DR Congo"),
    "drc": ("🇨🇩", "CD", "DR Congo"),
    "congo": ("🇨🇩", "CD", "Congo"),
    "indonesia": ("🇮🇩", "ID", "Indonesia"),
    "malaysia": ("🇲🇾", "MY", "Malaysia"),
    "singapore": ("🇸🇬", "SG", "Singapore"),
    "philippines": ("🇵🇭", "PH", "Philippines"),
    "vietnam": ("🇻🇳", "VN", "Vietnam"),
    "thailand": ("🇹🇭", "TH", "Thailand"),
    "morocco": ("🇲🇦", "MA", "Morocco"),
    "maroc": ("🇲🇦", "MA", "Morocco"),
    "togo": ("🇹🇬", "TG", "Togo"),
    "ivory coast": ("🇨🇮", "CI", "Ivory Coast"),
    "cote d": ("🇨🇮", "CI", "Ivory Coast"),
    "côte d": ("🇨🇮", "CI", "Ivory Coast"),
    "ivorian": ("🇨🇮", "CI", "Ivory Coast"),
    "cameroon": ("🇨🇲", "CM", "Cameroon"),
    "cameroun": ("🇨🇲", "CM", "Cameroon"),
    "senegal": ("🇸🇳", "SN", "Senegal"),
    "nigeria": ("🇳🇬", "NG", "Nigeria"),
    "ghana": ("🇬🇭", "GH", "Ghana"),
    "kenya": ("🇰🇪", "KE", "Kenya"),
    "benin": ("🇧🇯", "BJ", "Benin"),
    "mali": ("🇲🇱", "ML", "Mali"),
    "burkina": ("🇧🇫", "BF", "Burkina Faso"),
    "niger": ("🇳🇪", "NE", "Niger"),
    "guinea": ("🇬🇳", "GN", "Guinea"),
    "algeria": ("🇩🇿", "DZ", "Algeria"),
    "tunisia": ("🇹🇳", "TN", "Tunisia"),
    "libya": ("🇱🇾", "LY", "Libya"),
    "egypt": ("🇪🇬", "EG", "Egypt"),
    "south africa": ("🇿🇦", "ZA", "South Africa"),
    "tanzania": ("🇹🇿", "TZ", "Tanzania"),
    "uganda": ("🇺🇬", "UG", "Uganda"),
    "ethiopia": ("🇪🇹", "ET", "Ethiopia"),
    "angola": ("🇦🇴", "AO", "Angola"),
    "mozambique": ("🇲🇿", "MZ", "Mozambique"),
    "zambia": ("🇿🇲", "ZM", "Zambia"),
    "zimbabwe": ("🇿🇼", "ZW", "Zimbabwe"),
    "madagascar": ("🇲🇬", "MG", "Madagascar"),
    "gabon": ("🇬🇦", "GA", "Gabon"),
    "chad": ("🇹🇩", "TD", "Chad"),
    "mauritania": ("🇲🇷", "MR", "Mauritania"),
    "gambia": ("🇬🇲", "GM", "Gambia"),
    "liberia": ("🇱🇷", "LR", "Liberia"),
    "sierra leone": ("🇸🇱", "SL", "Sierra Leone"),
    "sudan": ("🇸🇩", "SD", "Sudan"),
    "somalia": ("🇸🇴", "SO", "Somalia"),
    "rwanda": ("🇷🇼", "RW", "Rwanda"),
    "burundi": ("🇧🇮", "BI", "Burundi"),
    "india": ("🇮🇳", "IN", "India"),
    "pakistan": ("🇵🇰", "PK", "Pakistan"),
    "bangladesh": ("🇧🇩", "BD", "Bangladesh"),
    "sri lanka": ("🇱🇰", "LK", "Sri Lanka"),
    "nepal": ("🇳🇵", "NP", "Nepal"),
    "cambodia": ("🇰🇭", "KH", "Cambodia"),
    "laos": ("🇱🇦", "LA", "Laos"),
    "myanmar": ("🇲🇲", "MM", "Myanmar"),
    "china": ("🇨🇳", "CN", "China"),
    "hong kong": ("🇭🇰", "HK", "Hong Kong"),
    "taiwan": ("🇹🇼", "TW", "Taiwan"),
    "japan": ("🇯🇵", "JP", "Japan"),
    "south korea": ("🇰🇷", "KR", "South Korea"),
    "korea": ("🇰🇷", "KR", "Korea"),
    "kazakhstan": ("🇰🇿", "KZ", "Kazakhstan"),
    "uzbekistan": ("🇺🇿", "UZ", "Uzbekistan"),
    "kyrgyzstan": ("🇰🇬", "KG", "Kyrgyzstan"),
    "tajikistan": ("🇹🇯", "TJ", "Tajikistan"),
    "azerbaijan": ("🇦🇿", "AZ", "Azerbaijan"),
    "georgia": ("🇬🇪", "GE", "Georgia"),
    "armenia": ("🇦🇲", "AM", "Armenia"),
    "turkey": ("🇹🇷", "TR", "Turkey"),
    "saudi": ("🇸🇦", "SA", "Saudi Arabia"),
    "uae": ("🇦🇪", "AE", "UAE"),
    "emirates": ("🇦🇪", "AE", "UAE"),
    "qatar": ("🇶🇦", "QA", "Qatar"),
    "kuwait": ("🇰🇼", "KW", "Kuwait"),
    "oman": ("🇴🇲", "OM", "Oman"),
    "bahrain": ("🇧🇭", "BH", "Bahrain"),
    "jordan": ("🇯🇴", "JO", "Jordan"),
    "iraq": ("🇮🇶", "IQ", "Iraq"),
    "yemen": ("🇾🇪", "YE", "Yemen"),
    "lebanon": ("🇱🇧", "LB", "Lebanon"),
    "israel": ("🇮🇱", "IL", "Israel"),
    "palestine": ("🇵🇸", "PS", "Palestine"),
    "iran": ("🇮🇷", "IR", "Iran"),
    "afghanistan": ("🇦🇫", "AF", "Afghanistan"),
    "united states": ("🇺🇸", "US", "USA"),
    "usa": ("🇺🇸", "US", "USA"),
    "canada": ("🇨🇦", "CA", "Canada"),
    "mexico": ("🇲🇽", "MX", "Mexico"),
    "brazil": ("🇧🇷", "BR", "Brazil"),
    "argentina": ("🇦🇷", "AR", "Argentina"),
    "colombia": ("🇨🇴", "CO", "Colombia"),
    "chile": ("🇨🇱", "CL", "Chile"),
    "peru": ("🇵🇪", "PE", "Peru"),
    "ecuador": ("🇪🇨", "EC", "Ecuador"),
    "venezuela": ("🇻🇪", "VE", "Venezuela"),
    "bolivia": ("🇧🇴", "BO", "Bolivia"),
    "paraguay": ("🇵🇾", "PY", "Paraguay"),
    "uruguay": ("🇺🇾", "UY", "Uruguay"),
    "guatemala": ("🇬🇹", "GT", "Guatemala"),
    "honduras": ("🇭🇳", "HN", "Honduras"),
    "el salvador": ("🇸🇻", "SV", "El Salvador"),
    "nicaragua": ("🇳🇮", "NI", "Nicaragua"),
    "costa rica": ("🇨🇷", "CR", "Costa Rica"),
    "panama": ("🇵🇦", "PA", "Panama"),
    "dominican": ("🇩🇴", "DO", "Dominican"),
    "haiti": ("🇭🇹", "HT", "Haiti"),
    "jamaica": ("🇯🇲", "JM", "Jamaica"),
    "cuba": ("🇨🇺", "CU", "Cuba"),
    "united kingdom": ("🇬🇧", "UK", "United Kingdom"),
    "uk": ("🇬🇧", "UK", "United Kingdom"),
    "france": ("🇫🇷", "FR", "France"),
    "germany": ("🇩🇪", "DE", "Germany"),
    "netherlands": ("🇳🇱", "NL", "Netherlands"),
    "belgium": ("🇧🇪", "BE", "Belgium"),
    "spain": ("🇪🇸", "ES", "Spain"),
    "italy": ("🇮🇹", "IT", "Italy"),
    "portugal": ("🇵🇹", "PT", "Portugal"),
    "poland": ("🇵🇱", "PL", "Poland"),
    "romania": ("🇷🇴", "RO", "Romania"),
    "ukraine": ("🇺🇦", "UA", "Ukraine"),
    "russia": ("🇷🇺", "RU", "Russia"),
    "belarus": ("🇧🇾", "BY", "Belarus"),
    "sweden": ("🇸🇪", "SE", "Sweden"),
    "norway": ("🇳🇴", "NO", "Norway"),
    "denmark": ("🇩🇰", "DK", "Denmark"),
    "finland": ("🇫🇮", "FI", "Finland"),
    "switzerland": ("🇨🇭", "CH", "Switzerland"),
    "austria": ("🇦🇹", "AT", "Austria"),
    "czech": ("🇨🇿", "CZ", "Czechia"),
    "slovakia": ("🇸🇰", "SK", "Slovakia"),
    "hungary": ("🇭🇺", "HU", "Hungary"),
    "greece": ("🇬🇷", "GR", "Greece"),
    "bulgaria": ("🇧🇬", "BG", "Bulgaria"),
    "serbia": ("🇷🇸", "RS", "Serbia"),
    "croatia": ("🇭🇷", "HR", "Croatia"),
    "ireland": ("🇮🇪", "IE", "Ireland"),
    "latvia": ("🇱🇻", "LV", "Latvia"),
    "lithuania": ("🇱🇹", "LT", "Lithuania"),
    "estonia": ("🇪🇪", "EE", "Estonia"),
    "moldova": ("🇲🇩", "MD", "Moldova"),
    "albania": ("🇦🇱", "AL", "Albania"),
    "australia": ("🇦🇺", "AU", "Australia"),
    "new zealand": ("🇳🇿", "NZ", "New Zealand"),
}

_SORTED_COUNTRY_KEYS = sorted(COUNTRY_NAME_MAP.keys(), key=len, reverse=True)

DIAL_CODE_MAP = {
    "1": ("🇺🇸", "US", "USA"),
    "7": ("🇷🇺", "RU", "Russia"),
    "20": ("🇪🇬", "EG", "Egypt"),
    "27": ("🇿🇦", "ZA", "South Africa"),
    "30": ("🇬🇷", "GR", "Greece"),
    "31": ("🇳🇱", "NL", "Netherlands"),
    "32": ("🇧🇪", "BE", "Belgium"),
    "33": ("🇫🇷", "FR", "France"),
    "34": ("🇪🇸", "ES", "Spain"),
    "36": ("🇭🇺", "HU", "Hungary"),
    "39": ("🇮🇹", "IT", "Italy"),
    "40": ("🇷🇴", "RO", "Romania"),
    "41": ("🇨🇭", "CH", "Switzerland"),
    "43": ("🇦🇹", "AT", "Austria"),
    "44": ("🇬🇧", "UK", "United Kingdom"),
    "45": ("🇩🇰", "DK", "Denmark"),
    "46": ("🇸🇪", "SE", "Sweden"),
    "47": ("🇳🇴", "NO", "Norway"),
    "48": ("🇵🇱", "PL", "Poland"),
    "49": ("🇩🇪", "DE", "Germany"),
    "51": ("🇵🇪", "PE", "Peru"),
    "52": ("🇲🇽", "MX", "Mexico"),
    "53": ("🇨🇺", "CU", "Cuba"),
    "54": ("🇦🇷", "AR", "Argentina"),
    "55": ("🇧🇷", "BR", "Brazil"),
    "56": ("🇨🇱", "CL", "Chile"),
    "57": ("🇨🇴", "CO", "Colombia"),
    "58": ("🇻🇪", "VE", "Venezuela"),
    "60": ("🇲🇾", "MY", "Malaysia"),
    "61": ("🇦🇺", "AU", "Australia"),
    "62": ("🇮🇩", "ID", "Indonesia"),
    "63": ("🇵🇭", "PH", "Philippines"),
    "64": ("🇳🇿", "NZ", "New Zealand"),
    "65": ("🇸🇬", "SG", "Singapore"),
    "66": ("🇹🇭", "TH", "Thailand"),
    "81": ("🇯🇵", "JP", "Japan"),
    "82": ("🇰🇷", "KR", "South Korea"),
    "84": ("🇻🇳", "VN", "Vietnam"),
    "86": ("🇨🇳", "CN", "China"),
    "90": ("🇹🇷", "TR", "Turkey"),
    "91": ("🇮🇳", "IN", "India"),
    "92": ("🇵🇰", "PK", "Pakistan"),
    "93": ("🇦🇫", "AF", "Afghanistan"),
    "94": ("🇱🇰", "LK", "Sri Lanka"),
    "95": ("🇲🇲", "MM", "Myanmar"),
    "98": ("🇮🇷", "IR", "Iran"),
    "211": ("🇸🇸", "SS", "South Sudan"),
    "212": ("🇲🇦", "MA", "Morocco"),
    "213": ("🇩🇿", "DZ", "Algeria"),
    "216": ("🇹🇳", "TN", "Tunisia"),
    "218": ("🇱🇾", "LY", "Libya"),
    "220": ("🇬🇲", "GM", "Gambia"),
    "221": ("🇸🇳", "SN", "Senegal"),
    "222": ("🇲🇷", "MR", "Mauritania"),
    "223": ("🇲🇱", "ML", "Mali"),
    "224": ("🇬🇳", "GN", "Guinea"),
    "225": ("🇨🇮", "CI", "Ivory Coast"),
    "226": ("🇧🇫", "BF", "Burkina Faso"),
    "227": ("🇳🇪", "NE", "Niger"),
    "228": ("🇹🇬", "TG", "Togo"),
    "229": ("🇧🇯", "BJ", "Benin"),
    "230": ("🇲🇺", "MU", "Mauritius"),
    "231": ("🇱🇷", "LR", "Liberia"),
    "232": ("🇸🇱", "SL", "Sierra Leone"),
    "233": ("🇬🇭", "GH", "Ghana"),
    "234": ("🇳🇬", "NG", "Nigeria"),
    "235": ("🇹🇩", "TD", "Chad"),
    "236": ("🇨🇫", "CF", "Central Africa"),
    "237": ("🇨🇲", "CM", "Cameroon"),
    "238": ("🇨🇻", "CV", "Cape Verde"),
    "239": ("🇸🇹", "ST", "Sao Tome"),
    "240": ("🇬🇶", "GQ", "Equatorial Guinea"),
    "241": ("🇬🇦", "GA", "Gabon"),
    "242": ("🇨🇬", "CG", "Congo"),
    "243": ("🇨🇩", "CD", "DR Congo"),
    "244": ("🇦🇴", "AO", "Angola"),
    "245": ("🇬🇼", "GW", "Guinea-Bissau"),
    "248": ("🇸🇨", "SC", "Seychelles"),
    "249": ("🇸🇩", "SD", "Sudan"),
    "250": ("🇷🇼", "RW", "Rwanda"),
    "251": ("🇪🇹", "ET", "Ethiopia"),
    "252": ("🇸🇴", "SO", "Somalia"),
    "253": ("🇩🇯", "DJ", "Djibouti"),
    "254": ("🇰🇪", "KE", "Kenya"),
    "255": ("🇹🇿", "TZ", "Tanzania"),
    "256": ("🇺🇬", "UG", "Uganda"),
    "257": ("🇧🇮", "BI", "Burundi"),
    "258": ("🇲🇿", "MZ", "Mozambique"),
    "260": ("🇿🇲", "ZM", "Zambia"),
    "261": ("🇲🇬", "MG", "Madagascar"),
    "263": ("🇿🇼", "ZW", "Zimbabwe"),
    "264": ("🇳🇦", "NA", "Namibia"),
    "265": ("🇲🇼", "MW", "Malawi"),
    "266": ("🇱🇸", "LS", "Lesotho"),
    "267": ("🇧🇼", "BW", "Botswana"),
    "268": ("🇸🇿", "SZ", "Eswatini"),
    "269": ("🇰🇲", "KM", "Comoros"),
    "351": ("🇵🇹", "PT", "Portugal"),
    "353": ("🇮🇪", "IE", "Ireland"),
    "355": ("🇦🇱", "AL", "Albania"),
    "358": ("🇫🇮", "FI", "Finland"),
    "359": ("🇧🇬", "BG", "Bulgaria"),
    "370": ("🇱🇹", "LT", "Lithuania"),
    "371": ("🇱🇻", "LV", "Latvia"),
    "372": ("🇪🇪", "EE", "Estonia"),
    "373": ("🇲🇩", "MD", "Moldova"),
    "374": ("🇦🇲", "AM", "Armenia"),
    "375": ("🇧🇾", "BY", "Belarus"),
    "380": ("🇺🇦", "UA", "Ukraine"),
    "381": ("🇷🇸", "RS", "Serbia"),
    "385": ("🇭🇷", "HR", "Croatia"),
    "387": ("🇧🇦", "BA", "Bosnia"),
    "420": ("🇨🇿", "CZ", "Czechia"),
    "421": ("🇸🇰", "SK", "Slovakia"),
    "502": ("🇬🇹", "GT", "Guatemala"),
    "503": ("🇸🇻", "SV", "El Salvador"),
    "504": ("🇭🇳", "HN", "Honduras"),
    "505": ("🇳🇮", "NI", "Nicaragua"),
    "506": ("🇨🇷", "CR", "Costa Rica"),
    "507": ("🇵🇦", "PA", "Panama"),
    "509": ("🇭🇹", "HT", "Haiti"),
    "591": ("🇧🇴", "BO", "Bolivia"),
    "593": ("🇪🇨", "EC", "Ecuador"),
    "595": ("🇵🇾", "PY", "Paraguay"),
    "598": ("🇺🇾", "UY", "Uruguay"),
    "852": ("🇭🇰", "HK", "Hong Kong"),
    "855": ("🇰🇭", "KH", "Cambodia"),
    "856": ("🇱🇦", "LA", "Laos"),
    "880": ("🇧🇩", "BD", "Bangladesh"),
    "886": ("🇹🇼", "TW", "Taiwan"),
    "961": ("🇱🇧", "LB", "Lebanon"),
    "962": ("🇯🇴", "JO", "Jordan"),
    "964": ("🇮🇶", "IQ", "Iraq"),
    "965": ("🇰🇼", "KW", "Kuwait"),
    "966": ("🇸🇦", "SA", "Saudi Arabia"),
    "967": ("🇾🇪", "YE", "Yemen"),
    "968": ("🇴🇲", "OM", "Oman"),
    "970": ("🇵🇸", "PS", "Palestine"),
    "971": ("🇦🇪", "AE", "UAE"),
    "972": ("🇮🇱", "IL", "Israel"),
    "973": ("🇧🇭", "BH", "Bahrain"),
    "974": ("🇶🇦", "QA", "Qatar"),
    "977": ("🇳🇵", "NP", "Nepal"),
    "992": ("🇹🇯", "TJ", "Tajikistan"),
    "994": ("🇦🇿", "AZ", "Azerbaijan"),
    "995": ("🇬🇪", "GE", "Georgia"),
    "996": ("🇰🇬", "KG", "Kyrgyzstan"),
    "998": ("🇺🇿", "UZ", "Uzbekistan"),
}

_SORTED_DIAL_CODES = sorted(DIAL_CODE_MAP.keys(), key=len, reverse=True)

SERVICE_TAG_MAP = {
    "whatsapp": "WA",
    "facebook": "FB",
    "meta": "FB",
    "google": "GG",
    "gmail": "GG",
    "telegram": "TG",
    "instagram": "IG",
    "tiktok": "TT",
    "shopee": "SP",
    "tokopedia": "TP",
    "lazada": "LZ",
    "grab": "GR",
    "gojek": "GJ",
    "apple": "AP",
    "microsoft": "MS",
    "amazon": "AM",
    "twitter": "TW",
    "discord": "DC",
    "paypal": "PP",
    "signal": "SG",
    "line": "LN",
    "uber": "UB",
    "viber": "VB",
    "snapchat": "SC",
    "netflix": "NF",
    "yahoo": "YH",
    "imo": "IMO",
    "wechat": "WC",
    "tinder": "TD",
    "binance": "BN",
    "openai": "AI",
}

_LANG_KEYWORDS: dict[str, set[str]] = {
    "French": {
        "votre", "compte", "est", "pour", "ne", "pas", "partagez", "donnez",
        "personne", "appareil", "nouvel", "enregistré", "enregistre",
        "vérification", "verification", "confirmation", "sécurité", "securite",
        "ce", "sera", "de", "sur", "avec", "utilisez", "saisissez", "entrez",
        "connexion", "valide", "valider", "merci",
    },
    "English": {
        "your", "is", "verification", "do", "not", "share", "this", "with",
        "anyone", "account", "login", "security", "confirm", "confirmation",
        "enter", "use", "for", "the", "be", "registered", "new", "device",
        "tap", "link", "never", "give", "valid", "minutes", "one", "time",
        "password", "passcode", "otp", "please", "to", "sign", "in",
    },
    "Indonesian": {
        "kode", "verifikasi", "anda", "kamu", "jangan", "bagikan", "berikan",
        "siapapun", "siapa", "pun", "akun", "masuk", "adalah", "untuk", "ini",
        "rahasia", "berlaku", "menit", "perangkat", "baru", "masukkan", "gunakan",
        "keamanan", "konfirmasi", "terdaftar", "pada", "ke", "orang", "lain",
    },
    "Malay": {
        "kod", "pengesahan", "akaun", "kongsi", "sesiapa", "sila", "masukkan",
        "keselamatan", "peranti", "baharu", "jangan", "berkongsi", "anda",
    },
    "Spanish": {
        "tu", "su", "código", "codigo", "verificación", "verificacion", "para",
        "no", "compartas", "comparta", "nadie", "cuenta", "confirmación",
        "confirmacion", "seguridad", "dispositivo", "nuevo", "es", "este",
        "usa", "ingresa", "introduce", "minutos", "con", "persona",
    },
    "Portuguese": {
        "seu", "sua", "código", "codigo", "verificação", "verificacao", "não",
        "nao", "compartilhe", "ninguém", "ninguem", "conta", "confirmação",
        "confirmacao", "segurança", "seguranca", "dispositivo", "novo", "para",
        "este", "use", "digite", "insira", "com", "aparelho",
    },
    "German": {
        "dein", "ihr", "verifizierungscode", "bestätigungscode", "sicherheitscode",
        "nicht", "teilen", "weitergeben", "konto", "gerät", "gerat", "ist",
        "für", "fur", "niemanden", "diesen", "gib", "bitte", "ein", "und",
    },
    "Italian": {
        "il", "tuo", "codice", "verifica", "conferma", "non", "condividere",
        "nessuno", "sicurezza", "dispositivo", "nuovo", "per", "questo",
        "inserisci", "usa", "con", "del",
    },
    "Turkish": {
        "doğrulama", "dogrulama", "kodunuz", "kodu", "kimseyle", "paylaşmayın",
        "paylasmayin", "hesap", "giriş", "giris", "için", "icin", "güvenlik",
        "guvenlik", "şifre", "sifre", "onay", "kod", "ile",
    },
    "Dutch": {
        "uw", "jouw", "verificatiecode", "bevestigingscode", "deel", "deze",
        "niet", "met", "anderen", "niemand", "voor", "je", "is", "apparaat",
    },
    "Polish": {
        "twój", "twoj", "kod", "weryfikacyjny", "potwierdzający", "nie",
        "udostępniaj", "udostepniaj", "nikomu", "konto", "dla", "ten", "jest",
    },
    "Vietnamese": {
        "mã", "xác", "minh", "của", "bạn", "không", "chia", "sẻ", "tài",
        "khoản", "với", "ai", "nhập", "đăng", "mật", "khẩu",
    },
}

_MONTHS_ID = [
    "", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]


def detect_language(sms_text: str) -> str:
    text = str(sms_text or "").strip()
    if not text:
        return "Unknown"

    if re.search(r"[\u0600-\u06FF]", text):
        return "Arabic"
    if re.search(r"[\u0400-\u04FF]", text):
        return "Russian"
    if re.search(r"[\u3040-\u30FF]", text):
        return "Japanese"
    if re.search(r"[\uAC00-\uD7AF]", text):
        return "Korean"
    if re.search(r"[\u4E00-\u9FFF]", text):
        return "Chinese"
    if re.search(r"[\u0E00-\u0E7F]", text):
        return "Thai"
    if re.search(r"[\u0900-\u097F]", text):
        return "Hindi"
    if re.search(r"[\u0980-\u09FF]", text):
        return "Bengali"
    if re.search(r"[\u0370-\u03FF]", text):
        return "Greek"
    if re.search(r"[\u0590-\u05FF]", text):
        return "Hebrew"
    if re.search(
        r"[ăâđêôơưĂÂĐÊÔƠƯảãạắằẳẵặấầẩẫậẻẽẹếềểễệỉĩịỏõọốồổỗộớờởỡợủũụứừửữựỷỹỵ]",
        text,
    ):
        return "Vietnamese"

    words = re.findall(r"[a-zA-ZÀ-ÿ]+", text.lower())
    if not words:
        return "Unknown"

    scores: dict[str, int] = {}
    for lang, vocab in _LANG_KEYWORDS.items():
        score = sum(1 for w in words if w in vocab)
        if score > 0:
            scores[lang] = score

    if re.search(r"[çéèêëàùûôîïœ]", text.lower()):
        scores["French"] = scores.get("French", 0) + 1
    if re.search(r"[ñ¿¡]", text.lower()):
        scores["Spanish"] = scores.get("Spanish", 0) + 2
    if re.search(r"[ãõ]", text.lower()):
        scores["Portuguese"] = scores.get("Portuguese", 0) + 2
    if re.search(r"[ğşİı]", text):
        scores["Turkish"] = scores.get("Turkish", 0) + 3
    if re.search(r"[äöß]", text.lower()):
        scores["German"] = scores.get("German", 0) + 2

    if scores:
        return max(scores.items(), key=lambda kv: kv[1])[0]
    return "English"


def detect_dial_code(number: str) -> str:
    digits = re.sub(r"\D", "", str(number or ""))
    for prefix in _SORTED_DIAL_CODES:
        if digits.startswith(prefix):
            return prefix
    return digits[:3] if len(digits) >= 3 else digits


def country_info(range_name: str, number: str = "") -> tuple[str, str, str, str]:
    """Mengembalikan (bendera, kode_iso, nama_negara, dial_code)."""
    dial_code = detect_dial_code(number)
    value = (range_name or "").lower()
    for key in _SORTED_COUNTRY_KEYS:
        if key in value:
            flag, iso, cname = COUNTRY_NAME_MAP[key]
            return flag, iso, cname, dial_code

    digits = re.sub(r"\D", "", str(number or ""))
    for prefix in _SORTED_DIAL_CODES:
        if digits.startswith(prefix):
            flag, iso, cname = DIAL_CODE_MAP[prefix]
            return flag, iso, cname, prefix

    return ("🌐", "XX", "Unknown", dial_code)


def detect_service(sender_id: str, sms_text: str) -> tuple[str, str]:
    sender = re.sub(r"\s+", " ", str(sender_id or "Unknown").strip()) or "Unknown"
    low_sender = sender.lower()
    low_sms = str(sms_text or "").lower()

    display_service = sender
    if "whatsapp" in low_sender or "whatsapp" in low_sms:
        if "whatsapp business" in low_sender or "whatsapp business" in low_sms:
            display_service = "WhatsApp Business"
        else:
            display_service = "WhatsApp"
    elif "facebook" in low_sender:
        display_service = "Facebook"

    tag = ""
    for key, short_tag in SERVICE_TAG_MAP.items():
        if key in display_service.lower() or key in low_sender:
            tag = short_tag
            break

    if not tag:
        alnum = re.sub(r"[^A-Za-z0-9]", "", display_service).upper()
        tag = alnum[:4] if alnum else "SMS"

    return display_service, tag


def extract_prefix(number: str, length: int = 6) -> str:
    digits = re.sub(r"\D", "", str(number or ""))
    if not digits:
        return "000000"
    return digits[:length]


def format_prefix_label(number: str, dial_code: str) -> str:
    """Format prefix 6 digit untuk laporan /live, contoh: '+226 783' atau '+62 8125'."""
    prefix6 = extract_prefix(number, 6)
    if dial_code and prefix6.startswith(dial_code) and len(prefix6) > len(dial_code):
        rest = prefix6[len(dial_code):]
        return f"+{dial_code} {rest}"
    return f"+{prefix6}"


def format_number(number: str) -> str:
    digits = re.sub(r"\D", "", str(number or ""))
    if not digits:
        return "Unknown"
    if not MASK_NUMBER:
        return digits
    if len(digits) <= 8:
        return f"{digits[:2]}{MASK_TEXT}{digits[-2:]}" if len(digits) >= 4 else MASK_TEXT
    return f"{digits[:4]}{MASK_TEXT}{digits[-4:]}"


def extract_otp_pair(sms_text: str) -> tuple[str | None, str | None]:
    text = str(sms_text or "").strip()
    if not text:
        return None, None

    separated = re.search(r"\b(\d{3})[-\s](\d{3})\b", text)
    if separated:
        display = f"{separated.group(1)}-{separated.group(2)}"
        clean = f"{separated.group(1)}{separated.group(2)}"
        return display, (display if COPY_OTP_WITH_DASH else clean)

    separated_8 = re.search(r"\b(\d{4})-(\d{4})\b", text)
    if separated_8:
        display = f"{separated_8.group(1)}-{separated_8.group(2)}"
        clean = f"{separated_8.group(1)}{separated_8.group(2)}"
        return display, (display if COPY_OTP_WITH_DASH else clean)

    prefixed = re.search(r"\b[A-Za-z]{1,4}-(\d{4,8})\b", text)
    if prefixed:
        clean = prefixed.group(1)
        display = f"{clean[:3]}-{clean[3:]}" if len(clean) == 6 else clean
        return display, (display if COPY_OTP_WITH_DASH else clean)

    six_digits = re.search(r"(?<!\d)(\d{6})(?!\d)", text)
    if six_digits:
        clean = six_digits.group(1)
        display = f"{clean[:3]}-{clean[3:]}"
        return display, (display if COPY_OTP_WITH_DASH else clean)

    standard = re.search(r"(?<!\d)(\d{4,8})(?!\d)", text)
    if standard:
        clean = standard.group(1)
        return clean, clean

    return None, None


def _build_rich_message(
    country_code: str,
    display_number: str,
    service_tag: str,
    prefix6: str,
    service_name: str,
    language: str,
    country_name: str,
    sms_body: str,
    typed_summary: bool = True,
) -> dict:
    # Susunan header 1 baris (tanpa emote flag & tanpa bold):
    # #WA 2266-𝐌𝐌𝐊𝟵𝟵-7918 #BF
    if typed_summary:
        summary = [
            {"type": "hashtag", "text": f"#{service_tag}", "hashtag": service_tag},
            f" {display_number} ",
            {"type": "hashtag", "text": f"#{country_code}", "hashtag": country_code},
        ]
    else:
        summary = f"#{service_tag} {display_number} #{country_code}"

    sms_clean = re.sub(r"\s+", " ", sms_body).strip() or "-"

    return {
        "blocks": [
            {
                "type": "details",
                "summary": summary,
                "blocks": [
                    {
                        "type": "table",
                        "cells": [
                            [
                                {"text": "Prefix", "align": "left", "valign": "middle"},
                                {"text": prefix6, "align": "left", "valign": "middle"},
                            ],
                            [
                                {"text": "Service", "align": "left", "valign": "middle"},
                                {"text": service_name, "align": "left", "valign": "middle"},
                            ],
                            [
                                {"text": "Language", "align": "left", "valign": "middle"},
                                {"text": language, "align": "left", "valign": "middle"},
                            ],
                            [
                                {"text": "Country", "align": "left", "valign": "middle"},
                                {"text": country_name, "align": "left", "valign": "middle"},
                            ],
                        ],
                        "is_bordered": True,
                    },
                    {
                        "type": "blockquote",
                        "blocks": [
                            {
                                "type": "paragraph",
                                "text": sms_clean,
                            }
                        ],
                    },
                ],
            }
        ]
    }


def _build_html_fallback(
    country_code: str,
    display_number: str,
    service_tag: str,
    prefix6: str,
    service_name: str,
    language: str,
    country_name: str,
    sms_body: str,
) -> str:
    header = (
        f"#{html.escape(service_tag)} {html.escape(display_number)} "
        f"#{html.escape(country_code)}"
    )
    table_lines = [
        f"Prefix   │ {prefix6}",
        f"Service  │ {service_name}",
        f"Language │ {language}",
        f"Country  │ {country_name}",
    ]
    table_html = f"<pre>{html.escape(chr(10).join(table_lines))}</pre>"
    sms_clean = re.sub(r"\s+", " ", sms_body).strip() or "-"
    sms_html = html.escape(sms_clean)
    return f"{header}\n<blockquote expandable>{table_html}\n{sms_html}</blockquote>"


def format_notification(record: dict) -> dict:
    range_name = re.sub(r"\s+", " ", str(record.get("range_name", "")).strip())
    raw_number = str(record.get("number", "")).strip()
    sms_body = str(record.get("sms", "")).strip()
    sender_id = str(record.get("sender_id", "Unknown")).strip()

    flag, country_code, country_name, dial_code = country_info(range_name, raw_number)
    service_name, service_tag = detect_service(sender_id, sms_body)
    prefix6 = extract_prefix(raw_number, 6)
    prefix_label = format_prefix_label(raw_number, dial_code)
    language = detect_language(sms_body)
    display_number = format_number(raw_number)
    otp_display, otp_copy = extract_otp_pair(sms_body)

    rich_typed = _build_rich_message(
        country_code=country_code,
        display_number=display_number,
        service_tag=service_tag,
        prefix6=prefix6,
        service_name=service_name,
        language=language,
        country_name=country_name,
        sms_body=sms_body,
        typed_summary=True,
    )
    rich_plain = _build_rich_message(
        country_code=country_code,
        display_number=display_number,
        service_tag=service_tag,
        prefix6=prefix6,
        service_name=service_name,
        language=language,
        country_name=country_name,
        sms_body=sms_body,
        typed_summary=False,
    )
    html_fallback = _build_html_fallback(
        country_code=country_code,
        display_number=display_number,
        service_tag=service_tag,
        prefix6=prefix6,
        service_name=service_name,
        language=language,
        country_name=country_name,
        sms_body=sms_body,
    )

    return {
        "rich_typed": rich_typed,
        "rich_plain": rich_plain,
        "html_fallback": html_fallback,
        "otp_display": otp_display,
        "otp_copy": otp_copy,
        "sms_body": sms_body,
        "meta": {
            "country_code": country_code,
            "country_name": country_name,
            "flag": flag,
            "dial_code": dial_code,
            "prefix6": prefix6,
            "prefix_label": prefix_label,
            "service_name": service_name,
            "service_tag": service_tag,
        },
    }


def _tz_label() -> str:
    if TIMEZONE_OFFSET_HOURS == 7:
        return "WIB"
    if TIMEZONE_OFFSET_HOURS == 8:
        return "WITA"
    if TIMEZONE_OFFSET_HOURS == 9:
        return "WIT"
    sign = "+" if TIMEZONE_OFFSET_HOURS >= 0 else ""
    return f"UTC{sign}{TIMEZONE_OFFSET_HOURS}"


def _build_live_rich_payload(
    title_block: dict,
    countries: list[dict],
    total_sms: int,
    total_countries: int,
    max_countries: int,
    max_prefixes: int,
    typed_tags: bool,
) -> dict:
    shown_countries = countries[:max_countries]
    hidden_countries = countries[max_countries:]

    # 1. Tabel utama 3 kolom: #BF | Burkina Faso | 176 SMS
    country_cells: list[list[dict]] = []
    for entry in shown_countries:
        cc = entry["country_code"]
        cname = entry["country_name"]
        ctotal = entry["total"]

        tag_cell_text = (
            [{"type": "hashtag", "text": f"#{cc}", "hashtag": cc}]
            if typed_tags
            else f"#{cc}"
        )
        country_cells.append(
            [
                {"text": tag_cell_text, "align": "left", "valign": "middle"},
                {"text": cname, "align": "left", "valign": "middle"},
                {"text": f"{ctotal} SMS", "align": "right", "valign": "middle"},
            ]
        )

    if hidden_countries:
        hidden_sms = sum(c["total"] for c in hidden_countries)
        country_cells.append(
            [
                {"text": "...", "align": "left", "valign": "middle"},
                {"text": f"+{len(hidden_countries)} negara lain", "align": "left", "valign": "middle"},
                {"text": f"{hidden_sms} SMS", "align": "right", "valign": "middle"},
            ]
        )

    # 2. Isi accordion DAFTAR PREFIX (1 blockquote rapi per negara)
    prefix_blocks: list[dict] = []
    for entry in shown_countries:
        flag = entry["flag"]
        cc = entry["country_code"]
        cname = entry["country_name"]
        ctotal = entry["total"]
        prefixes = entry["prefixes"]

        top_prefixes = prefixes[:max_prefixes]
        rest_prefixes = prefixes[max_prefixes:]

        lines = [f"{flag} #{cc} • {cname} ({ctotal} SMS)"]
        for pref_label, cnt in top_prefixes:
            lines.append(f"• {pref_label} — {cnt} SMS")
        if rest_prefixes:
            rest_cnt = sum(c for _, c in rest_prefixes)
            lines.append(f"+{len(rest_prefixes)} prefix lain ({rest_cnt} SMS)")

        prefix_blocks.append(
            {
                "type": "blockquote",
                "blocks": [
                    {
                        "type": "paragraph",
                        "text": "\n".join(lines),
                    }
                ],
            }
        )

    if hidden_countries:
        hidden_sms = sum(c["total"] for c in hidden_countries)
        prefix_blocks.append(
            {
                "type": "paragraph",
                "text": f"+{len(hidden_countries)} negara lainnya ({hidden_sms} SMS)",
            }
        )

    footer_text = f"🔥 TOTAL: {total_sms} SMS • 🌍 {total_countries} Negara"

    return {
        "blocks": [
            title_block,
            {
                "type": "table",
                "cells": country_cells,
                "is_bordered": True,
            },
            {
                "type": "details",
                "summary": "DAFTAR PREFIX",
                "blocks": prefix_blocks,
            },
            {
                "type": "paragraph",
                "text": footer_text,
            },
        ]
    }


def format_live_report(stats: dict, max_countries: int = 20, max_prefixes: int = 12) -> dict:
    """
    Laporan /live v9:
    - Judul rata tengah (center)
    - Tabel utama 3 kolom: #BF | Burkina Faso | 176 SMS
    - Accordion DAFTAR PREFIX di bawah tabel (tertutup saat awal)
    - Tanpa tombol REFRESH
    """
    tz = timezone(timedelta(hours=TIMEZONE_OFFSET_HOURS))
    now = datetime.now(tz)
    date_str = f"{now.day} {_MONTHS_ID[now.month]} {now.year} • {now.strftime('%H:%M')} {_tz_label()}"
    title_text = f"𝐋𝐈𝐕𝐄 𝐓𝐑𝐀𝐅𝐈𝐂 𝐓𝐎𝐃𝐀𝐘 🔝\n📅 {date_str}"

    # Judul rata tengah menggunakan tabel 1 kolom tanpa border
    centered_title_block = {
        "type": "table",
        "cells": [
            [
                {
                    "text": title_text,
                    "align": "center",
                    "valign": "middle",
                }
            ]
        ],
        "is_bordered": False,
    }
    plain_title_block = {
        "type": "paragraph",
        "text": title_text,
    }

    total_sms = int(stats.get("total_sms", 0))
    total_countries = int(stats.get("total_countries", 0))
    countries = stats.get("countries", [])

    if total_sms == 0 or not countries:
        empty_body = "Belum ada trafik SMS yang tercatat hari ini."
        rich_typed_empty = {
            "blocks": [
                centered_title_block,
                {
                    "type": "blockquote",
                    "blocks": [{"type": "paragraph", "text": empty_body}],
                },
                {"type": "paragraph", "text": "🔥 TOTAL: 0 SMS • 🌍 0 Negara"},
            ]
        }
        rich_plain_empty = {
            "blocks": [
                plain_title_block,
                {
                    "type": "blockquote",
                    "blocks": [{"type": "paragraph", "text": empty_body}],
                },
                {"type": "paragraph", "text": "🔥 TOTAL: 0 SMS • 🌍 0 Negara"},
            ]
        }
        html_empty = (
            f"<b>𝐋𝐈𝐕𝐄 𝐓𝐑𝐀𝐅𝐈𝐂 𝐓𝐎𝐃𝐀𝐘 🔝</b>\n"
            f"📅 {html.escape(date_str)}\n\n"
            f"<blockquote>{empty_body}</blockquote>\n\n"
            f"<b>🔥 TOTAL: 0 SMS • 🌍 0 Negara</b>"
        )
        return {
            "rich_typed": rich_typed_empty,
            "rich_plain": rich_plain_empty,
            "html_fallback": html_empty,
        }

    rich_typed = _build_live_rich_payload(
        title_block=centered_title_block,
        countries=countries,
        total_sms=total_sms,
        total_countries=total_countries,
        max_countries=max_countries,
        max_prefixes=max_prefixes,
        typed_tags=True,
    )
    rich_plain = _build_live_rich_payload(
        title_block=plain_title_block,
        countries=countries,
        total_sms=total_sms,
        total_countries=total_countries,
        max_countries=max_countries,
        max_prefixes=max_prefixes,
        typed_tags=False,
    )

    # Fallback HTML jika rich_message suatu saat ditolak Bot API
    shown_countries = countries[:max_countries]
    hidden_countries = countries[max_countries:]
    max_name_len = max((len(c["country_name"]) for c in shown_countries), default=7)
    max_name_len = min(max(max_name_len, 7), 16)

    table_lines: list[str] = []
    prefix_html_chunks: list[str] = ["<b>DAFTAR PREFIX</b>"]
    for entry in shown_countries:
        cc = entry["country_code"]
        cname = entry["country_name"][:max_name_len].ljust(max_name_len)
        ctotal = entry["total"]
        table_lines.append(f"#{cc:<2} │ {cname} │ {ctotal} SMS")

        top_p = entry["prefixes"][:max_prefixes]
        rest_p = entry["prefixes"][max_prefixes:]
        p_lines = [f"{entry['flag']} <b>#{html.escape(cc)} • {html.escape(entry['country_name'])}</b> ({ctotal} SMS)"]
        for pref_label, cnt in top_p:
            p_lines.append(f"• {html.escape(pref_label)} — {cnt} SMS")
        if rest_p:
            rest_cnt = sum(c for _, c in rest_p)
            p_lines.append(f"+{len(rest_p)} prefix lain ({rest_cnt} SMS)")
        prefix_html_chunks.append("\n".join(p_lines))

    if hidden_countries:
        hidden_sms = sum(c["total"] for c in hidden_countries)
        table_lines.append(f"... │ +{len(hidden_countries)} negara lain │ {hidden_sms} SMS")

    footer_text = f"🔥 TOTAL: {total_sms} SMS • 🌍 {total_countries} Negara"
    html_fallback = (
        f"<b>𝐋𝐈𝐕𝐄 𝐓𝐑𝐀𝐅𝐈𝐂 𝐓𝐎𝐃𝐀𝐘 🔝</b>\n"
        f"📅 {html.escape(date_str)}\n\n"
        f"<pre>{html.escape(chr(10).join(table_lines))}</pre>\n"
        f"<blockquote expandable>{chr(10).join(prefix_html_chunks)}</blockquote>\n\n"
        f"<b>{html.escape(footer_text)}</b>"
    )

    return {
        "rich_typed": rich_typed,
        "rich_plain": rich_plain,
        "html_fallback": html_fallback,
    }
