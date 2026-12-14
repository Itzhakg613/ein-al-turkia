#!/usr/bin/env python3
"""עין על טורקיה – watches public news for Turkish threats against Israel.

Reads Turkish, English, Hebrew and French news feeds, keeps only items about Turkey and Israel
(or Turkish military moves in the region), sorts them by type and severity with keyword lists,
groups duplicate reports and writes site/data/alerts.json + state/new_items.json.
Standard library only (runs on GitHub Actions).

Run:  python scripts/fetch.py
"""
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.json")
OUT = os.path.join(ROOT, "site", "data", "alerts.json")
NEW = os.path.join(ROOT, "state", "new_items.json")
STORE = os.path.join(ROOT, "state", "items.jsonl")
HIST = os.path.join(ROOT, "site", "data", "history.json")
ARCH = os.path.join(ROOT, "site", "data", "archive.json")

# rhetoric = statements by leaders, military = moves of the Turkish army,
# hostile = concrete hostile acts (trade, airspace, Hamas, courts, flotillas, spies), other = the rest
CATS = ["rhetoric", "military", "hostile", "other"]


def fold(s):
    """Lower-case, no accents, Turkish letters → Latin (İsrail, ISRAİL, israil all match 'israil')."""
    s = (s or "").replace("İ", "i").replace("’", "'").replace("‘", "'").replace("`", "'")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.lower().replace("ı", "i").replace("״", '"').replace("׳", "'")


def F(words):
    return [fold(w) for w in words]


# ---------------------------------------------------------------- who and what
TURKEY = F([
    "turkey", "turkish", "türkiye", "turkiye", "ankara", "istanbul", "erdoğan", "erdogan", "bahçeli", "hakan fidan",
    "türk", "turk'", "mhp", "akp", "ak parti", "tsk", "turquie", "turc", "turque", "turcs", "turques",
    "טורקיה", "טורקי", "טורקית", "טורקים", "ארדואן", "אנקרה", "איסטנבול", "בהצ'לי", "פידאן",
    "تركيا", "التركي", "أردوغان", "أنقرة",
])
ISRAEL = F([
    "israel", "israeli", "israël", "israelien", "israil", "israil'", "siyonist", "zionist", "sioniste",
    "jerusalem", "jérusalem", "kudüs", "al-aqsa", "al aqsa", "aksa", "mescid-i aksa", "tel aviv", "netanyahu",
    "netanyahu'", "yahudi", "jews", "jewish", "juif", "idf", "tsahal", "mossad", "mosad",
    "ישראל", "ירושלים", "ציונ", "יהוד", "צה\"ל", "נתניהו", "אל-אקצא", "הר הבית", "המוסד",
    "إسرائيل", "الاحتلال", "القدس", "الأقصى", "صهيون",
])
# Turkish military moves that matter for Israel even when Israel is not named
REGION = F([
    "syria", "suriye", "syrie", "סוריה", "سوريا", "t4", "tiyas", "hama", "palmyra", "humus", "homs", "damascus", "şam",
    "eastern mediterranean", "doğu akdeniz", "mavi vatan", "cyprus", "kıbrıs", "chypre", "קפריסין", "lebanon", "lübnan",
    "לבנון", "גולן", "golan",
])

LEADERS = {
    "ארדואן": F(["erdoğan", "erdogan", "ארדואן", "أردوغان"]),
    "בהצ'לי": F(["bahçeli", "bahceli", "בהצ'לי", "بهجلي"]),
    "פידאן": F(["hakan fidan", "fidan", "פידאן", "فيدان"]),
    "גולר": F(["yaşar güler", "bakan güler", "defense minister güler", "defence minister güler", "יאשר גולר"]),
    "קאלין": F(["ibrahim kalın", "ibrahim kalin", "קאלין"]),
    "קורטולמוש": F(["kurtulmuş", "kurtulmus", "קורטולמוש"]),
    "ארבקאן": F(["fatih erbakan", "erbakan", "ארבקאן"]),
}

