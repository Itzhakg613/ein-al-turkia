#!/usr/bin/env python3
"""עין על טורקיה – immediate alerts for serious threats.

For every new event at or above alerts.min_severity (config.json) it sends:
  • a push notification to the phone through ntfy (free app, no account) – secret NTFY_TOPIC
  • optionally an email – secrets SMTP_USER, SMTP_PASS (Gmail app password), ALERT_EMAIL_TO
Each event (group of duplicate reports) is announced once. Nothing is sent on the very first run.

Run:  python scripts/notify.py          (normal)
      python scripts/notify.py --test   (sends one test message)
"""
import json
import os
import smtplib
import ssl
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.json")
STORE = os.path.join(ROOT, "state", "items.jsonl")
NEW = os.path.join(ROOT, "state", "new_items.json")
SENT = os.path.join(ROOT, "state", "notified.json")

CAT_NAMES = {
    "he": {"rhetoric": "הצהרה", "military": "צבאי", "hostile": "צעד עוין", "other": "כללי"},
    "fr": {"rhetoric": "Déclaration", "military": "Militaire", "hostile": "Acte hostile", "other": "Divers"},
    "en": {"rhetoric": "Statement", "military": "Military", "hostile": "Hostile act", "other": "Other"},
}
HEAD = {
    "he": {3: "🔴 איום חמור מטורקיה", 2: "🟠 איום מטורקיה"},
    "fr": {3: "🔴 Menace grave de la Turquie", 2: "🟠 Menace de la Turquie"},
    "en": {3: "🔴 Serious threat from Turkey", 2: "🟠 Threat from Turkey"},
}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def title_in(it, lang):
    if (it.get("lang") or "") == lang:
        return it["title"]
    tr = it.get("tr", {}).get(lang)
    return tr[0] if tr else None


def build_text(it, langs):
    lines = []
    for lang in langs:
        t = title_in(it, lang)
        if t and t not in lines:
            lines.append(t)
    if it["title"] not in lines:
        lines.append(f"[{it.get('lang') or '?'}] {it['title']}")
    n = it.get("n", 1)
    who = ", ".join(it.get("actors", []))
    meta = f"{CAT_NAMES[langs[0]].get(it['cat'], '')} · {it['source']}"
    if who:
        meta += f" · {who}"
    if n > 1:
        meta += f" · {n} sources"
    return "\n\n".join(lines) + "\n\n" + meta


