from flask import Flask, request, jsonify, render_template_string, Response
import json, os, re, requests

app = Flask(__name__)
API_KEY = os.environ.get("LLM_API_KEY", "").strip()
API_URL = os.environ.get("LLM_API_URL", "https://openrouter.ai/api/v1/chat/completions").strip()
MODELLO = os.environ.get("LLM_MODEL", "qwen/qwen3.8-27b").strip()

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
        ("🦅 Firma Falco — Mercato Libero", "q_fx", "m_fx", "Under/Over · Doppia Chance · Gol/No Gol a scelta"),
    ]
    tickets = []
    for nome, q_key, m_key, tag in profili:
        molt = 1.0
        gambe = []
        for idx, p in enumerate(partite[:5], start=1):
            q = _safe_float(p.get(q_key), 1.30)
            molt *= q
            gambe.append({"slot": idx, "match": str(p.get("match") or f"Match {idx}").strip(),
                          "mercato": str(p.get(m_key) or tag).strip(), "quota": round(q, 2)})
        tickets.append({"profilo": nome, "tag": tag, "moltiplicatore": round(molt, 2),
                        "ritorno_simulato": round(stake * molt, 2), "gambe": gambe})
    return tickets

@app.get("/")
def home():
    return render_template_string(HTML, modello=MODELLO, ai_attiva=bool(API_KEY))
    