KW = {
    "rhetoric": F([
        # verbs of speech
        "dedi", "açıkladı", "açıklama", "konuştu", "konuşma", "seslendi", "mesaj", "tepki", "uyardı", "tehdit",
        "said", "says", "vows", "vowed", "warns", "warned", "threatens", "threatened", "speech", "remarks", "slams",
        "statement", "rhetoric", "declares", "pledges",
        "אמר", "הצהיר", "נאום", "איים", "מאיים", "הזהיר", "תקף את", "הודיע", "התבטא", "התבטאות",
        "déclare", "affirme", "menace", "discours", "propos",
        # content of threats
        "fetih", "fethi", "fethe", "fethet", "kurtar", "özgür kudüs", "siyonist", "terör devleti", "soykırım", "hitler",
        "hesap sor", "haddini", "conquer", "conquest", "liberate", "liberation of jerusalem", "terror state", "genocide",
        "לכבוש", "כיבוש ירושלים", "לשחרר", "היטלר", "רצח עם", "conquérir", "libérer", "génocide",
    ]),
    "military": F([
        "asker", "askeri", "silahlı kuvvetler", "konuşlan", "tatbikat", "donanma", "savaş gemisi", "fırkateyn", "denizaltı",
        "siha", "iha", "bayraktar", "akıncı", "kızılelma", "hava savunma", "s-400", "f-16", "f-35", "kaan", "füze", "tayfun",
        "milli istihbarat", "savunma sanayi", "hava üssü", "askeri üs",
        "troops", "soldiers", "military", "army", "deploy", "deployment", "drill", "exercise", "navy", "naval", "warship",
        "frigate", "submarine", "drone", "drones", "uav", "air defense", "air defence", "missile", "air base", "military base",
        "fighter jet", "intelligence agency", "radar",
        "צבא", "צבאי", "חיילים", "כוחות", "בסיס", "פריסה", "תרגיל", "צי ", "ספינת מלחמה", "ספינות מלחמה", "פריגטה", "צוללת",
        "כטב\"ם", "רחפן", "מל\"טים", "הגנה אווירית", "טיל", "טילים", "מטוסי קרב", "מכ\"ם",
        "militaire", "armée", "troupes", "soldats", "déploie", "déploiement", "exercice", "marine", "navire de guerre",
        "frégate", "drone", "défense aérienne", "missile", "base aérienne",
    ]),
    "hostile": F([
        "ticaret", "ambargo", "boykot", "hava sahası", "liman", "limanlar", "büyükelçi", "diplomatik ilişki", "yakalama kararı",
        "tutuklama kararı", "uluslararası adalet divanı", "uad", "soykırım davası", "filo", "sumud", "mavi marmara",
        "hamas", "haniye", "casus", "casusluk", "mossad", "yaptırım", "ihracat yasağı", "filosu",
        "trade", "embargo", "boycott", "airspace", "israeli ports", "port calls", "ambassador", "diplomatic ties", "diplomatic relations",
        "arrest warrant", "icj", "genocide case", "flotilla", "hamas", "spy", "spies", "spying", "espionage", "sanction",
        "export ban", "severs ties", "sever ties", "cuts ties",
        "סחר", "אמברגו", "חרם", "מרחב האווירי", "מרחב אווירי", "נמלים", "שגריר", "יחסים דיפלומטיים", "צו מעצר", "בהאג", "להאג",
        "משט", "חמאס", "המוסד", "ריגול", "מרגל", "סנקציות", "ייצוא", "אוניות",
        "commerce", "embargo", "boycott", "espace aérien", "ambassadeur", "relations diplomatiques", "mandat d'arrêt",
        "flottille", "espion", "sanctions",
    ]),
}

