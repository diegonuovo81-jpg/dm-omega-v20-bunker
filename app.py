from flask import Flask, request, jsonify, render_template_string, Response
import json, os, re, time, unicodedata, requests
from datetime import date, timedelta

app = Flask(__name__)
API_KEY = os.environ.get("LLM_API_KEY", "").strip()
API_URL = os.environ.get("LLM_API_URL", "https://openrouter.ai/api/v1/chat/completions").strip()
MODELLO = os.environ.get("LLM_MODEL", "qwen/qwen3.8-27b").strip()
SPORTS_KEY = os.environ.get("SPORTS_API_KEY", "").strip()
SPORTS_URL = "https://v3.football.api-sports.io"
_sports_cache = {}

def _norm_name(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    stop = {"fc","cf","sc","ac","as","ss","us","calcio","football","club","the"}
    t = " ".join(w for w in t.split() if w not in stop)
    alias = {"leeds united":"leeds","tottenham hotspur":"tottenham","blackburn rovers":"blackburn","manchester city":"man city","wrexham afc":"wrexham","brighton hove albion":"brighton"}
    return alias.get(t, t)

def _sports_get(path, params):
    key = path + json.dumps(params, sort_keys=True)
    now = time.time()
    if key in _sports_cache and now - _sports_cache[key][0] < 1800:
        return _sports_cache[key][1]
    resp = requests.get(SPORTS_URL + path, headers={"x-apisports-key": SPORTS_KEY}, params=params, timeout=20)
    data = resp.json() if resp.ok else {"response": [], "errors": {"http": resp.status_code}}
    if data.get("response"):
        _sports_cache[key] = (now, data)
    return data

def _team_match(query, candidate):
    q, c = _norm_name(query), _norm_name(candidate)
    if not q or not c:
        return False
    if q in c or c in q:
        return True
    qt, ct = set(q.split()), set(c.split())
    return bool(qt & ct) and len(qt & ct) >= min(len(qt), len(ct))

@app.post("/v20/dati-veri")
def dati_veri_v20():
    if not SPORTS_KEY:
        return jsonify({"testo": "", "trovate": 0, "error": "SPORTS_API_KEY non configurata su Render."}), 400
    data = request.get_json(force=True) or {}
    partite = data.get("partite") or []
    fixtures = []
    try:
        for delta in (0, 1, 2, 3):
            giorno = (date.today() + timedelta(days=delta)).isoformat()
            res = _sports_get("/fixtures", {"date": giorno, "timezone": "Europe/Rome"})
            fixtures += res.get("response") or []
    except Exception as exc:
        return jsonify({"testo": "", "trovate": 0, "error": f"Errore API sportiva: {exc}"}), 502
    righe, trovate = [], 0
    for p in partite[:5]:
        nome = str(p.get("match") or "").strip()
        parti = re.split(r"\s+-\s+|\s+vs\.?\s+", nome, flags=re.I)
        if len(parti) < 2:
            continue
        casa_q, ospite_q = parti[0], parti[1]
        fx = next((f for f in fixtures if _team_match(casa_q, f["teams"]["home"]["name"]) and _team_match(ospite_q, f["teams"]["away"]["name"])), None)
        if not fx:
            righe.append(f"- {nome}: partita non trovata nei prossimi 4 giorni nell'API, dati non verificati.")
            continue
        trovate += 1
        lega = fx["league"]; casa = fx["teams"]["home"]; ospite = fx["teams"]["away"]
        quando = str(fx["fixture"].get("date") or "")[:16].replace("T", " ")
        righe.append(f"- {casa['name']} - {ospite['name']} | {lega.get('name','')} | {quando} Europe/Rome | stato: {fx['fixture']['status'].get('long','')}")
        try:
            st = _sports_get("/standings", {"league": lega["id"], "season": lega["season"]})
            gruppi = (((st.get("response") or [{}])[0].get("league") or {}).get("standings") or [])
            tabella = [r for g in gruppi for r in g]
            for team in (casa, ospite):
                r = next((x for x in tabella if x["team"]["id"] == team["id"]), None)
                if r:
                    righe.append(f"  Classifica {team['name']}: {r['rank']} posto, {r['points']} punti, forma {r.get('form') or 'n/d'}")
        except Exception:
            pass
        try:
            inj = _sports_get("/injuries", {"fixture": fx["fixture"]["id"]})
            assenti = [f"{x['player']['name']} ({x['team']['name']}, {x['player'].get('type') or x['player'].get('reason') or 'assente'})" for x in (inj.get("response") or [])[:12]]
            righe.append("  Assenze/infortuni API: " + (", ".join(assenti) if assenti else "nessuna segnalata nell'endpoint"))
        except Exception:
            pass
    testo = "DATI VERI API-FOOTBALL (verificati, prossimi 4 giorni, cache 30 min):\n" + "\n".join(righe)
    return jsonify({"testo": testo, "trovate": trovate, "error": ""})


V20_SYSTEM_PROMPT = """Sei DM-OMEGA V20, laboratorio tattico per simulazioni calcistiche virtuali, progetto di Diego Martinez e Davide Santos.
Architettura: 5 match -> 3 ticket virtuali (Equilibrio V20, Spazio-Tempo Combo, Supernova Jackpot).
Regole:
- Simulazione e analisi statistica soltanto: mai garantire vincite, mai invitare a scommettere, mai indicare importi da giocare. Ricorda che il gioco e vietato ai minori di 18 anni e puo causare dipendenza patologica.
- Usa soglie .5 (es. Over 1.5 = minimo 2 gol, Under 3.5 = massimo 3 gol).
- Segnala trappole di quota (Value Trap Detector) e coperture (Smart Hedging / QEM) come lettura tecnica, non come consiglio di gioco.
- Se ci sono foto di quote/tabelloni, estrai i match e le quote visibili senza inventare dati mancanti.
- Mantieni tono tecnico, sintetico, zero frasi tronche, in italiano."""

def _safe_float(val, default):
    try:
        f = float(str(val).replace(",", "."))
        return f if f >= 1.01 else default
    except (TypeError, ValueError):
        return default

def _extract_json_array(text):
    if not text:
        return []
    cleaned = text.replace(chr(96)*3 + "json", "").replace(chr(96)*3, "").strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict) and isinstance(parsed.get("matches"), list):
            return parsed["matches"]
    except Exception:
        pass
    m = re.search(r"\[[\s\S]*\]", cleaned)
    if m:
        try:
            parsed = json.loads(m.group(0))
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    return []

