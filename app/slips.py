"""Fixed slip templates (slipTemplates) and counter communication cards (counterPrompts).

Every patient-facing string comes from these fixed tables. Nothing is
generated or improvised: the slip only restates what the pharmacist
confirmed (counts, timing, food relation, days, quantity given).

REVIEW NOTE: the non-English strings below are prototype translations and must
be reviewed and signed off by the facility pharmacist / a native speaker before
use with patients. `review_status` is shown in the slip footer.
"""

from __future__ import annotations

import html

LANGUAGES = {
    "en": "English",
    "hi": "हिन्दी",
    "or": "ଓଡ଼ିଆ",
    "te": "తెలుగు",
    "mr": "मराठी",
}

SLIP_TEMPLATES: dict[str, dict] = {
    "en": {
        "review_status": "approved-template v1",
        "title": "Medicine Slip", "token": "Token", "medicine": "Medicine",
        "morning": "Morning", "afternoon": "Afternoon", "evening": "Evening", "night": "Night",
        "tablets": "tablet(s)", "days": "Days",
        "before_food": "Before food", "after_food": "After food", "with_food": "With food",
        "unspecified": "As directed by pharmacist",
        "food": "Food", "given": "Given", "short": "Remaining {n} not available today",
        "footer": "Take only as shown above. Keep this slip.",
    },
    "hi": {
        "review_status": "translation pending pharmacist review",
        "title": "दवा पर्ची", "token": "टोकन", "medicine": "दवा",
        "morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम", "night": "रात",
        "tablets": "गोली", "days": "दिन",
        "before_food": "खाने से पहले", "after_food": "खाने के बाद", "with_food": "खाने के साथ",
        "unspecified": "फार्मासिस्ट के निर्देशानुसार",
        "food": "खाना", "given": "दी गई", "short": "बाकी {n} गोली आज उपलब्ध नहीं",
        "footer": "दवा केवल ऊपर बताए अनुसार लें। यह पर्ची संभाल कर रखें।",
    },
    "or": {
        "review_status": "translation pending pharmacist review",
        "title": "ଔଷଧ ସ୍ଲିପ୍", "token": "ଟୋକେନ୍", "medicine": "ଔଷଧ",
        "morning": "ସକାଳ", "afternoon": "ମଧ୍ୟାହ୍ନ", "evening": "ସନ୍ଧ୍ୟା", "night": "ରାତି",
        "tablets": "ଟାବଲେଟ୍", "days": "ଦିନ",
        "before_food": "ଖାଇବା ପୂର୍ବରୁ", "after_food": "ଖାଇବା ପରେ", "with_food": "ଖାଇବା ସହିତ",
        "unspecified": "ଫାର୍ମାସିଷ୍ଟଙ୍କ ନିର୍ଦ୍ଦେଶ ଅନୁଯାୟୀ",
        "food": "ଖାଦ୍ୟ", "given": "ଦିଆଗଲା", "short": "ବାକି {n}ଟି ଆଜି ଉପଲବ୍ଧ ନାହିଁ",
        "footer": "ଉପରେ ଦର୍ଶାଯାଇଥିବା ପରି ହିଁ ଔଷଧ ନିଅନ୍ତୁ। ଏହି ସ୍ଲିପ୍ ରଖନ୍ତୁ।",
    },
    "te": {
        "review_status": "translation pending pharmacist review",
        "title": "మందుల చీటీ", "token": "టోకెన్", "medicine": "మందు",
        "morning": "ఉదయం", "afternoon": "మధ్యాహ్నం", "evening": "సాయంత్రం", "night": "రాత్రి",
        "tablets": "మాత్రలు", "days": "రోజులు",
        "before_food": "భోజనానికి ముందు", "after_food": "భోజనం తర్వాత", "with_food": "భోజనంతో పాటు",
        "unspecified": "ఫార్మసిస్ట్ సూచన ప్రకారం",
        "food": "భోజనం", "given": "ఇచ్చినవి", "short": "మిగిలిన {n} ఈరోజు అందుబాటులో లేవు",
        "footer": "పైన చూపినట్లే మందులు వేసుకోండి. ఈ చీటీని దాచుకోండి.",
    },
    "mr": {
        "review_status": "translation pending pharmacist review",
        "title": "औषध चिठ्ठी", "token": "टोकन", "medicine": "औषध",
        "morning": "सकाळी", "afternoon": "दुपारी", "evening": "संध्याकाळी", "night": "रात्री",
        "tablets": "गोळ्या", "days": "दिवस",
        "before_food": "जेवणापूर्वी", "after_food": "जेवणानंतर", "with_food": "जेवणासोबत",
        "unspecified": "फार्मासिस्टच्या सूचनेनुसार",
        "food": "जेवण", "given": "दिल्या", "short": "उरलेल्या {n} गोळ्या आज उपलब्ध नाहीत",
        "footer": "औषध फक्त वर दाखवल्याप्रमाणे घ्या. ही चिठ्ठी जपून ठेवा.",
    },
}

