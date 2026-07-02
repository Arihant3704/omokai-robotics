"""
Omokai Robotics — Thin Web UI (Flask)
Run: pip install flask && python mission_control/web_ui.py
Open: http://localhost:5000
"""
from __future__ import annotations
import json, logging, os, sys, threading
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from planner import generate_mission_json
from validator import validate_mission
from executor import execute_mission

try:
    from flask import Flask, jsonify, render_template_string, request
except ImportError:
    print("Flask not installed. Run: pip install flask"); sys.exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
logger = logging.getLogger(__name__)
app = Flask(__name__)
LOG_DIR = Path(os.environ.get("LOG_DIR", "./logs")); LOG_DIR.mkdir(parents=True, exist_ok=True)
_missions: list[dict] = []
_lock = threading.Lock()

HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"/>
<title>Omokai Mission Control</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0d1117;--sur:#161b22;--bdr:#30363d;--acc:#58a6ff;--grn:#3fb950;--red:#f78166;--tx:#e6edf3;--mu:#8b949e;}
*{box-sizing:border-box;margin:0;padding:0;}
body{background:var(--bg);color:var(--tx);font-family:'Inter',sans-serif;min-height:100vh;}
header{background:var(--sur);border-bottom:1px solid var(--bdr);padding:16px 32px;display:flex;align-items:center;gap:12px;}
.logo{font-size:1.4rem;font-weight:700;color:var(--acc);} .sub{font-size:.85rem;color:var(--mu);}
.wrap{max-width:960px;margin:0 auto;padding:32px 20px;}
.card{background:var(--sur);border:1px solid var(--bdr);border-radius:10px;padding:24px;margin-bottom:24px;}
.card h2{font-size:1rem;font-weight:600;margin-bottom:16px;}
textarea{width:100%;height:80px;resize:vertical;background:var(--bg);border:1px solid var(--bdr);border-radius:6px;color:var(--tx);font-family:'Inter',sans-serif;font-size:.95rem;padding:10px;}
textarea:focus{outline:none;border-color:var(--acc);}
select{background:var(--bg);border:1px solid var(--bdr);border-radius:6px;color:var(--tx);font-size:.9rem;padding:8px;width:100%;}
label{font-size:.78rem;color:var(--mu);display:block;margin-bottom:4px;}
.row{display:flex;gap:12px;flex-wrap:wrap;} .prow{flex:1;min-width:240px;}
.checks{display:flex;gap:16px;margin-top:10px;align-items:center;flex-wrap:wrap;}
.checks label{display:flex;align-items:center;gap:6px;font-size:.88rem;color:var(--mu);cursor:pointer;}
.checks input{accent-color:var(--acc);width:15px;height:15px;}
.brow{margin-top:14px;display:flex;gap:8px;flex-wrap:wrap;}
button{padding:10px 20px;border-radius:6px;border:none;font-family:'Inter',sans-serif;font-size:.88rem;font-weight:600;cursor:pointer;transition:opacity .15s;}
button:hover{opacity:.85;}
#bs{background:var(--acc);color:#000;}
#bd{background:var(--sur);color:var(--acc);border:1px solid var(--acc);}
#bm{background:var(--sur);color:var(--grn);border:1px solid var(--grn);}
.badge{display:inline-block;padding:4px 12px;border-radius:20px;font-size:.78rem;font-weight:600;margin-bottom:14px;}
.ok  {background:#1a3a2a;color:var(--grn);border:1px solid var(--grn);}
.fail{background:#3a1a1a;color:var(--red);border:1px solid var(--red);}
.dry {background:#1a2a3a;color:var(--acc);border:1px solid var(--acc);}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin-bottom:14px;}
.gi{background:var(--bg);border:1px solid var(--bdr);border-radius:6px;padding:10px 14px;}
.gi .k{font-size:.7rem;color:var(--mu);text-transform:uppercase;letter-spacing:.05em;}
.gi .v{font-size:.94rem;font-weight:500;}
pre{background:var(--bg);border:1px solid var(--bdr);border-radius:6px;padding:14px;font-family:'JetBrains Mono',monospace;font-size:.8rem;overflow-x:auto;max-height:320px;overflow-y:auto;white-space:pre-wrap;}
.errs li{color:var(--red);font-size:.88rem;padding:3px 0;list-style:none;}
.errs li::before{content:"⚠ ";}
.spin{display:inline-block;width:16px;height:16px;border:2px solid var(--bdr);border-top-color:var(--acc);border-radius:50%;animation:spin .7s linear infinite;vertical-align:middle;margin-right:6px;}
@keyframes spin{to{transform:rotate(360deg);}}
table{width:100%;border-collapse:collapse;font-size:.84rem;}
th{text-align:left;padding:8px 12px;color:var(--mu);border-bottom:1px solid var(--bdr);font-weight:500;}
td{padding:9px 12px;border-bottom:1px solid #21262d;}
.tok{color:var(--grn);} .tfail{color:var(--red);} .tdry{color:var(--acc);}
.empty{text-align:center;color:var(--mu);padding:20px;font-size:.88rem;}
.ex-row{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;}
.ex{background:#21262d;border:1px solid var(--bdr);border-radius:20px;color:var(--mu);font-size:.76rem;padding:4px 10px;cursor:pointer;font-family:'Inter',sans-serif;}
.ex:hover{background:var(--sur);color:var(--tx);border-color:var(--acc);}
details summary{cursor:pointer;color:var(--mu);font-size:.83rem;margin-top:10px;}
</style></head>
<body>
<header><div><div class="logo">🚁 Omokai Mission Control</div><div class="sub">NL Prompt → LLM → Validated JSON → PX4 SITL</div></div></header>
<div class="wrap">
  <div class="card">
    <h2>New Mission</h2>
    <div class="row">
      <div class="prow">
        <label for="prompt">Natural-language command</label>
        <textarea id="prompt" placeholder='"Patrol the perimeter loop twice at 15 metres"'></textarea>
        <div class="ex-row" id="exrow"></div>
      </div>
      <div style="width:150px">
        <label for="prov">LLM Provider</label>
        <select id="prov">
          <option value="mock">Mock (offline)</option>
          <option value="gemini">Gemini Flash</option>
          <option value="openai">GPT-4o-mini</option>
          <option value="ollama">Ollama (local)</option>
        </select>
      </div>
    </div>
    <div class="checks">
      <label><input type="checkbox" id="dry"/> Dry run (no flight)</label>
      <label><input type="checkbox" id="multi"/> Multi-agent mode</label>
    </div>
    <div class="brow">
      <button id="bs" onclick="submit_()">🚀 Submit Mission</button>
      <button id="bd" onclick="document.getElementById('dry').checked=true;submit_()">🔍 Dry Run</button>
      <button id="bm" onclick="document.getElementById('multi').checked=true;submit_()">🔳 Multi-Agent</button>
    </div>
  </div>

  <div class="card" id="rp" style="display:none">
    <h2>Result</h2>
    <div id="rc"></div>
  </div>

  <div class="card">
    <h2>Mission History</h2>
    <div id="hist"><div class="empty">No missions yet.</div></div>
  </div>
</div>

<script>
const EX=["Patrol the perimeter loop twice at 15 metres","Find and follow the person below","All three drones sweep in wedge formation","Navigate autonomously to the far end of the room","Inspect the north sector at 20 metres speed 8 m/s"];
const er=document.getElementById('exrow');
EX.forEach(e=>{const b=document.createElement('button');b.className='ex';b.textContent=e;b.onclick=()=>document.getElementById('prompt').value=e;er.appendChild(b);});

async function submit_(){
  const prompt=document.getElementById('prompt').value.trim();
  if(!prompt){alert('Enter a mission prompt.');return;}
  const provider=document.getElementById('prov').value;
  const dry=document.getElementById('dry').checked;
  const multi=document.getElementById('multi').checked;
  const rp=document.getElementById('rp'),rc=document.getElementById('rc');
  rp.style.display='block';
  rc.innerHTML='<span class="spin"></span>Running pipeline...';
  try{
    const r=await fetch('/api/mission',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt,provider,dry_run:dry,multi})});
    const d=await r.json();
    render(d);refreshHist();
  }catch(e){rc.innerHTML=`<p style="color:var(--red)">Error: ${e}</p>`;}
}

function render(d){
  const rc=document.getElementById('rc');
  const badge=d.ok?(d.dry_run?'<span class="badge dry">🔍 DRY RUN — Validated</span>':'<span class="badge ok">✅ Mission Dispatched</span>'):'<span class="badge fail">❌ Validation Failed</span>';
  let h=badge;
  if(d.ok&&d.mission){const m=d.mission;
    h+=`<div class="grid">
      <div class="gi"><div class="k">Vehicle</div><div class="v">${m.vehicle_id}</div></div>
      <div class="gi"><div class="k">Description</div><div class="v">${m.description}</div></div>
      <div class="gi"><div class="k">Waypoints</div><div class="v">${m.waypoint_count} × ${m.repeat}</div></div>
      <div class="gi"><div class="k">Altitude</div><div class="v">${m.altitude_m} m</div></div>
      <div class="gi"><div class="k">Speed</div><div class="v">${m.speed_mps} m/s</div></div>
      ${m.formation?`<div class="gi"><div class="k">Formation</div><div class="v">${m.formation} (${m.agent_count} agents)</div></div>`:''}
      ${m.track_target?`<div class="gi"><div class="k">Track Target</div><div class="v">${m.track_target}</div></div>`:''}
    </div>`;
  }
  if(!d.ok&&d.errors){h+='<ul class="errs">';d.errors.forEach(e=>{h+=`<li>${e}</li>`;});h+='</ul>';}
  if(d.raw_json){h+=`<details><summary>Raw validated JSON</summary><pre>${JSON.stringify(d.raw_json,null,2)}</pre></details>`;}
  rc.innerHTML=h;
}

async function refreshHist(){
  const r=await fetch('/api/missions');const d=await r.json();
  const hb=document.getElementById('hist');
  if(!d.missions||!d.missions.length){hb.innerHTML='<div class="empty">No missions yet.</div>';return;}
  let h='<table><thead><tr><th>Time</th><th>Vehicle</th><th>Description</th><th>Provider</th><th>Status</th></tr></thead><tbody>';
  [...d.missions].reverse().forEach(m=>{
    const cls=m.status==='ok'?'tok':m.status==='dry'?'tdry':'tfail';
    const ic=m.status==='ok'?'✅':m.status==='dry'?'🔍':'❌';
    h+=`<tr><td>${m.time}</td><td>${m.vehicle_id||'—'}</td><td>${(m.description||m.prompt).substring(0,40)}</td><td>${m.provider}</td><td class="${cls}">${ic} ${m.status.toUpperCase()}</td></tr>`;
  });
  h+='</tbody></table>';hb.innerHTML=h;
}
setInterval(refreshHist,5000);
</script>
</body></html>"""


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/mission", methods=["POST"])
def api_mission():
    data = request.get_json()
    prompt   = data.get("prompt", "")
    provider = data.get("provider", "mock")
    dry_run  = data.get("dry_run", True)
    multi    = data.get("multi", False)
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")

    try:
        raw = generate_mission_json(prompt, provider=provider, max_retries=3)
    except Exception as e:
        with _lock: _missions.append({"time": now, "prompt": prompt, "provider": provider, "status": "fail", "vehicle_id": None, "description": None})
        return jsonify({"ok": False, "errors": [str(e)]})

    result = validate_mission(raw)
    if not result.ok:
        with _lock: _missions.append({"time": now, "prompt": prompt, "provider": provider, "status": "fail", "vehicle_id": None, "description": None})
        return jsonify({"ok": False, "errors": result.errors, "raw_json": raw})

    m = result.mission
    summary = {"vehicle_id": m.vehicle_id, "description": m.description, "waypoint_count": len(m.waypoints),
                "repeat": m.repeat, "altitude_m": m.default_altitude_m, "speed_mps": m.default_speed_mps,
                "formation": m.formation.value if m.formation else None, "agent_count": len(m.agents), "track_target": m.track_target}
    status = "dry" if dry_run else "ok"
    with _lock: _missions.append({"time": now, "prompt": prompt, "provider": provider, "status": status, "vehicle_id": m.vehicle_id, "description": m.description})

    if not dry_run:
        address_mode = os.environ.get("PX4_ADDRESS_MODE", "udpout")
        if address_mode == "udp":
            PORTS = {"drone_1": 14540, "drone_2": 14541, "drone_3": 14542, "turtlebot_1": None}
        else:
            PORTS = {"drone_1": 14580, "drone_2": 14581, "drone_3": 14582, "turtlebot_1": None}
        def _run():
            if multi and m.agents:
                import threading as _t
                from formation.formation_manager import compute_formation_waypoints
                from schemas.mission_v1 import MissionV1
                wps_map = {}
                try:
                    for aw in compute_formation_waypoints(m): wps_map[aw.vehicle_id] = aw.waypoints
                except Exception: pass
                threads = []
                for agent in m.agents:
                    wps = wps_map.get(agent.vehicle_id, agent.waypoints or m.waypoints)
                    am = MissionV1(mission_id=f"{m.mission_id}_{agent.vehicle_id}", vehicle_id=agent.vehicle_id,
                                   description=f"{m.description} [{agent.vehicle_id}]", repeat=m.repeat,
                                   default_altitude_m=m.default_altitude_m, default_speed_mps=m.default_speed_mps,
                                   waypoints=wps, return_to_home=m.return_to_home, constraints=m.constraints)
                    t = _t.Thread(target=execute_mission, args=(am,), kwargs={"mavsdk_port": PORTS.get(agent.vehicle_id, 14580)}, daemon=True)
                    threads.append(t)
                for t in threads: t.start()
                for t in threads: t.join()
            else:
                execute_mission(m, mavsdk_port=PORTS.get(m.vehicle_id, 14580))
        threading.Thread(target=_run, daemon=True).start()

    return jsonify({"ok": True, "dry_run": dry_run, "mission": summary, "raw_json": m.model_dump()})


@app.route("/api/missions")
def api_missions():
    with _lock: return jsonify({"missions": list(_missions)})


@app.route("/api/health")
def api_health():
    return jsonify({"status": "ok", "version": "1.0.0"})


if __name__ == "__main__":
    port = int(os.environ.get("WEB_PORT", 5000))
    host = os.environ.get("WEB_HOST", "0.0.0.0")
    print(f"\n{'='*50}\n  Omokai Web UI → http://localhost:{port}\n{'='*50}\n")
    app.run(host=host, port=port, debug=False)