# ---------------------------------------------------------------- severity
# 3 = explicit threat of war / conquest / entering Israel, or direct military friction
SEV3 = F([
    "israil ile savas", "israil'le savas", "israil'e savas", "israil'e karsi savas", "savasa gir", "israil'e girer",
    "israil'e gireriz", "israil'e girebiliriz", "israil'e girecegiz", "kudus'u fet", "kudus fethi", "kudus'un fethi",
    "kudus'u kurtar", "kudus'u ozgur", "israil'i vur", "israil'e saldir", "israil'e askeri", "israil ile catisma",
    "israil'le catisma", "turk-israil catisma", "israil'e karsi harekat", "israil'e mudahale",
    "war with israel", "war against israel", "war on israel", "invade israel", "enter israel", "conquer jerusalem",
    "liberate jerusalem", "liberate al-aqsa", "military action against israel", "attack israel", "strike israel",
    "clash with israel", "clash with turkish", "turkish-israeli clash", "military confrontation", "direct confrontation",
    "radar lock", "locked on", "shot down",
    "מלחמה עם ישראל", "מלחמה נגד ישראל", "לפלוש לישראל", "ניכנס לישראל", "להיכנס לישראל", "לכבוש את ירושלים",
    "כיבוש ירושלים", "לשחרר את ירושלים", "עימות צבאי", "עימות ישיר", "התנגשות צבאית", "חיכוך צבאי", "יפלשו", "פלישה טורקית",
    "guerre contre israel", "guerre avec israel", "envahir israel", "entrer en israel", "conquerir jerusalem",
    "liberer jerusalem", "affrontement militaire", "confrontation militaire",
])
SEV3_RE = [re.compile(x) for x in [
    r"israil'e (de |da |bile )?gir(er|eriz|ebiliriz|ecegiz|mek)",
    r"israil'e (de |da )?(savas|harekat|mudahale)",
    r"kudus'u (de |da )?(fethed|kurtar|alacag|geri alac)",
    r"(enter|invade|attack|strike) israel",
    r"(ניכנס|נכנס|ניכנס גם|נפלוש) (גם )?(ל|אל )?ישראל",
]]
SPORT = F(["football", "soccer", "basketball", "futbol", "basketbol", " maç", "maçı", "uefa", "fifa", "euroleague",
           "eurovision", "כדורגל", "כדורסל", "יורוליג", "football", "match amical"])
# 2 = threats, harsh rhetoric, hostile acts, deployments
SEV2 = F([
    "tehdit", "uyardi", "uyari", "siyonist", "teror devleti", "soykirim", "hitler", "haddini", "hesap soracagiz", "intikam",
    "ambargo", "boykot", "hava sahasi", "yakalama karari", "casus", "konuslan", "hava savunma", "filo",
    "threat", "threaten", "warn", "zionist", "terror state", "genocide", "hitler", "embargo", "boycott", "airspace",
    "arrest warrant", "spy", "spies", "espionage", "deploy", "air defense", "air defence", "flotilla", "sever ties", "severs ties", "cuts ties",
    "conquer", "liberate",
    "איום", "איים", "מאיים", "הזהיר", "אזהרה", "היטלר", "רצח עם", "אמברגו", "חרם", "מרחב האווירי", "צו מעצר",
    "ריגול", "מרגל", "פריסה", "הגנה אווירית", "משט", "ניתוק", "מדינת טרור", "משטר ציוני", "הישות הציונית",
    "menace", "avertit", "sioniste", "genocide", "embargo", "boycott", "espace aerien", "mandat d'arret", "espion",
    "deploie", "flottille", "rupture",
])


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def has(text, words):
    for w in words:
        if w.isascii() and len(w) <= 4 and w.replace("-", "").isalnum():
            if re.search(r"(?<![\w'])" + re.escape(w) + r"s?(?![\w])", text):
                return True
        elif w in text:
            return True
    return False


def count(text, words):
    return sum(1 for w in words if has(text, [w]))