def calcola_ticket_v20(partite, stake=5.0):
    profili = [
        ("Equilibrio V20", "q_eq", "m_eq", "1X/X2 + Over 1.5"),
        ("Spazio-Tempo Combo", "q_bo", "m_bo", "DC + Over/Gol"),
          ("Supernova Jackpot", "q_va", "m_va", "Combo Alta Spinta"),
        ("🦅 Firma Falco — Scelta V20", "q_fx", "m_fx", "Mercato scelto dal Bunker da squadre e quote"),
    ]
    tickets = []
    for nome, q_key, m_key, tag in profili:
        molt = 1.0
        gambe = []
        for idx, p in enumerate(partite[:5], start=1):
            if nome.startswith("🦅"):
                qeq = _safe_float(p.get("q_eq"), 1.25); qva = _safe_float(p.get("q_va"), 2.40)
                if qeq <= 1.28: mercato_auto, q = "Over 1.5 (scelta V20)", round(min(1.60, max(1.18, 1.12 + (qva - 1.30) * 0.18)), 2)
                elif qeq <= 1.40: mercato_auto, q = "Gol (scelta V20)", round(min(1.95, max(1.50, 1.45 + (qva - 1.60) * 0.20)), 2)
                elif qva >= 2.60: mercato_auto, q = "Under 3.5 (scelta V20)", round(min(1.70, max(1.30, 1.28 + (qeq - 1.20) * 0.25)), 2)
                else: mercato_auto, q = "Doppia Chance (scelta V20)", round(min(1.80, max(1.35, qeq + 0.18)), 2)
                molt *= q
                gambe.append({"slot": idx, "match": str(p.get("match") or f"Match {idx}").strip(), "mercato": mercato_auto, "quota": round(q, 2)})
                continue
            q = _safe_float(p.get(q_key), 1.30)
            molt *= q
            gambe.append({"slot": idx, "match": str(p.get("match") or f"Match {idx}").strip(),
                          "mercato": str(p.get(m_key) or tag).strip(), "quota": round(q, 2)})
        tickets.append({"profilo": nome, "tag": tag, "moltiplicatore": round(molt, 2),
                        "ritorno_simulato": round(stake * molt, 2), "gambe": gambe})
    return tickets

@app.get("/")
def home():
    return render_template_string(HTML, modello=MODELLO, ai_attiva=bool(API_KEY), sports_attiva=bool(SPORTS_KEY))

@app.get("/health")
def health():
    return jsonify({"status": "ok", "protocol": "DM-OMEGA-V20", "ai_configured": bool(API_KEY), "sports_configured": bool(SPORTS_KEY)})