COUNTER_PROMPTS: dict[str, dict] = {
    "wait": {
        "use": "Queue / preparing",
        "icon": "⏳",
        "en": "Please wait. Your medicines are being prepared.",
        "hi": "कृपया रुकिए। आपकी दवा तैयार हो रही है।",
        "or": "ଦୟାକରି ଅପେକ୍ଷା କରନ୍ତୁ। ଆପଣଙ୍କ ଔଷଧ ପ୍ରସ୍ତୁତ ହେଉଛି।",
        "te": "దయచేసి వేచి ఉండండి. మీ మందులు సిద్ధమవుతున్నాయి.",
        "mr": "कृपया थांबा. तुमची औषधे तयार होत आहेत.",
    },
    "show_prescription": {
        "use": "Unclear speech",
        "icon": "📄",
        "en": "Please show your prescription paper.",
        "hi": "कृपया अपनी डॉक्टर की पर्ची दिखाइए।",
        "or": "ଦୟାକରି ଆପଣଙ୍କ ପ୍ରେସକ୍ରିପସନ୍ ଦେଖାନ୍ତୁ।",
        "te": "దయచేసి మీ ప్రిస్క్రిప్షన్ చూపించండి.",
        "mr": "कृपया तुमची डॉक्टरांची चिठ्ठी दाखवा.",
    },
    "read_screen": {
        "use": "Hard of hearing",
        "icon": "👁",
        "en": "Please read this screen. The pharmacist will point to your medicines.",
        "hi": "कृपया यह स्क्रीन पढ़ें। फार्मासिस्ट आपकी दवा दिखाएंगे।",
        "or": "ଦୟାକରି ଏହି ସ୍କ୍ରିନ୍ ପଢନ୍ତୁ। ଫାର୍ମାସିଷ୍ଟ ଆପଣଙ୍କ ଔଷଧ ଦେଖାଇବେ।",
        "te": "దయచేసి ఈ స్క్రీన్ చదవండి. ఫార్మసిస్ట్ మీ మందులు చూపిస్తారు.",
        "mr": "कृपया ही स्क्रीन वाचा. फार्मासिस्ट तुमची औषधे दाखवतील.",
    },
    "follow_slip": {
        "use": "Dosing question",
        "icon": "📋",
        "en": "Take medicines exactly as shown on your slip. For other questions, ask the doctor.",
        "hi": "दवा पर्ची में दिखाए अनुसार ही लें। अन्य सवाल डॉक्टर से पूछें।",
        "or": "ସ୍ଲିପ୍‌ରେ ଦର୍ଶାଯାଇଥିବା ପରି ଔଷଧ ନିଅନ୍ତୁ। ଅନ୍ୟ ପ୍ରଶ୍ନ ଡାକ୍ତରଙ୍କୁ ପଚାରନ୍ତୁ।",
        "te": "చీటీలో చూపినట్లే మందులు వేసుకోండి. ఇతర ప్రశ్నలు డాక్టర్‌ను అడగండి.",
        "mr": "चिठ्ठीत दाखवल्याप्रमाणेच औषध घ्या. इतर प्रश्न डॉक्टरांना विचारा.",
    },
    "shortage": {
        "use": "Partial supply",
        "icon": "⚠",
        "en": "Some medicine is short today. Please collect the rest later.",
        "hi": "आज कुछ दवा कम है। बाकी दवा बाद में ले जाएं।",
        "or": "ଆଜି କିଛି ଔଷଧ ଅଭାବ। ବାକି ପରେ ନେବେ।",
        "te": "ఈరోజు కొన్ని మందులు తక్కువగా ఉన్నాయి. మిగిలినవి తర్వాత తీసుకోండి.",
        "mr": "आज काही औषध कमी आहे. उरलेले नंतर घ्या.",
    },
    "ready": {
        "use": "Medicines ready",
        "icon": "✅",
        "en": "Your medicines are ready.",
        "hi": "आपकी दवा तैयार है।",
        "or": "ଆପଣଙ୍କ ଔଷଧ ପ୍ରସ୍ତୁତ।",
        "te": "మీ మందులు సిద్ధంగా ఉన్నాయి.",
        "mr": "तुमची औषधे तयार आहेत.",
    },
}