def classify(title, summary, turkish_source=False, hint=None):
    """Returns (cat, sev) or (None, 0) when the item is not about Turkey and Israel."""
    text = fold(title + " " + summary)
    t = fold(title)
    il = has(text, ISRAEL)
    # Turkish media write about Israel all day: keep only what involves Turkey itself, or an explicit threat
    tr = has(text, TURKEY) or (turkish_source and has(text, SEV3))
    scores = {c: count(t, KW[c]) * 2 + count(text, KW[c]) for c in ("rhetoric", "military", "hostile")}
    if hint in scores:
        scores[hint] += 2
    if not tr or has(text, SPORT):
        return None, 0
    if not il:
        # Turkish army moves next to Israel (Syria, East-Med, Cyprus) are kept even if Israel is not named
        if not (scores["military"] >= 2 and has(text, REGION)):
            return None, 0
    leader = any(has(text, w) for w in LEADERS.values())
    if leader:
        scores["rhetoric"] += 2
    best = max(("hostile", "military", "rhetoric"), key=lambda c: scores[c])
    if scores[best] < 2:
        best = "other"
    if has(text, SEV3) or any(r.search(text) for r in SEV3_RE):
        sev = 3
    elif has(text, SEV2):
        sev = 2
    else:
        sev = 1
    if best == "hostile" and il:
        sev = max(sev, 2)  # a concrete hostile act is never "background"
    return best, sev


# where it happens / what it is about (Hebrew key → names in the page's i18n.js)
PLACES = {
    "ירושלים": F(["kudüs", "jerusalem", "jérusalem", "al-aqsa", "al aqsa", "mescid-i aksa", "aksa", "ירושלים", "הר הבית",
                  "אל-אקצא", "القدس", "الأقصى"]),
    "סוריה": F(["suriye", "syria", "syrie", "סוריה", "سوريا", "t4", "tiyas", "palmyra", "hama", "humus", "homs", "şam",
                "damascus", "דמשק"]),
    "עזה": F(["gazze", "gaza", "עזה", "غزة"]),
    "לבנון": F(["lübnan", "lebanon", "liban", "לבנון", "لبنان"]),
    "מזרח הים התיכון": F(["doğu akdeniz", "eastern mediterranean", "méditerranée orientale", "mavi vatan", "מזרח הים התיכון"]),
    "קפריסין": F(["kıbrıs", "cyprus", "chypre", "קפריסין", "قبرص"]),
    "יהודה ושומרון": F(["batı şeria", "west bank", "cisjordanie", "יהודה ושומרון", "הגדה המערבית", "الضفة"]),
    "אזרבייג׳ן": F(["azerbaycan", "azerbaijan", "azerbaïdjan", "אזרבייג'ן"]),
}


def tag_item(it):
    text = fold(it["title"] + " " + it.get("summary", ""))
    it["actors"] = [name for name, words in LEADERS.items() if has(text, words)]
    it["country"] = next((name for name, words in PLACES.items() if has(text, words)), "")
    it.pop("who", None)


# ---------------------------------------------------------------- threat index (method v1 – keep fixed!)
# Every event (a group of duplicate reports) earns points; a day's points become an index 0–100.
# Changing these numbers breaks comparisons with the past: if you must, raise METHOD and say so on the site.
METHOD = "v1"
W_SEV = {1: 1, 2: 4, 3: 12}
W_CAT = {"military": 1.5, "hostile": 1.3, "rhetoric": 1.0, "other": 0.5}
W_LEADER = 1.3           # a named leader (Erdoğan, Bahçeli, Fidan…) weighs more than an anonymous voice
K_INDEX = 80             # index = 100 × (1 − e^(−points / K))


def event_points(sev, cat, has_leader, n_sources):
    cov = 1 + 0.15 * min(max(n_sources, 1) - 1, 6)   # echoed by more media = more weight, capped
    return W_SEV.get(sev, 1) * W_CAT.get(cat, 0.5) * (W_LEADER if has_leader else 1) * cov


def to_index(points):
    import math
    return round(100 * (1 - math.exp(-points / K_INDEX)))


# ---------------------------------------------------------------- feeds
def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm_title(t):
    t = re.sub(r"\s+[-–|]\s+[^-–|]{2,40}$", "", t)
    t = re.sub(r"[^\w\s]", "", fold(t))
    return re.sub(r"\s+", " ", t).strip()


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:  # noqa: BLE001
        pass
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:  # noqa: BLE001
        return None