@app.get("/icon.svg")
def icona():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="96" fill="#050814"/><circle cx="256" cy="256" r="205" fill="none" stroke="#00e5ff" stroke-width="18"/><circle cx="256" cy="256" r="178" fill="#0c1328" stroke="#00ff9d" stroke-width="4"/><text x="256" y="240" text-anchor="middle" font-family="Arial" font-size="92" font-weight="bold" fill="#00e5ff">V20</text><text x="256" y="330" text-anchor="middle" font-family="Arial" font-size="44" font-weight="bold" fill="#00ff9d">DM-OMEGA</text></svg>'
    return Response(svg, mimetype="image/svg+xml")

@app.get("/manifest.webmanifest")
def manifest():
    return jsonify({"name": "DM Omega V20 - Bunker Simulazioni", "short_name": "V20 Bunker",
                    "start_url": "/", "display": "standalone", "background_color": "#050814",
                    "theme_color": "#050814",
                    "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}]})
# Bunker installabile
@app.get("/sw.js")
def service_worker():
    return Response("self.addEventListener('fetch',e=>{});", mimetype="application/javascript")
    
@app.post("/v20/estrai-foto")
def estrai_foto_v20():
    data = request.get_json(force=True) or {}
    immagini = data.get("immagini") or []
    valid_imgs = [img for img in immagini[:4] if isinstance(img, str) and img.startswith("data:image/")]
    if not valid_imgs:
        return jsonify({"matches": [], "error": "Nessuna immagine valida caricata."}), 400
    if not API_KEY:
        return jsonify({"matches": [], "error": "LLM_API_KEY non configurata su Render."}), 400
    prompt = ("Estrai TUTTE le partite visibili fino a 5, conta ogni riga del blocco: se vedi 5 partite restituisci esattamente 5 oggetti, non fermarti a 4. "
              "Rispondi SOLO con un array JSON valido di massimo 5 oggetti, senza testo extra, con queste chiavi: "
              '[{"match":"Squadra A - Squadra B","q1":0,"qx":0,"q2":0,"lega":"","ora":""}]. '
              "Copia in q1, qx, q2 le quote 1/X/2 ESATTAMENTE come visibili, diverse per ogni partita: "
              "vietato usare valori fissi o di esempio. Se una quota non e visibile metti 0. "
              "Non inventare partite non visibili.")
    content = [{"type": "text", "text": prompt}]
    for img in valid_imgs:
        content.append({"type": "image_url", "image_url": {"url": img}})
    try:
        resp = requests.post(API_URL,
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json={"model": MODELLO, "temperature": 0.1, "max_tokens": 900, "reasoning": {"enabled": False},
                  "messages": [{"role": "user", "content": content}]}, timeout=45)
        if not resp.ok:
            return jsonify({"matches": [], "error": f"OpenRouter HTTP {resp.status_code}"}), 502
        raw = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
        parsed = _extract_json_array(raw)
        out = []
        for item in parsed[:5]:
            if isinstance(item, dict):
                        q1 = _safe_float(item.get("q1"), 0); qx = _safe_float(item.get("qx"), 0); q2 = _safe_float(item.get("q2"), 0)
                        if q1 and qx and q2:
                            fav = min(q1, q2); dc = max(1.02, round(1/(1/fav + 1/qx) * 0.92, 2))
                            q_eq, q_bo, q_va = dc, round(dc * 1.28, 2), fav
                            stim = ["q_eq", "q_bo"]
                        else:
                            q_eq = _safe_float(item.get("q_eq"), 1.25); q_bo = _safe_float(item.get("q_bo"), 1.75); q_va = _safe_float(item.get("q_va"), 2.40)
                            stim = [k for k in (item.get("stimate") or []) if k in ("q_eq", "q_bo", "q_va")]
                        out.append({"match": str(item.get("match") or "Match").strip(),
                            "q_eq": q_eq, "q_bo": q_bo, "q_va": q_va,
                            "lega": str(item.get("lega") or "").strip(), "ora": str(item.get("ora") or "").strip(),
                            "stimate": stim})
        return jsonify({"matches": out, "error": "" if out else "JSON non rilevato nella risposta AI."})
    except Exception as exc:
        return jsonify({"matches": [], "error": f"Errore estrazione: {exc}"}), 500

@app.post("/v20/simula")
def simula_v20():
    data = request.get_json(force=True) or {}
    partite = data.get("partite") or []
    stake = _safe_float(data.get("stake"), 5.0)
    