SLOT_ICONS = {"morning": "🌅", "afternoon": "☀️", "evening": "🌇", "night": "🌙"}
FOOD_ICONS = {"before_food": "🍽️⬅", "after_food": "🍽️➡", "with_food": "🍽️", "unspecified": "ℹ️"}
BASE_SLOTS = ["morning", "afternoon", "night"]


def _e(s) -> str:
    return html.escape(str(s))


def _lang(lang: str) -> str:
    return lang if lang in SLIP_TEMPLATES else "en"


def _fmt_dose(d) -> str:
    if d is None:
        return "1"
    if d == 0.5:
        return "½"
    return str(int(d)) if float(d).is_integer() else str(d)


def _slots_for(record: dict) -> list[str]:
    used = {s for it in record["items"] for s in it.get("timing_slots", [])}
    return [s for s in ["morning", "afternoon", "evening", "night"] if s in BASE_SLOTS or s in used]


def slip_data(record: dict, lang: str) -> dict:
    """Structured slip content, filled only from fixed template strings."""
    lang = _lang(lang)
    t = SLIP_TEMPLATES[lang]
    rows = []
    for it in record["items"]:
        rows.append({
            "medicine": f"{it['drug_name']} {it['strength']}",
            "slots": {s: (_fmt_dose(it.get("dose_units")) if s in it["timing_slots"] else "")
                      for s in _slots_for(record)},
            "food": t[it["food_relation"]],
            "days": it["days"],
            "given": it["dispensed_qty"],
            "short_note": t["short"].format(n=it["shortfall_qty"]) if it["shortfall_qty"] else "",
        })
    return {"lang": lang, "template": t, "token": record["token"], "rows": rows,
            "slots": _slots_for(record), "date": record["confirmed_at_iso"][:10]}


SLIP_CSS = """
*{box-sizing:border-box}body{font-family:'Noto Sans','Noto Sans Devanagari','Noto Sans Oriya','Noto Sans Telugu',system-ui,sans-serif;margin:0;padding:16px;background:#fff;color:#111}
.slip{max-width:720px;margin:auto;border:2px solid #111;border-radius:10px;padding:16px}
.slip h1{margin:0;font-size:24px}.slip .meta{display:flex;justify-content:space-between;align-items:baseline;margin:6px 0 12px;font-size:15px}
.slip .tok{font-size:28px;font-weight:800}
table{width:100%;border-collapse:collapse}th,td{border:1.5px solid #111;padding:8px 6px;text-align:center;font-size:16px}
th small,td small{display:block;font-size:11px;color:#555;font-weight:400}
td.med{text-align:left;font-weight:700}td.cnt{font-size:26px;font-weight:800}
.short{color:#a00;font-weight:700;font-size:13px}
.foot{margin-top:12px;font-size:13px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}
.rv{color:#777;font-size:11px}
@media print{body{padding:0}.noprint{display:none}}
"""


def render_slip_html(record: dict, lang: str, standalone: bool = True) -> str:
    d = slip_data(record, lang)
    t, en = d["template"], SLIP_TEMPLATES["en"]
    bi = d["lang"] != "en"

    def lbl(key):
        return f"{_e(t[key])}<small>{_e(en[key])}</small>" if bi else _e(t[key])

    head = "".join(f"<th>{SLOT_ICONS[s]}<br>{lbl(s)}</th>" for s in d["slots"])
    body = ""
    for r in d["rows"]:
        cells = "".join(f"<td class='cnt'>{_e(r['slots'][s]) or '—'}</td>" for s in d["slots"])
        short = f"<div class='short'>{_e(r['short_note'])}</div>" if r["short_note"] else ""
        body += (f"<tr><td class='med'>{_e(r['medicine'])}</td>{cells}"
                 f"<td>{_e(r['food'])}</td><td class='cnt'>{_e(r['days'])}</td>"
                 f"<td>{_e(r['given'])}{short}</td></tr>")
    inner = f"""
<div class="slip" lang="{d['lang']}">
  <h1>{_e(t['title'])}{' / ' + _e(en['title']) if bi else ''}</h1>
  <div class="meta"><span class="tok">{_e(t['token'])} {_e(d['token'].replace('Token ', ''))}</span><span>{_e(d['date'])}</span></div>
  <table>
    <thead><tr><th>{lbl('medicine')}</th>{head}<th>🍽️<br>{lbl('food')}</th><th>{lbl('days')}</th><th>{lbl('given')}</th></tr></thead>
    <tbody>{body}</tbody>
  </table>
  <div class="foot"><span>{_e(t['footer'])}</span><span class="rv">{_e(t['review_status'])} · tokens only, no patient names</span></div>
</div>"""
    if not standalone:
        return inner
    return (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Slip {_e(d['token'])}</title><style>{SLIP_CSS}</style></head><body>"
            f"<p class='noprint'><button onclick='window.print()'>Print</button></p>{inner}</body></html>")