def local(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def child_text(el, name):
    for c in el:
        if local(c.tag) == name:
            return (c.text or "").strip()
    return ""


def parse_feed(data):
    root = ET.fromstring(data)
    items = []
    for el in root.iter():
        tag = local(el.tag)
        if tag == "item":
            src = ""
            for c in el:
                if local(c.tag) == "source":
                    src = (c.text or "").strip()
            items.append({
                "title": strip_html(child_text(el, "title")),
                "link": child_text(el, "link"),
                "published": child_text(el, "pubDate") or child_text(el, "date"),
                "summary": strip_html(child_text(el, "description")),
                "source": src,
            })
        elif tag == "entry":
            link = ""
            for c in el:
                if local(c.tag) == "link" and c.get("rel", "alternate") == "alternate" and c.get("href"):
                    link = c.get("href")
                    break
            items.append({
                "title": strip_html(child_text(el, "title")),
                "link": link,
                "published": child_text(el, "published") or child_text(el, "updated"),
                "summary": strip_html(child_text(el, "summary") or child_text(el, "content")),
                "source": "",
            })
    return items


UA = "Mozilla/5.0 (compatible; EinAlTurkiaBot/1.0; +https://github.com)"


def fetch(url):
    last = None
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "application/rss+xml, application/xml, text/xml, */*"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2)
    raise last


def make_id(link, title):
    return hashlib.sha1(((link or "") + "|" + norm_title(title)).encode("utf-8")).hexdigest()[:14]


# ---------------------------------------------------------------- grouping duplicates
STOP = {"the", "and", "for", "with", "from", "after", "over", "into", "that", "this", "says", "said", "amid",
        "les", "des", "une", "dans", "pour", "par", "sur", "avec", "ile", "icin", "bir", "olarak", "dedi", "gibi",
        "של", "על", "את", "עם", "לא", "כי", "גם", "אחרי", "בין", "היום"}


def tokens(title):
    out = set()
    for w in re.findall(r"\w+", fold(title)):
        if len(w) < 3 or w in STOP or w.isdigit():
            continue
        if "֐" <= w[0] <= "׿" and w[0] in "הובלמשכ" and len(w) > 3:
            w = w[1:]
        out.add(w[:7])  # crude stem: Turkish suffixes
    return out


def group_items(items):
    items = sorted(items, key=lambda i: i["published"])
    toks = [tokens(i["title"]) for i in items]
    times = [parse_date(i["published"]) for i in items]
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a in range(len(items)):
        if len(toks[a]) < 3:
            continue
        for b in range(a + 1, len(items)):
            if times[b] - times[a] > timedelta(hours=36):
                break
            if len(toks[b]) < 3:
                continue
            inter = len(toks[a] & toks[b])
            if inter >= 3 and inter / len(toks[a] | toks[b]) >= 0.42:
                parent[find(b)] = find(a)

    groups = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)
    for members in groups.values():
        head = sorted(members, key=lambda m: (-m["sev"], bool(m.get("bias")), m.get("lang") != "he", m["published"]))[0]
        sev = max(m["sev"] for m in members)
        for m in members:
            m["grp"] = head["id"]
            m["n"] = len({x["source"] for x in members})
            m["gsev"] = sev


# ---------------------------------------------------------------- daily history (trend chart)
IL_OFFSET = timedelta(hours=2)


def il_day(iso):
    return (parse_date(iso) + IL_OFFSET).strftime("%Y-%m-%d")