def send_ntfy(topic, title, message, link, site, priority):
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    actions = []
    if link:
        actions.append({"action": "view", "label": "📰 Article", "url": link})
    if site:
        actions.append({"action": "view", "label": "🌐 Site", "url": site})
    body = {"topic": topic, "title": title, "message": message[:3900], "priority": priority,
            "tags": ["rotating_light"] if priority >= 5 else ["warning"], "actions": actions}
    if link:
        body["click"] = link
    req = urllib.request.Request(server + "/", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def send_email(subject, text):
    user, pwd, to = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS"), os.environ.get("ALERT_EMAIL_TO")
    if not (user and pwd and to):
        return False
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(text)
    with smtplib.SMTP_SSL(host, 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(user, pwd)
        s.send_message(msg)
    return True


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    acfg = cfg.get("alerts", {})
    langs = [l for l in acfg.get("languages", ["he", "fr"]) if l in HEAD] or ["he"]
    site = cfg.get("site_url", "")
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    has_mail = all(os.environ.get(k) for k in ("SMTP_USER", "SMTP_PASS", "ALERT_EMAIL_TO"))

    if "--test" in sys.argv:
        msg = {"he": "בדיקה: ההתראות של עין על טורקיה מגיעות לטלפון ✅",
               "fr": "Test : les alertes d'עין על טורקיה arrivent bien ✅",
               "en": "Test: עין על טורקיה alerts are working ✅"}[langs[0]]
        if topic:
            send_ntfy(topic, "עין על טורקיה", msg, "", site, 4)
            log("[notify] test push sent")
        if has_mail:
            send_email("עין על טורקיה – test", msg)
            log("[notify] test email sent")
        if not topic and not has_mail:
            log("[notify] no NTFY_TOPIC and no email secrets – nothing to send")
        return

    if not acfg.get("enabled", True):
        log("[notify] alerts disabled in config.json")
        return
    if not topic and not has_mail:
        log("[notify] no NTFY_TOPIC / email secrets – skipping alerts")
        return

    with open(NEW, encoding="utf-8") as f:
        new = json.load(f)
    with open(STORE, encoding="utf-8") as f:
        by_id = {it["id"]: it for it in (json.loads(l) for l in f if l.strip())}
    sent = {"groups": {}, "log": []}
    if os.path.exists(SENT):
        with open(SENT, encoding="utf-8") as f:
            sent = json.load(f)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    # forget old entries
    old = (now - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sent["groups"] = {g: t for g, t in sent["groups"].items() if t >= old}
    sent["log"] = [t for t in sent["log"] if t >= old]

    min_sev = int(acfg.get("min_severity", 3))
    cands = []
    for iid in new.get("ids", []):
        it = by_id.get(iid)
        if not it or it.get("sev", 1) < min_sev or it.get("grp") in sent["groups"]:
            continue
        if parse_age_hours(it["published"], now) > 12:  # old news found late: no push
            continue
        cands.append(it)
    if new.get("first_run"):
        for it in cands:
            sent["groups"][it["grp"]] = stamp
        log(f"[notify] first run: {len(cands)} serious items recorded, nothing sent")
        save(sent)
        return

    # one message per event: keep the best report of each group
    best = {}
    for it in sorted(cands, key=lambda i: (-i["sev"], i.get("lang") not in langs, i["published"])):
        best.setdefault(it["grp"], it)
    cands = sorted(best.values(), key=lambda i: (-i["sev"], i["published"]), reverse=False)
    day_ago = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    left_today = int(acfg.get("max_per_day", 15)) - sum(1 for t in sent["log"] if t >= day_ago)
    cands = cands[: max(0, min(int(acfg.get("max_per_run", 5)), left_today))]

    # the same leader quoted in several languages in one run = one message
    bundles = {}
    for it in cands:
        key = ("who", tuple(sorted(it["actors"])), it["cat"]) if it.get("actors") else ("grp", it["grp"])
        bundles.setdefault(key, []).append(it)

    mail_parts = []
    for group in bundles.values():
        sev = max(i["sev"] for i in group)
        title = HEAD[langs[0]][3 if sev >= 3 else 2]
        text = "\n\n— — —\n\n".join(build_text(i, langs) for i in group)
        try:
            if topic:
                send_ntfy(topic, title, text, group[0]["link"], site, 5 if sev >= 3 else 4)
            for i in group:
                sent["groups"][i["grp"]] = stamp
            sent["log"].append(stamp)
            mail_parts.append(f"{title}\n{text}\n" + "\n".join(i["link"] for i in group))
            log(f"[notify] sent: {group[0]['title'][:80]} (+{len(group) - 1})")
        except Exception as e:  # noqa: BLE001
            log(f"[notify] push failed: {e}")
    if mail_parts and has_mail:
        try:
            subj = HEAD[langs[0]][3 if any(i["sev"] >= 3 for i in cands) else 2]
            send_email(f"{subj} ({len(mail_parts)})", "\n\n——————\n\n".join(mail_parts) + f"\n\n{site}")
            log("[notify] email sent")
        except Exception as e:  # noqa: BLE001
            log(f"[notify] email failed: {e}")
    save(sent)


def parse_age_hours(iso, now):
    try:
        d = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return (now - d).total_seconds() / 3600
    except Exception:  # noqa: BLE001
        return 0


def save(sent):
    os.makedirs(os.path.dirname(SENT), exist_ok=True)
    with open(SENT, "w", encoding="utf-8") as f:
        json.dump(sent, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 – never break the scan because of alerts
        log(f"[notify] skipped: {e}")
