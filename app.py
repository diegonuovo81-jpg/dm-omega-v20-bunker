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
    alias = {"leeds united":"leeds","tottenham hotspur":"tottenham","blackburn rovers":"blackburn","manchester city":"man city","wrexham afc":"wrexham","brighton hove albion":"brighton","sporting lisbona":"sporting cp","sporting lisbon":"sporting cp","famalicao":"famalicao","casa pia":"casa pia","casa pia ac":"casa pia","queens park rangers":"qpr","swansea city":"swansea","charlton athletic":"charlton","lincoln city":"lincoln"}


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
    fixtures, debug = [], []
    try:
        for delta in (0, 1, 2, 3):
            giorno = (date.today() + timedelta(days=delta)).isoformat()
            res = _sports_get("/fixtures", {"date": giorno, "timezone": "Europe/Rome"})
            trov = res.get("response") or []
            fixtures += trov
            debug.append(f"{giorno}: HTTP {200 if trov else 'vuoto/errore ' + str(res.get('errors') or '')} fixture={len(trov)}")
            
    
        
            
            
            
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
    testo = "DATI VERI API-FOOTBALL (verificati, prossimi 4 giorni, cache 30 min):\nDEBUG TEST: " + " | ".join(debug) + "\n" + "\n".join(righe)
            
        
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
    note_voce = (data.get("note_voce") or "").strip()
    immagini = data.get("immagini") or []
    moduli = data.get("moduli") or []
    usa_ai = bool(data.get("usa_ai", True))
    norm = []
    for i in range(5):
        src = partite[i] if i < len(partite) and isinstance(partite[i], dict) else {}
        norm.append({"match": src.get("match") or f"Evento {i+1}",
                     "m_eq": src.get("m_eq") or "1X/X2 + Over 1.5", "q_eq": _safe_float(src.get("q_eq"), 1.25),
                     "m_bo": src.get("m_bo") or "DC + Over/Gol", "q_bo": _safe_float(src.get("q_bo"), 1.75),
                         "m_va": src.get("m_va") or "Combo Alta Spinta", "q_va": _safe_float(src.get("q_va"), 2.40), "lega": src.get("lega") or "", "ora": src.get("ora") or "", "m_fx": src.get("m_fx") or "Over 2.5", "q_fx": _safe_float(src.get("q_fx"), 1.90)})
    tickets = calcola_ticket_v20(norm, stake)
    eq_molt = tickets[0]["moltiplicatore"]
    in_corridoio = 4.50 <= eq_molt <= 4.75
    briefing, ai_error, briefing_troncato = "", "", False
    if usa_ai and API_KEY:
        content_parts = [{"type": "text", "text": (
            f"Moduli attivi: {', '.join(moduli) if moduli else 'V20 Stack'}.\n"
            f"Stake virtuale di simulazione: EUR {stake:.2f}. Corridoio 4.50-4.75 su Equilibrio: {in_corridoio}.\n"
            f"Usa SOLO questi dati reali della griglia, non citare squadre o quote diverse: partite={partite} stake={stake} ticket={tickets}. Vietato inventare squadre, quote o importi.\n"
            "Fornisci: 1) Check Value Trap & Smart Hedging in 3 righe, 2) Lettura quote/foto se presenti, "            f"Stato squadre fornito dall'utente (infortuni, classifica, capocannonieri, recuperi): {note_voce or 'non fornito'}. Usalo solo se presente, non inventare.\n"
            
                                                                    "Descrivi le quote Firma Falco esattamente come nei ticket: elencale tutte e cinque e non dire mai identiche o uguali se i valori differiscono. Nomina la favorita per tutte e cinque le partite SOLO dal vero 1X2 esplicito nei dati o nella foto: favorita e' la quota 1 o 2 piu' bassa. Se il vero 1X2 manca per una partita, scrivi per quella favorita non determinabile dalla griglia. Non dedurre mai la favorita da quote derivate o combo come Esito+Gol, DC, Over o Firma Falco, e non inventare valori 1X2 non visibili. "
            
            
            
            "3) Stato squadre: ragiona su andamento, classifica, recuperi e assenze SOLO se ricavabili dai dati forniti; se non verificabili scrivi dati non verificati, mai inventare infortuni o cannonieri. 4) Verdetto sintetico. Ricorda in chiusura: simulazione statistica, nessuna garanzia di vincita.")}]           
            
        for img in immagini[:4]:
            if isinstance(img, str) and img.startswith("data:image/"):
                content_parts.append({"type": "image_url", "image_url": {"url": img}})
        try:
            resp = requests.post(API_URL,
                headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
                json={"model": MODELLO, "temperature": 0.25, "max_tokens": 1400, "reasoning": {"enabled": False},
                      "messages": [{"role": "system", "content": V20_SYSTEM_PROMPT},
                                   {"role": "user", "content": content_parts}]}, timeout=45)
            if resp.ok:
                choice = resp.json().get("choices", [{}])[0]
                briefing = choice.get("message", {}).get("content", "")
                briefing_troncato = choice.get("finish_reason") == "length"
                if briefing_troncato:
                    briefing += "\n\n⚠️ Avviso: briefing tagliato per limite token, potrebbe mancare la parte finale."
            else:
                ai_error = f"OpenRouter HTTP {resp.status_code}"
        except Exception as exc:
            ai_error = f"Errore AI: {exc}"
    return jsonify({"tickets": tickets, "corridoio_450_475": in_corridoio,
                    "briefing": briefing, "ai_error": ai_error, "briefing_troncato": briefing_troncato})
     