def update_history(items, now, keep_days):
    """Per Israel-time day: counts, points and the threat index. Days older than the stored window are frozen
    and kept forever, so the index can be compared over months and years."""
    hist = {"days": {}}
    if os.path.exists(HIST):
        try:
            with open(HIST, encoding="utf-8") as f:
                hist = json.load(f)
        except Exception:  # noqa: BLE001
            pass
    first_full = ((now + IL_OFFSET) - timedelta(days=keep_days - 2)).strftime("%Y-%m-%d")
    if items:
        oldest = min(il_day(i["published"]) for i in items)
        first_full = max(first_full, (datetime.strptime(oldest, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d"))
    groups = {}
    for it in items:
        groups.setdefault(it["grp"], []).append(it)
    fresh = {}
    for gid, members in groups.items():
        head = next((m for m in members if m["id"] == gid), members[0])
        first = min(m["published"] for m in members)
        d = il_day(first)
        if d < first_full:
            continue
        sev = max(m["sev"] for m in members)
        actors = sorted({a for m in members for a in m.get("actors", [])})
        places = {m.get("country") for m in members if m.get("country")}
        n = len({m["source"] for m in members})
        pts = event_points(sev, head["cat"], bool(actors), n)
        day = fresh.setdefault(d, {"cat": {}, "sev3": {}, "sev": {"1": 0, "2": 0, "3": 0}, "actors": {}, "countries": {},
                                   "reports": 0, "parts": {}, "lead": {}, "score": 0.0})
        day["cat"][head["cat"]] = day["cat"].get(head["cat"], 0) + 1
        day["sev"][str(sev)] += 1
        if sev == 3:
            day["sev3"][head["cat"]] = day["sev3"].get(head["cat"], 0) + 1
        for a in actors:
            day["actors"][a] = day["actors"].get(a, 0) + 1
            day["lead"][a] = round(day["lead"].get(a, 0) + pts / len(actors), 1)
        for p in places:
            day["countries"][p] = day["countries"].get(p, 0) + 1
        day["reports"] += len(members)
        day["parts"][head["cat"]] = round(day["parts"].get(head["cat"], 0) + pts, 1)
        day["score"] += pts
    for d, day in fresh.items():
        day["score"] = round(day["score"], 1)
        day["idx"] = to_index(day["score"])
    # days inside the window with no event at all still count: index 0
    d = datetime.strptime(first_full, "%Y-%m-%d")
    today = (now + IL_OFFSET).strftime("%Y-%m-%d")
    while d.strftime("%Y-%m-%d") <= today:
        fresh.setdefault(d.strftime("%Y-%m-%d"), {"cat": {}, "sev3": {}, "sev": {"1": 0, "2": 0, "3": 0}, "actors": {},
                                                  "countries": {}, "reports": 0, "parts": {}, "lead": {}, "score": 0,
                                                  "idx": 0})
        d += timedelta(days=1)
    for d in [d for d in hist["days"] if d >= first_full]:
        del hist["days"][d]
    hist["days"].update(fresh)
    hist["days"] = dict(sorted(hist["days"].items()))
    hist["method"] = {"v": METHOD, "sev": W_SEV, "cat": W_CAT, "leader": W_LEADER, "k": K_INDEX}
    hist.setdefault("since", next(iter(hist["days"]), today))
    hist["updated"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(HIST, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- main
STATE_SOURCES = {}


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    for name in cfg.get("state_sources", []):
        STATE_SOURCES[fold(name)] = "state"
    for name in cfg.get("hostile_sources", []):
        STATE_SOURCES[fold(name)] = "hostile"
    now = datetime.now(timezone.utc)
    keep_days = int(cfg.get("keep_days", 30))
    cutoff = now - timedelta(days=keep_days)

    first_run = not os.path.exists(STORE)
    old = []
    if not first_run:
        with open(STORE, encoding="utf-8") as f:
            old = [json.loads(line) for line in f if line.strip()]
    items = {it["id"]: it for it in old}
    seen_titles = {norm_title(it["title"]) for it in items.values()}

    new_ids, ok_feeds = [], 0
    for feed in cfg["feeds"]:
        try:
            entries = parse_feed(fetch(feed["url"]))
            ok_feeds += 1
        except Exception as e:  # noqa: BLE001
            log(f"[feed failed] {feed['name']}: {e}")
            continue
        added = 0
        is_google = "news.google.com" in feed["url"]
        for e in entries:
            title = e["title"]
            if not title or len(title) < 12:
                continue
            nt = norm_title(title)
            if nt in seen_titles:
                continue
            pub = parse_date(e["published"]) or now
            if pub < cutoff or pub > now + timedelta(hours=2):
                continue
            source = e["source"] or feed["name"]
            if source in cfg.get("block_sources", []):
                continue
            summary = "" if is_google else e["summary"][:400]
            turkish = feed.get("lang") == "tr"
            cat, sev = classify(title, summary, turkish, feed.get("cat"))
            if not cat:
                continue
            if is_google:
                title = re.sub(r"\s+-\s+[^-]{2,60}$", "", title)
            link = e["link"]
            if not link.startswith(("https://", "http://")):
                continue
            iid = make_id(link, title)
            if iid in items:
                continue
            items[iid] = {
                "id": iid, "title": title[:300], "summary": summary[:260], "link": link, "source": source[:60],
                "published": pub.strftime("%Y-%m-%dT%H:%M:%SZ"), "found": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "cat": cat, "sev": sev, "lang": feed.get("lang", ""),
            }
            if turkish:
                items[iid]["trmedia"] = True
            bias = feed.get("bias") or STATE_SOURCES.get(fold(source))
            if bias:
                items[iid]["bias"] = bias
            if feed.get("cat"):
                items[iid]["hint"] = feed["cat"]
            seen_titles.add(nt)
            new_ids.append(iid)
            added += 1
        log(f"[feed ok] {feed['name']}: {len(entries)} entries, {added} new")

    keep = [it for it in items.values() if parse_date(it["published"]) and parse_date(it["published"]) >= cutoff]
    keep.sort(key=lambda it: it["published"], reverse=True)
    keep = keep[: int(cfg.get("max_items", 8000))]
    for it in keep:  # re-sort old items too, so keyword edits apply everywhere
        cat, sev = classify(it["title"], it.get("summary", ""), it.get("trmedia", False), it.get("hint"))
        if cat:
            it["cat"], it["sev"] = cat, sev
        tag_item(it)
    group_items(keep)
    kept_ids = {it["id"] for it in keep}
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    with open(STORE, "w", encoding="utf-8") as f:
        for it in sorted(keep, key=lambda i: (i["published"], i["id"])):
            f.write(json.dumps(it, ensure_ascii=False, separators=(",", ":")) + "\n")

    pub_cut = (now - timedelta(days=int(cfg.get("site_days", 14)))).strftime("%Y-%m-%dT%H:%M:%SZ")
    site_items = [{k: v for k, v in it.items() if k not in ("found", "hint", "tr")}
                  for it in keep if it["published"] >= pub_cut][: int(cfg.get("site_max_items", 1500))]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": stamp, "feeds_ok": ok_feeds, "feeds_total": len(cfg["feeds"]),
                   "count": len(site_items), "items": site_items}, f, ensure_ascii=False, separators=(",", ":"))

    # search archive: everything kept (30 days), loaded only when someone searches
    arch = []
    for it in keep:
        a = {k: v for k, v in it.items() if k not in ("found", "hint", "tr", "n", "gsev")}
        if a.get("summary"):
            a["summary"] = a["summary"][:220]
        for k in ("actors", "country", "bias"):
            if not a.get(k):
                a.pop(k, None)
        arch.append(a)
    with open(ARCH, "w", encoding="utf-8") as f:
        json.dump({"updated": stamp, "days": keep_days, "count": len(arch), "items": arch},
                  f, ensure_ascii=False, separators=(",", ":"))

    update_history(keep, now, keep_days)

    os.makedirs(os.path.dirname(NEW), exist_ok=True)
    with open(NEW, "w", encoding="utf-8") as f:
        json.dump({"first_run": first_run, "ids": [i for i in new_ids if i in kept_ids]}, f)

    log(f"done: {ok_feeds}/{len(cfg['feeds'])} feeds ok, {len(new_ids)} new, {len(keep)} stored, "
        f"{len(site_items)} on site, first_run={first_run}")
    if ok_feeds == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
