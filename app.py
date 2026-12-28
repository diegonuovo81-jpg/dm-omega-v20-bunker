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
        