HTML = r"""<!DOCTYPE html>
<html lang="it"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DM Omega V20 — Bunker Simulazioni</title>
<link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg" type="image/svg+xml">
<meta name="theme-color" content="#050814"><meta name="mobile-web-app-capable" content="yes">
<style>
:root{--bg:#050814;--panel:#0c1328;--panel2:#111b38;--accent:#00e5ff;--accent2:#3b82f6;--ok:#00ff9d;--warn:#ffb703;--txt:#eef6ff;--mut:#95adc9}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:radial-gradient(circle at top,#0d1b3e,var(--bg) 65%);color:var(--txt);padding:16px;line-height:1.5}
.wrap{max-width:1060px;margin:0 auto}
header{border:1px solid rgba(0,229,255,.55);border-radius:18px;padding:18px;background:rgba(12,19,40,.88);display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:center}
h1{margin:0;font-size:24px;color:var(--accent)}.sub{margin:4px 0 0;color:var(--mut);font-size:13px}
.pills{display:flex;gap:8px;flex-wrap:wrap}.pill{padding:5px 11px;border-radius:999px;font-size:12px;font-weight:700;border:1px solid var(--ok);color:var(--ok)}
.pill.off{border-color:var(--warn);color:var(--warn)}
.avviso{margin-top:16px;border:1px solid var(--warn);border-radius:14px;padding:14px;background:rgba(255,183,3,.08);font-size:14px}
.card{margin-top:16px;background:var(--panel);border:1px solid rgba(0,229,255,.32);border-radius:16px;padding:16px}
.card h2{margin:0 0 12px;font-size:16px;color:var(--accent)}
details summary{cursor:pointer;color:var(--accent);font-weight:700;font-size:16px}
.prefazione{margin-top:12px;font-size:15px}
.modules{display:flex;flex-wrap:wrap;gap:8px}.mod{display:flex;align-items:center;gap:6px;background:var(--panel2);border:1px solid rgba(255,255,255,.12);padding:7px 11px;border-radius:10px;font-size:13px}
.match-grid{display:grid;gap:10px}.match-row{display:grid;grid-template-columns:2fr 1fr .7fr 1.2fr .8fr 1.2fr .8fr 1.2fr .8fr 1.2fr .8fr;gap:8px;align-items:center;background:var(--panel2);padding:10px;border-radius:12px}
@media(max-width:860px){.match-row{grid-template-columns:1fr 1fr}}
input,textarea,select{width:100%;background:#070c1b;color:var(--txt);border:1px solid rgba(0,229,255,.35);border-radius:9px;padding:8px 10px;font-size:13px}
textarea{min-height:76px}.bar{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px;align-items:center}
button,.file-lbl{border:0;border-radius:11px;padding:11px 16px;font-weight:700;font-size:14px;cursor:pointer;color:#fff;background:linear-gradient(90deg,var(--accent),var(--accent2))}
button.sec{background:#1d2a4a;border:1px solid rgba(148,184,255,.35)}button.mic.on{background:linear-gradient(90deg,#ff0066,#ff6b35)}
input[type=file]{display:none}#thumbs{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}#thumbs img{width:110px;height:110px;object-fit:cover;border-radius:10px;border:1px solid var(--accent)}
.tickets{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:14px}@media(max-width:860px){.tickets{grid-template-columns:1fr}}
.tcard{background:var(--panel2);border:1px solid rgba(0,229,255,.35);border-radius:14px;padding:14px}.tcard h3{margin:0 0 6px;color:var(--accent);font-size:15px}.kpi{font-size:22px;font-weight:800;color:var(--ok)}.mut{color:var(--mut);font-size:12px}
ul.legs{margin:10px 0 0;padding-left:18px;font-size:13px}.brief{margin-top:12px;background:#070c1b;border-left:4px solid var(--accent);border-radius:10px;padding:12px;white-space:pre-wrap;font-size:14px}
.chart-wrap{background:#070c1b;border-radius:12px;padding:10px;margin-bottom:10px}.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--mut);margin-bottom:6px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}table{width:100%;border-collapse:collapse;font-size:13px}th,td{border-bottom:1px solid rgba(255,255,255,.1);padding:8px;text-align:left}.toast{font-size:12px;color:var(--ok)}
footer{text-align:center;color:var(--mut);font-size:12px;margin:18px 0 6px}
@media print{body{background:#fff;color:#111}.card,footer{display:none!important}#schedaPrint{display:block!important;color:#111;font-family:Georgia,serif;line-height:1.5}section.card:has(#schedaPrint){display:block!important;border:none;background:#fff}section.card:has(#schedaPrint)>h2,section.card:has(#schedaPrint)>#corridoio,section.card:has(#schedaPrint)>#ticketsBox,section.card:has(#schedaPrint)>#briefBox{display:none!important}}
</style></head><body><div class="wrap">
<header><div><h1>DM OMEGA V20 — BUNKER SIMULAZIONI</h1>
<p class="sub">Progetto Diego Martinez e Davide Santos · OCR Foto → 5 Slot · Voce IT · 4 Ticket · Grafico &amp; Export CSV</p></div>
<div class="pills"><span class="pill">MODEL: {{ modello }}</span>
<span class="pill {{ '' if ai_attiva else 'off' }}">{{ 'OPENROUTER ON' if ai_attiva else 'LOCAL MATH ONLY' }}</span>
<span class="pill {{ '' if sports_attiva else 'off' }}">{{ '📡 API SPORT ON' if sports_attiva else 'API SPORT OFF' }}</span></div></header>

<div class="avviso"><b>🔞 Solo maggiorenni — simulazione statistica.</b> Questa applicazione serve per test logici, simulazioni virtuali e confronto statistico: non garantisce vincite, non è un consiglio di gioco e non sostituisce il controllo manuale delle quote reali. Il gioco è vietato ai minori di 18 anni e può causare dipendenza patologica. Gioca responsabilmente.</div>

<section class="card"><details><summary>📖 Prefazione: che cos'è il Bunker V20 e come si usa</summary>
<div class="prefazione">
<p>Il <b>DM Omega V20 — Bunker Simulazioni</b> è il <b>Progetto Diego Martinez e Davide Santos</b>: idea e parametri di <b>Davide Santos</b>, realizzazione dello zio <b>Diego Martinez</b> con la stessa visione DM-OMEGA dello Studio Medico Didattico: precisione, dettagli e rifiniture, un passo alla volta.</p>
<p>A differenza delle app standard che sparano un pronostico a testo libero, il Bunker separa il <b>calcolo deterministico</b> (moltiplicatori, soglie .5, controllo del corridoio 4.50–4.75 su Equilibrio V20) dal <b>briefing tattico AI</b>: così ogni ticket è verificabile, ripetibile e confrontabile nel tempo.</p>
<p><b>Come si usa:</b> 1) imposta moduli e stake virtuale; 2) carica fino a 4 foto di tabelloni/quote e premi "Estrai Quote da Foto", oppure detta/incolla il testo e premi "Riempi 5 Slot da Testo"; 3) controlla nomi e quote nella griglia dei 5 match; 4) premi "CALCOLA &amp; SIMULA V20" per generare i 4 ticket virtuali e leggere il briefing; 5) salva nel registro, aggiorna l'esito e usa Export CSV per confrontare i dati.</p>
<p><b>Importo di simulazione:</b> scegli 2, 5, 10, 20 o 50 euro, oppure scrivi tu l'importo che vuoi simulare, per esempio 7 euro. È sempre denaro virtuale di simulazione.</p>
<p><b>Manuale d'uso aggiornato:</b> 1) scegli l'importo virtuale; 2) carica la foto e premi Estrai Quote, oppure incolla/detta le partite e premi Riempi 5 Slot da Testo; 3) controlla squadre e quote nella griglia; 4) premi 📡 Dati veri API per cercare le partite nei prossimi 4 giorni e aggiungere classifica, forma e assenze quando disponibili; 5) premi CALCOLA &amp; SIMULA V20 e leggi i 4 ticket e il briefing; 6) salva nel Registro e aggiorna l'esito per confrontare i dati. <b>Trasparenza:</b> la chiave API-Football è in prova gratuita per un mese (100 richieste al giorno); dopo la prova decideremo insieme se continuare. Se una partita non viene trovata, il Bunker lo scrive e non inventa dati. Le quote dei mercati non presenti nella foto 1X2 sono stimate/derivate dal modello e vanno sempre verificate. In più, il 4° ticket 🦅 Firma Falco: è il Bunker V20 a scegliere il mercato per ogni match partendo da squadre e quote 1X2, e calcola la combinata simulata con quote stimate da verificare.</p> <b>Legenda assenze API:</b> Missing Fixture e Questionable sono tag grezzi dell'API, non sempre infortunio medico confermato.

<p><b>Perché è diversa dalle app generiche:</b> le applicazioni generiche degli store rispondono a tutti allo stesso modo, con pronostici a testo libero. Il Bunker V20 invece è stato creato su misura, giorno dopo giorno, per Davide: separa il calcolo deterministico dei 4 ticket dal briefing, usa le quote reali lette da foto o testo, controlla i dati veri con l'API sportiva senza inventare assenze o classifiche, e salva ogni simulazione nel Registro per confrontare gli esiti nel tempo. Non è un'app per tutti: è il nostro laboratorio, costruito sulle nostre regole.</p>

<p><i>Simulazione e analisi: nessuna garanzia di vincita. Solo maggiorenni. Gioca responsabilmente: il gioco può causare dipendenza patologica.</i></p>
</div></details></section>

<section class="card"><h2>1. Moduli V20 Attivi</h2><div class="modules" id="modBox">
<label class="mod"><input type="checkbox" value="V20 Nuclear Stack" checked>V20 Nuclear Stack</label>
<label class="mod"><input type="checkbox" value="Rolling Form Index" checked>Rolling Form Index</label>
<label class="mod"><input type="checkbox" value="Smart Hedging" checked>Smart Hedging</label>
<label class="mod"><input type="checkbox" value="Value Trap Detector" checked>Value Trap Detector</label>
<label class="mod"><input type="checkbox" value="QEM" checked>QEM</label>
<label class="mod"><input type="checkbox" value="Turbo Atomico" checked>Turbo Atomico</label>
</div></section>

<section class="card"><h2>2. Acquisizione Rapida (Foto + OCR + Voce)</h2>
<textarea id="voiceText" placeholder="Detta o incolla match e stato squadre: infortuni, classifica, capocannonieri, recuperi..."></textarea>
<div class="bar"><button type="button" class="sec" onclick="datiVeri()">📡 Dati veri API (gratis)</button><label class="mod"><input type="checkbox" id="diagToggle">Diagnostica</label>
<a class="sec" target="_blank" href="https://www.diretta.it/">📊 Classifiche e stato squadre</a><a class="sec" target="_blank" href="https://www.legaseriea.it/">🇮🇹 Serie A ufficiale</a></div>

<div id="thumbs"></div><div class="bar">
<button type="button" class="mic" id="micBtn" onclick="toggleMic()">Microfono IT</button>
<label class="file-lbl" for="fotoInput">+ Foto (max 4)</label>
<input type="file" id="fotoInput" accept="image/*" multiple onchange="loadPhotos(event)">
<button type="button" class="sec" onclick="extractFromPhotos()">Estrai Quote da Foto → 5 Slot</button>
<button type="button" class="sec" onclick="parseTextToSlots()">Riempi 5 Slot da Testo</button>
<div><div class="mut" style="margin-bottom:6px">Importo simulazione virtuale (€):</div><div class="bar" style="margin:0">
<button type="button" class="sec" onclick="setStake(2)">2 €</button><button type="button" class="sec" onclick="setStake(5)">5 €</button><button type="button" class="sec" onclick="setStake(10)">10 €</button><button type="button" class="sec" onclick="setStake(20)">20 €</button><button type="button" class="sec" onclick="setStake(50)">50 €</button>
<label class="mut">Oppure scegli tu: <input type="number" id="stake" value="2" min="0.5" step="0.5" style="width:84px;display:inline-block"> €</label></div></div>
<label class="mut"><input type="checkbox" id="useAi" checked style="width:auto"> Briefing OpenRouter</label>
</div></section>

<section class="card"><h2>3. Griglia Fissa 5 Match</h2><p class="mut">⚠️ Bordo giallo = quota stimata/derivata, non presente nella foto 1X2: verificala prima di simulare.</p><div class="match-grid" id="matches"></div>
<div class="bar"><button type="button" onclick="runV20()">CALCOLA &amp; SIMULA V20</button>
<button type="button" class="sec" onclick="saveHistory()">Salva in Registro</button>
<button type="button" class="sec" onclick="exportCSV()">Export CSV</button>
<button type="button" class="sec" id="btnCopyScheda" onclick="copySchedaOrdinata()">📋 Copia Scheda Ordinata</button>
<button type="button" class="sec" onclick="stampaScheda()">🖨️ Stampa / Salva PDF</button>
<button type="button" class="sec" onclick="resetAll()">RESET</button>
<span class="toast" id="statusMsg"></span></div></section>

<section class="card"><h2>4. Output V20 — 4 Ticket Virtuali</h2>
<div id="corridoio" class="mut">In attesa di simulazione.</div>
<div class="tickets" id="ticketsBox"></div>
<div class="brief" id="briefBox">Briefing tattico in attesa...</div><div id="schedaPrint" style="display:none"></div></section>

<section class="card"><h2>5. Registro Storico &amp; Grafico Confronto</h2>
<div class="legend"><span><i class="dot" style="background:#00ff9d"></i>Equilibrio</span>
<span><i class="dot" style="background:#00e5ff"></i>Combo</span>
<span><i class="dot" style="background:#ffb703"></i>Supernova</span><span id="winStats">Win Rate: n/d</span></div>
<div class="chart-wrap"><svg id="chartSvg" viewBox="0 0 960 190" width="100%" height="190"></svg></div>
<table><thead><tr><th>Data/Ora</th><th>Stake</th><th>Equilibrio</th><th>Combo</th><th>Supernova</th><th>🦅 Falco</th><th>Esito</th></tr></thead>
<tbody id="histBody"></tbody></table></section>

<section class="card" style="text-align:center"><h2>❤️ Sostieni il progetto</h2><p class="mut">Se questa applicazione ti è utile, puoi lasciare una donazione volontaria a Diego Martinez per sostenere il progetto Diego Martinez e Davide Santos e mantenerlo vivo. La donazione è libera, non è il pagamento di pronostici e non garantisce vincite.</p><p><a href="https://ko-fi.com/studiomedicodidatticomartinez" target="_blank" rel="noopener" style="display:inline-block;background:#00e5ff;color:#04121f;font-weight:800;padding:14px 22px;border-radius:12px;text-decoration:none">☕ Dona a Diego su Ko-fi</a></p></section>

<section class="card"><h2>📲 Novità: pulsante Installa</h2><p>Abbiamo aggiunto il pulsante <strong>Installa</strong> per mettere il Bunker sulla schermata Home del tuo telefono, come una piccola app. Aprilo da Chrome e tocca il pulsante giallo: lo ritrovi sempre subito, senza cercare il link.</p></section>
<footer>DM Omega V20 — Bunker Simulazioni · Progetto Diego Martinez e Davide Santos · Simulazione statistica, nessuna garanzia di vincita · 🔞 Solo maggiorenni</footer>
</div>
<script>
const DEFAULTS=[{match:"Match 1",m_eq:"1X/X2 + Over 1.5",q_eq:1.25,m_bo:"DC + Over 2.5",q_bo:1.72,m_va:"Esito + Gol",q_va:2.40},{match:"Match 2",m_eq:"1X/X2 + Over 1.5",q_eq:1.24,m_bo:"DC + Gol",q_bo:1.75,m_va:"Esito + Over 2.5",q_va:2.35},{match:"Match 3",m_eq:"1X/X2 + Over 1.5",q_eq:1.26,m_bo:"DC + Over 1.5",q_bo:1.68,m_va:"Esito + Gol",q_va:2.50},{match:"Match 4",m_eq:"1X/X2 + Over 1.5",q_eq:1.25,m_bo:"DC + Over 2.5",q_bo:1.80,m_va:"Esito + Over 2.5",q_va:2.45},{match:"Match 5",m_eq:"1X/X2 + Over 1.5",q_eq:1.22,m_bo:"DC + Gol",q_bo:1.65,m_va:"Esito + Gol",q_va:2.20}];
let photos=[],lastTickets=[],rec=null,listening=false,micTimer=null,micStop=false;
function setStake(v){document.getElementById("stake").value=v;setStatus("Importo simulazione: "+v+" €")}
function buildRows(items=DEFAULTS){const box=document.getElementById("matches");box.innerHTML="";const MERCATI=["Over 1.5","Over 2.5","Over 3.5","Over 4.5","Over 5.5","Under 1.5","Under 2.5","Under 3.5","Under 4.5","Under 5.5","1 + Over 1.5","1 + Over 2.5","1 + Under 2.5","1 + Under 3.5","2 + Over 1.5","2 + Over 2.5","2 + Under 2.5","2 + Under 3.5","1X + Over 1.5","1X + Over 2.5","1X + Under 2.5","1X + Under 3.5","X2 + Over 1.5","X2 + Over 2.5","X2 + Under 2.5","X2 + Under 3.5","1X/X2 + Over 1.5","Doppia Chance 1X","Doppia Chance X2","Doppia Chance 12","Gol","No Gol","1","X","2"];for(let i=0;i<5;i++){const d=items[i]||DEFAULTS[i];const r=document.createElement("div");r.className="match-row";r.innerHTML=`<input class="m_name" value="${d.match}"><input class="m_lega" placeholder="Lega" value="${d.lega||""}"><input class="m_ora" placeholder="Ora" value="${d.ora||""}"><input class="m_eq_t" value="${d.m_eq}"><input class="m_eq_q" type="number" step="0.01" value="${d.q_eq}"><input class="m_bo_t" value="${d.m_bo}"><input class="m_bo_q" type="number" step="0.01" value="${d.q_bo}"><input class="m_va_t" value="${d.m_va}"><input class="m_va_q" type="number" step="0.01" value="${d.q_va}"><select class="m_fx_t">${MERCATI.map(o=>`<option ${o===(d.m_fx||"Over 2.5")?"selected":""}>${o}</option>`).join("")}</select><input class="m_fx_q" type="number" step="0.01" value="${d.q_fx||1.90}">`;box.appendChild(r)}}

function getMatches(){return[...document.querySelectorAll(".match-row")].map((r,i)=>({match:r.querySelector(".m_name").value.trim()||`Match ${i+1}`,lega:r.querySelector(".m_lega").value.trim(),ora:r.querySelector(".m_ora").value.trim(),m_eq:r.querySelector(".m_eq_t").value.trim(),q_eq:parseFloat(r.querySelector(".m_eq_q").value)||1.25,m_bo:r.querySelector(".m_bo_t").value.trim(),q_bo:parseFloat(r.querySelector(".m_bo_q").value)||1.75,m_va:r.querySelector(".m_va_t").value.trim(),q_va:parseFloat(r.querySelector(".m_va_q").value)||2.40,m_fx:r.querySelector(".m_fx_t").value,q_fx:parseFloat(r.querySelector(".m_fx_q").value)||1.90}))}
function parseTextToSlots(){const lines=document.getElementById("voiceText").value.split(/\n|;/).map(s=>s.trim()).filter(Boolean).slice(0,5);const rows=document.querySelectorAll(".match-row");lines.forEach((line,i)=>{const parti=line.split("|").map(s=>s.trim());let nome,lega="",ora="",quotePart=line,fxPart="";if(parti.length>=4){nome=parti[0];lega=parti[1];ora=parti[2];quotePart=parti[3];fxPart=parti[4]||""}else{nome=line.replace(/\d+[.,]\d+/g,"").replace(/[-–—]+$/,"").trim()}const nums=(quotePart.match(/\d+[.,]\d+/g)||[]).map(n=>parseFloat(n.replace(",",".")));rows[i].querySelector(".m_name").value=nome||`Match ${i+1}`;if(lega)rows[i].querySelector(".m_lega").value=lega;if(ora)rows[i].querySelector(".m_ora").value=ora;if(nums.length>=3){const q1=nums[0],qx=nums[1],q2=nums[2],fav=Math.min(q1,q2),dc=Math.max(1.02,1/(1/fav+1/qx)*0.92);rows[i].querySelector(".m_eq_t").value=(q1<=q2?"1X":"X2")+" (stima)";rows[i].querySelector(".m_eq_q").value=dc.toFixed(2);rows[i].querySelector(".m_bo_t").value=(q1<=q2?"1X":"X2")+" + Over 1.5 (stima)";rows[i].querySelector(".m_bo_q").value=(dc*1.28).toFixed(2);rows[i].querySelector(".m_va_t").value=q1<=q2?"1":"2";rows[i].querySelector(".m_va_q").value=fav.toFixed(2);[".m_eq_q",".m_bo_q"].forEach(sel=>{rows[i].querySelector(sel).style.outline="3px solid #ffb703";rows[i].querySelector(sel).title="Quota stimata/derivata da 1X2, da verificare"});rows[i].querySelector(".m_va_q").style.outline=""}if(fxPart){const fxq=fxPart.match(/@(\d+[.,]\d+)/);const fxm=fxPart.replace(/@\d+[.,]\d+/,"").trim();const sel=rows[i].querySelector(".m_fx_t");const norm=fxm.toLowerCase().replace(",",".").replace(/\s+/g," ").trim();const map={"dc x2":"Doppia Chance X2","dc 1x":"Doppia Chance 1X","dc 12":"Doppia Chance 12","doppia chance x2":"Doppia Chance X2","doppia chance 1x":"Doppia Chance 1X","doppia chance 12":"Doppia Chance 12","gg":"Gol","gol":"Gol","ng":"No Gol","no gol":"No Gol","over1.5":"Over 1.5","over 1.5":"Over 1.5","over2.5":"Over 2.5","over 2.5":"Over 2.5","over3.5":"Over 3.5","over 3.5":"Over 3.5","under2.5":"Under 2.5","under 2.5":"Under 2.5","under3.5":"Under 3.5","under 3.5":"Under 3.5"};const val=map[norm]||fxm;[...sel.options].forEach(o=>{if(o.text.toLowerCase()===val.toLowerCase())sel.value=o.text});rows[i].querySelector(".m_fx_q").value=fxq?parseFloat(fxq[1].replace(",",".")):""}});setStatus("Slot aggiornati dal testo.")}
function toggleMic(){const SR=window.SpeechRecognition||window.webkitSpeechRecognition;const btn=document.getElementById("micBtn");if(!SR){alert("Microfono vocale non supportato da questo browser: usa Chrome oppure scrivi a mano.");return}
if(listening){micStop=true;listening=false;clearTimeout(micTimer);btn.classList.remove("on");btn.textContent="Microfono IT";try{rec.stop()}catch(e){}return}
micStop=false;listening=true;btn.classList.add("on");btn.textContent="Stop Voce";
rec=new SR();rec.lang="it-IT";rec.continuous=true;rec.interimResults=true;
let base=document.getElementById("voiceText").value;let finale="";
const chiudi=()=>{clearTimeout(micTimer);micTimer=setTimeout(()=>{if(listening){micStop=true;listening=false;btn.classList.remove("on");btn.textContent="Microfono IT";try{rec.stop()}catch(e){}}},5000)};
rec.onresult=e=>{let interim="";for(let i=e.resultIndex;i<e.results.length;i++){const t=e.results[i][0].transcript;if(e.results[i].isFinal)finale+=t+" ";else interim+=t}
document.getElementById("voiceText").value=(base?base+"\n":"")+finale+interim;chiudi()};
rec.onerror=e=>{if(e.error==="not-allowed"||e.error==="service-not-allowed"){micStop=true;listening=false;btn.classList.remove("on");btn.textContent="Microfono IT";alert("Microfono non autorizzato: consenti il microfono al browser oppure scrivi a mano.")}};
rec.onend=()=>{if(listening&&!micStop){setTimeout(()=>{if(listening&&!micStop){try{rec.start()}catch(e){}}},250)}else{listening=false;btn.classList.remove("on");btn.textContent="Microfono IT"}};
try{rec.start();chiudi()}catch(e){listening=false;btn.classList.remove("on");btn.textContent="Microfono IT"}}
function loadPhotos(ev){const files=[...ev.target.files].slice(0,4);photos=[];const box=document.getElementById("thumbs");box.innerHTML="";files.forEach(f=>{const rd=new FileReader();rd.onload=e=>{photos.push(e.target.result);const img=document.createElement("img");img.src=e.target.result;box.appendChild(img)};rd.readAsDataURL(f)});setStatus(`Caricate ${files.length} foto.`)}
async function extractFromPhotos(){if(!photos.length){setStatus("Carica prima una foto.");return}setStatus("OCR in corso...");const res=await fetch("/v20/estrai-foto",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({immagini:photos})});const data=await res.json();if(!res.ok||!(data.matches||[]).length){setStatus(data.error||"Nessuna quota estratta.");return}const rows=document.querySelectorAll(".match-row");data.matches.slice(0,5).forEach((m,i)=>{rows[i].querySelector(".m_name").value=m.match||`Match ${i+1}`;if(m.lega)rows[i].querySelector(".m_lega").value=m.lega;if(m.ora)rows[i].querySelector(".m_ora").value=m.ora;if(m.q_eq)rows[i].querySelector(".m_eq_q").value=m.q_eq;if(m.q_bo)rows[i].querySelector(".m_bo_q").value=m.q_bo;if(m.q_va)rows[i].querySelector(".m_va_q").value=m.q_va;["q_eq","q_bo","q_va"].forEach(k=>{const inp=rows[i].querySelector("."+k.replace("q_","m_")+"_q");const stim=(m.stimate||[]).includes(k);inp.style.outline=stim?"3px solid #ffb703":"";inp.title=stim?"Quota stimata/derivata: non presente nella foto 1X2, da verificare":""})});const nStim=data.matches.reduce((a,m)=>a+(m.stimate||[]).length,0);setStatus(`Estratti ${Math.min(data.matches.length,5)} match.${nStim?" ⚠️ "+nStim+" quote stimate/derivate (bordo giallo), da verificare.":""}`)}
async function datiVeri(){setStatus("Cerco dati veri API-Football...");try{const res=await fetch("/v20/dati-veri",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({partite:getMatches()})});const data=await res.json();if(!res.ok||!data.testo){setStatus(data.error||"Dati veri non disponibili.");return}const box=document.getElementById("voiceText");box.value=(box.value.trim()?box.value.trim()+"\n":"")+(document.getElementById("diagToggle").checked?data.testo:data.testo.split("\n").filter(r=>!r.startsWith("DEBUG TEST")).join("\n"))
;setStatus("Dati veri aggiunti: "+data.trovate+" partite trovate. Ora premi CALCOLA & SIMULA V20.")}catch(e){setStatus("Errore dati veri: "+e)}}
function csSim(g){let m=(g.mercato||'').toLowerCase(),q=Number(g.quota)||2,home=g.match.split(' - ')[0].replace('Al Ittihad','Al-Ittihad').replace('Nottingham','Nottingham Forest'),txt=document.getElementById('voiceText').value,rows=txt.split('\n'),api=rows.some(r=>r.includes(home)&&!r.includes('non trovata')),idx=rows.findIndex(r=>r.includes(home)&&r.includes('Classifica')),pts=idx>=0?rows.slice(idx,idx+2).map(r=>{let x=r.match(/(\d+) punti/);return x?Number(x[1]):null}).filter(x=>x!==null):[],gap=pts.length>=2?Math.abs(pts[0]-pts[1]):0,h=q<1.3?3:2,a=1;if(gap>=15)h=3;if(gap>=15&&q>=1.3&&!m.includes('gol'))a=0;if(gap>0&&gap<10&&q>=1.3){h=2;a=1}if(m.includes('under 2.5')){h=1;a=0}if(m.includes('under 3.5')){h=q<1.5?2:1;a=q<1.5?0:1}if(m.includes('over 3.5')){h=3;a=1}if(m.includes('no gol'))a=0;if(m.includes('gol')&&!m.includes('no gol'))a=1;if(m.includes('x2')&&!m.includes('1x')){let t=h;h=a;a=t}if(m==='x'){h=1;a=1}return `CS simulato ${h}-${a} (stima modello, non dato API)${api?'':' · dato API non verificato'}`}function badgeTicket(t){let txt=document.getElementById('voiceText').value,ver=t.gambe.filter(g=>{let home=g.match.split(' - ')[0].replace('Al Ittihad','Al-Ittihad').replace('Nottingham','Nottingham Forest');return txt.split('\n').some(r=>r.includes(home)&&!r.includes('non trovata'))}).length;return ver===t.gambe.length?`✅ VERIFIED ${ver}/${t.gambe.length}`:`⚠️ DERIVED_WARNING ${ver}/${t.gambe.length} verificate API`}function renderTickets(tickets,inCorr){const box=document.getElementById("ticketsBox");box.innerHTML="";tickets.forEach(t=>{const el=document.createElement("div");el.className="tcard";el.innerHTML=`<h3>${t.profilo}</h3><div class="mut">${t.tag} · ${badgeTicket(t)}</div><div class="kpi">x${t.moltiplicatore} · €${t.ritorno_simulato.toFixed(2)} simulati</div><ul class="legs">${t.gambe.map(g=>`<li><b>${g.match}</b> — ${g.mercato} (@${g.quota})<br><small>${csSim(g)}</small></li>`).join("")}</ul>`;box.appendChild(el)});document.getElementById("corridoio").textContent=inCorr?"Corridoio 4.50–4.75 su Equilibrio V20: ALLINEATO.":"Corridoio 4.50–4.75: fuori fascia."}

function csSim(g){let m=(g.mercato||'').toLowerCase(),q=Number(g.quota)||2,home=g.match.split(' - ')[0].replace('Al Ittihad','Al-Ittihad').replace('Nottingham','Nottingham Forest'),txt=document.getElementById('voiceText').value,rows=txt.split('\n'),api=rows.some(r=>r.includes(home)&&!r.includes('non trovata')),idx=rows.findIndex(r=>r.includes(home)&&r.includes('Classifica')),pts=idx>=0?rows.slice(idx,idx+2).map(r=>{let x=r.match(/(\d+) punti/);return x?Number(x[1]):null}).filter(x=>x!==null):[],gap=pts.length>=2?Math.abs(pts[0]-pts[1]):0,h=q<1.3?3:2,a=1;if(gap>=15)h=3;if(gap>=15&&q>=1.3&&!m.includes('gol'))a=0;if(gap>0&&gap<10&&q>=1.3){h=2;a=1}if(m.includes('under 2.5')){h=1;a=0}if(m.includes('under 3.5')){h=q<1.5?2:1;a=q<1.5?0:1}if(m.includes('over 3.5')){h=3;a=1}if(m.includes('no gol'))a=0;if(m.includes('gol')&&!m.includes('no gol'))a=1;if(m.includes('x2')&&!m.includes('1x')){let t=h;h=a;a=t}if(m==='x'){h=1;a=1}return `CS simulato ${h}-${a} (stima modello, non dato API)${api?'':' · dato API non verificato'}`}function renderTickets(tickets,inCorr){const box=document.getElementById("ticketsBox");box.innerHTML="";tickets.forEach(t=>{const el=document.createElement("div");el.className="tcard";el.innerHTML=`<h3>${t.profilo}</h3><div class="mut">${t.tag}</div><div class="kpi">x${t.moltiplicatore} · €${t.ritorno_simulato.toFixed(2)} simulati</div><ul class="legs">${t.gambe.map(g=>`<li><b>${g.match}</b> — ${g.mercato} (@${g.quota})<br><small>${csSim(g)}</small></li>`).join("")}</ul>`;box.appendChild(el)});document.getElementById("corridoio").textContent=inCorr?"Corridoio 4.50–4.75 su Equilibrio V20: ALLINEATO.":"Corridoio 4.50–4.75: fuori fascia."}






function saveHistory(){if(!lastTickets.length){setStatus("Prima simula.");return}const hist=JSON.parse(localStorage.getItem("v20_hist")||"[]");hist.unshift({ts:new Date().toLocaleString("it-IT"),stake:parseFloat(document.getElementById("stake").value)||5,eq:lastTickets[0].moltiplicatore,bo:lastTickets[1].moltiplicatore,va:lastTickets[2].moltiplicatore,fx:(lastTickets[3]||{}).moltiplicatore||0,esito:"SIMULATO"});localStorage.setItem("v20_hist",JSON.stringify(hist.slice(0,50)));renderHistory();setStatus("Salvato.")}
function renderChart(hist){const svg=document.getElementById("chartSvg");const pts=[...hist].slice(0,15).reverse();if(!pts.length){svg.innerHTML=`<text x="480" y="100" fill="#95adc9" font-size="14" text-anchor="middle">Nessun dato in registro</text>`;return}const W=960,H=190,pL=38,pR=18,pT=16,pB=26;const maxV=Math.max(10,...pts.map(p=>Math.max(p.eq||0,p.bo||0,p.va||0)));const x=i=>pts.length===1?W/2:pL+(i/(pts.length-1))*(W-pL-pR);const y=v=>H-pB-(Math.min(v,maxV)/maxV)*(H-pT-pB);const line=(k,c)=>`<path d="${pts.map((p,i)=>`${i===0?'M':'L'}${x(i).toFixed(1)},${y(p[k]||0).toFixed(1)}`).join(" ")}" fill="none" stroke="${c}" stroke-width="2.5"/>`;svg.innerHTML=`<line x1="${pL}" y1="${H-pB}" x2="${W-pR}" y2="${H-pB}" stroke="rgba(255,255,255,.18)"/><line x1="${pL}" y1="${pT}" x2="${pL}" y2="${H-pB}" stroke="rgba(255,255,255,.18)"/><text x="8" y="${pT+8}" fill="#95adc9" font-size="11">x${maxV.toFixed(0)}</text><text x="8" y="${H-pB}" fill="#95adc9" font-size="11">x0</text>${line("va","#ffb703")}${line("bo","#00e5ff")}${line("eq","#00ff9d")}`}
function renderHistory(){const hist=JSON.parse(localStorage.getItem("v20_hist")||"[]");document.getElementById("histBody").innerHTML=hist.map((h,i)=>`<tr><td>${h.ts}</td><td>€${h.stake}</td><td>x${h.eq}</td><td>x${h.bo}</td><td>x${h.va}</td><td>x${h.fx||0}</td><td><select onchange="setEsito(${i},this.value)"><option ${h.esito==="SIMULATO"?"selected":""}>SIMULATO</option><option ${h.esito==="PRESO"?"selected":""}>PRESO</option><option ${h.esito==="PERSO"?"selected":""}>PERSO</option></select></td></tr>`).join("");const closed=hist.filter(h=>h.esito==="PRESO"||h.esito==="PERSO");const wins=closed.filter(h=>h.esito==="PRESO").length;document.getElementById("winStats").textContent=closed.length?`Win Rate: ${wins}/${closed.length} (${((wins/closed.length)*100).toFixed(0)}%)`:"Win Rate: n/d";renderChart(hist)}
function setEsito(i,val){const hist=JSON.parse(localStorage.getItem("v20_hist")||"[]");if(hist[i]){hist[i].esito=val;localStorage.setItem("v20_hist",JSON.stringify(hist));renderHistory()}}
function exportCSV(){const hist=JSON.parse(localStorage.getItem("v20_hist")||"[]");const csv=["data;stake;equilibrio;combo;supernova;falco;esito",...hist.map(h=>`"${h.ts}";${h.stake};${h.eq};${h.bo};${h.va};${h.fx||0};${h.esito}`)].join("\n");const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8;"}));a.download="dm_omega_v20_registro.csv";a.click()}
function resetAll(){photos=[];lastTickets=[];localStorage.removeItem("v20_hist");document.getElementById("voiceText").value="";document.getElementById("thumbs").innerHTML="";document.getElementById("ticketsBox").innerHTML="";document.getElementById("briefBox").textContent="Briefing tattico in attesa...";buildRows();renderHistory();setStatus("Reset completato: registro pulito.")}

function schedaTesto(){const stake=parseFloat(document.getElementById("stake").value)||5;const matches=getMatches();const nova=lastTickets[2]||{};const falco=lastTickets[3]||{};const molt=Number(nova.moltiplicatore||0);const rows=(nova.gambe||[]).map((g,i)=>`${i+1}. ${g.match} — ${g.mercato} @${Number(g.quota).toFixed(2)}`);const rowsFx=(falco.gambe||[]).map((g,i)=>`${i+1}. ${g.match} — 🦅 ${g.mercato} @${Number(g.quota).toFixed(2)}`);return ["BOLLETTA VIRTUALE V20 — Scheda Ordinata","Progetto Diego Martinez e Davide Santos",`Data: ${new Date().toLocaleString("it-IT")}`,"",...rows,"",`Vincita protezione virtuale ${stake.toFixed(2).replace(".",",")}€ → ${(molt*stake).toFixed(2).replace(".",",")}€ simulati (x${molt.toFixed(2)})`,"","🦅 Firma Falco — Scelta V20:",...rowsFx,`Vincita virtuale ${stake.toFixed(2).replace(".",",")}€ → ${(Number(falco.moltiplicatore||0)*stake).toFixed(2).replace(".",",")}€ simulati (x${Number(falco.moltiplicatore||0).toFixed(2)})`,"Simulazione statistica virtuale: nessuna garanzia di vincita · Solo 18+ · Gioca responsabilmente."].join("\n")}

async function copySchedaOrdinata(){if(!lastTickets.length){setStatus("Prima simula, poi copia la scheda.");return}const testo=schedaTesto();try{await navigator.clipboard.writeText(testo);setStatus("Scheda ordinata copiata.")}catch(e){const ta=document.createElement("textarea");ta.value=testo;document.body.appendChild(ta);ta.select();document.execCommand("copy");ta.remove();setStatus("Scheda ordinata copiata.")}}
function stampaScheda(){if(!lastTickets.length){setStatus("Prima simula, poi stampa la scheda.");return}const esc=t=>t.replace(/&/g,"&amp;").replace(/</g,"&lt;");document.getElementById("schedaPrint").innerHTML="<h1>DM Omega V20 — Bunker Simulazioni</h1><pre style=\"white-space:pre-wrap;font-family:Georgia,serif\">"+esc(schedaTesto())+"</pre><p>Briefing tattico:</p><pre style=\"white-space:pre-wrap;font-family:Georgia,serif\">"+esc(document.getElementById("briefBox").textContent)+"</pre>";window.print()}
function setStatus(m){document.getElementById("statusMsg").textContent=m}
buildRows();renderHistory();
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js');}
let p;window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();p=e;let b=document.createElement('button');b.textContent='📲 Installa Bunker V20';b.style.cssText='position:fixed;bottom:16px;right:16px;z-index:9999;background:#ffb703;color:#050814;font-weight:800;padding:14px 18px;border-radius:14px;border:0';b.onclick=async()=>{b.remove();p.prompt();await p.userChoice;};document.body.appendChild(b);});
</script></body></html>"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
    