INTERMEDIARY_CSS = """
*{box-sizing:border-box}body{margin:0;background:#000;color:#fff;font-family:'Noto Sans','Noto Sans Devanagari','Noto Sans Oriya','Noto Sans Telugu',system-ui,sans-serif;padding:16px}
.tok{font-size:clamp(40px,9vw,88px);font-weight:900;color:#ffd400;text-align:center;margin:4px 0 16px}
.card{border:4px solid #fff;border-radius:16px;padding:16px;margin:0 auto 16px;max-width:1000px}
.card h2{margin:0 0 12px;font-size:clamp(26px,5vw,44px)}
.slots{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px}
.slot{border-radius:12px;padding:10px;text-align:center;background:#222;font-size:clamp(18px,3.4vw,28px)}
.slot.on{background:#ffd400;color:#000;font-weight:800}.slot .n{font-size:clamp(36px,7vw,64px);font-weight:900;display:block}
.row{display:flex;flex-wrap:wrap;gap:12px;margin-top:12px;font-size:clamp(20px,3.6vw,32px);font-weight:700}
.pill{background:#fff;color:#000;border-radius:999px;padding:6px 18px}.warn{background:#ff4d4d;color:#fff}
.prompt{font-size:clamp(28px,6vw,56px);font-weight:800;text-align:center;line-height:1.3;max-width:1000px;margin:20px auto}
.prompt .ic{font-size:1.4em;display:block}
"""


def render_intermediary_html(record: dict, lang: str, standalone: bool = True) -> str:
    d = slip_data(record, lang)
    t = d["template"]
    cards = ""
    for r, it in zip(d["rows"], record["items"]):
        slots = "".join(
            f"<div class='slot{' on' if r['slots'][s] else ''}'>{SLOT_ICONS[s]} {_e(t[s])}"
            f"<span class='n'>{_e(r['slots'][s]) or '✕'}</span></div>" for s in d["slots"])
        warn = f"<span class='pill warn'>⚠ {_e(r['short_note'])}</span>" if r["short_note"] else ""
        cards += (f"<div class='card'><h2>💊 {_e(r['medicine'])}</h2><div class='slots'>{slots}</div>"
                  f"<div class='row'><span class='pill'>{FOOD_ICONS[it['food_relation']]} {_e(r['food'])}</span>"
                  f"<span class='pill'>📅 {_e(r['days'])} {_e(t['days'])}</span>"
                  f"<span class='pill'>{_e(t['given'])}: {_e(r['given'])}</span>{warn}</div></div>")
    key = "shortage" if any(it["shortfall_qty"] for it in record["items"]) else "ready"
    p = COUNTER_PROMPTS[key]
    inner = (f"<div lang='{d['lang']}'><div class='tok'>{_e(t['token'])} {_e(d['token'].replace('Token ', ''))}</div>"
             f"<div class='prompt'><span class='ic'>{p['icon']}</span>{_e(p[d['lang']])}</div>{cards}</div>")
    if not standalone:
        return inner
    return (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Counter {_e(d['token'])}</title><style>{INTERMEDIARY_CSS}</style></head><body>{inner}</body></html>")


def render_prompt_html(prompt_id: str, lang: str) -> str:
    lang = _lang(lang)
    p = COUNTER_PROMPTS.get(prompt_id)
    if not p:
        raise KeyError(prompt_id)
    sub = f"<div style='font-size:.5em;color:#bbb;margin-top:16px'>{_e(p['en'])}</div>" if lang != "en" else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Counter card</title><style>{INTERMEDIARY_CSS}body{{display:flex;align-items:center;min-height:100vh}}</style></head>"
            f"<body><div class='prompt' lang='{lang}'><span class='ic'>{p['icon']}</span>{_e(p[lang])}{sub}</div></body></html>")
