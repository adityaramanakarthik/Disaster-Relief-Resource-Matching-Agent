from __future__ import annotations

from flask import Flask, redirect, render_template_string, request, url_for

from agents.orchestrator import Orchestrator
from agents.receiver import ReceiverAgent
from core.resource_store import ResourceStore
from core.types import ResourceItem


HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ReliefMatch</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Bebas+Neue&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #07111f;
      --panel: rgba(18, 35, 58, 0.92);
      --ink: #e8eef6;
      --muted: #8fa3b8;
      --accent: #3b9eff;
      --accent-2: #1d6fd8;
      --accent-soft: #7cc4ff;
      --border: rgba(59, 158, 255, 0.28);
      --panel-tint: #12233a;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: 'Segoe UI', Arial, sans-serif;
      background:
        radial-gradient(circle at top left, rgba(59,158,255,0.35) 0%, transparent 42%),
        radial-gradient(circle at top right, rgba(29,111,216,0.28) 0%, transparent 40%),
        linear-gradient(165deg, #0a1628 0%, #0c1a2e 45%, #061018 100%);
      color: var(--ink);
      min-height: 100vh;
      padding: 24px;
    }
    body::before {
      content: '';
      position: fixed; inset: 0;
      background-image: linear-gradient(rgba(255,255,255,.04) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.04) 1px, transparent 1px);
      background-size: 30px 30px;
      pointer-events: none;
      opacity: 0.16;
    }
    .shell { max-width: 1400px; margin: 0 auto; background: rgba(10, 22, 40, 0.72); border: 1px solid rgba(124,196,255,0.22); border-radius: 24px; padding: 22px; backdrop-filter: blur(12px); box-shadow: 0 20px 60px rgba(0,0,0,0.35); }
    .hero { display: flex; justify-content: space-between; gap: 16px; align-items: center; padding: 20px 24px; background: linear-gradient(135deg, #1d6fd8 0%, #3b9eff 55%, #7cc4ff 100%); color: white; border-radius: 22px; margin-bottom: 20px; box-shadow: 0 18px 40px rgba(29,111,216,.35); }
    .hero h1 { margin: 0 0 6px; font-size: 28px; }
    .hero p { margin: 0; opacity: 0.95; }
    .badge { padding: 8px 12px; border-radius: 999px; background: rgba(255,255,255,.22); font-weight: 700; }
    .layout { display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 20px; }
    .panel { background: linear-gradient(135deg, rgba(18,35,58,0.96), rgba(10,22,40,0.94)); border-radius: 20px; padding: 18px; box-shadow: 0 14px 40px rgba(0,0,0,.25); border: 1px solid var(--border); color: var(--ink); }
    .panel h2, .panel h3 { margin-top: 0; color: var(--ink); }
    .muted { color: var(--muted); font-size: 0.95rem; }
    .form-grid { display: grid; gap: 12px; }
    .field { display: grid; gap: 6px; }
    label { font-weight: 700; color: var(--ink); }
    input, select, textarea { width: 100%; padding: 10px 12px; border-radius: 12px; border: 1px solid var(--border); background: rgba(7, 17, 31, 0.85); color: var(--ink); font-size: 0.98rem; }
    textarea { min-height: 82px; resize: vertical; }
    .chip-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
    .chip { padding: 6px 10px; border-radius: 999px; background: rgba(59,158,255,0.18); color: #7cc4ff; font-size: 0.86rem; font-weight: 700; }
    .urgency { display: flex; gap: 8px; flex-wrap: wrap; }
    .urgency select { max-width: 220px; }
    .button { border: none; border-radius: 999px; padding: 10px 14px; font-weight: 700; cursor: pointer; color: white; background: linear-gradient(135deg, var(--accent), var(--accent-2)); }
    .button.secondary { background: linear-gradient(135deg, #5aa8e8, #2b7fd4); }
    .queue { display: grid; gap: 10px; max-height: 320px; overflow: auto; padding-right: 4px; }
    .request-card { border: 1px solid var(--border); border-radius: 14px; padding: 12px; background: rgba(18, 35, 58, 0.75); color: var(--ink); }
    .request-card strong { display: block; margin-bottom: 4px; }
    .progress { width: 100%; height: 8px; background: rgba(59,158,255,0.15); border-radius: 999px; overflow: hidden; margin-top: 6px; }
    .progress > span { display: block; height: 100%; background: linear-gradient(90deg, #1d6fd8, #7cc4ff); border-radius: inherit; }
    .processing-section { margin-top: 14px; border-top: 1px solid var(--border); padding-top: 14px; }
    .feed-list { display: grid; gap: 9px; margin-top: 8px; }
    .feed-card { border: 1px solid var(--border); border-radius: 14px; padding: 10px 12px; background: rgba(18, 35, 58, 0.75); box-shadow: inset 0 1px 0 rgba(255,255,255,.04); color: var(--ink); }
    .feed-card strong { display: block; margin-bottom: 3px; }
    .feed-meta { display: inline-flex; align-items: center; gap: 6px; margin-bottom: 4px; font-size: 0.77rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
    .feed-meta.info { color: #7cc4ff; }
    .feed-meta.success { color: #7cc4ff; }
    .feed-meta.warning { color: #7cc4ff; }
    .feed-badge { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; border-radius: 999px; background: rgba(59,158,255,.15); color: #7cc4ff; font-size: .76rem; font-weight: 700; }
    .status-pill { display: inline-block; padding: 5px 9px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }
    .status-available { background: rgba(59,158,255,0.18); color: #7cc4ff; }
    .status-deployed { background: rgba(59,158,255,0.12); color: #7cc4ff; }
    .resource-table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 0.95rem; color: var(--ink); }
    .resource-table th, .resource-table td { padding: 10px 8px; border-bottom: 1px solid var(--border); text-align: left; }
    .resource-table th { color: var(--muted); font-weight: 700; text-transform: uppercase; font-size: 0.75rem; }
    .stack { display: grid; gap: 12px; }
    .result { margin-top: 16px; border-radius: 16px; padding: 14px; background: rgba(18, 35, 58, 0.85); border: 1px solid #7cc4ff; color: var(--ink); }
    .result h3 { margin: 0 0 6px; }
    .log-list { display: grid; gap: 8px; margin: 0; padding-left: 18px; }
    .action-card { border: 1px solid var(--border); border-radius: 16px; padding: 12px; background: rgba(18, 35, 58, 0.75); color: var(--ink); }
    .site-nav {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 10px; margin-bottom: 14px; padding: 10px 14px;
      background: rgba(10, 22, 40, 0.55); border: 1px solid rgba(124, 196, 255, 0.28);
      border-radius: 14px;
    }
    .site-nav .nav-brand {
      font-family: "Bebas Neue", Impact, sans-serif;
      color: #f7fafc; font-weight: 700; letter-spacing: 0.08em; text-decoration: none; font-size: 1.35rem;
    }
    .site-nav .nav-brand span { color: #7cc4ff; font-weight: 700; }
    .site-nav .nav-links { display: flex; flex-wrap: wrap; gap: 8px; }
    .site-nav a.nav-link {
      color: #c5dff5; text-decoration: none; font-size: 0.86rem; font-weight: 700;
      padding: 7px 11px; border-radius: 8px; border: 1px solid transparent;
      cursor: pointer;
    }
    .site-nav a.nav-link:hover {
      color: #7cc4ff; border-color: rgba(124, 196, 255, 0.4); background: rgba(59, 158, 255, 0.12);
    }
    .site-nav a.nav-link.here {
      color: #fff; background: linear-gradient(135deg, #3b9eff, #1d6fd8); border-color: transparent;
    }
    .site-footer {
      margin-top: 18px; padding-top: 12px; border-top: 1px solid rgba(124, 196, 255, 0.25);
      color: #c5dff5; font-size: 0.88rem;
    }
    .site-footer a { color: #7cc4ff; font-weight: 700; text-decoration: none; margin: 0 4px; }
    .site-footer a:hover { text-decoration: underline; }
    .site-footer .authors {
      margin-top: 8px; font-size: 0.78rem; color: #a8bdd0; line-height: 1.45;
    }
    .site-footer .attribution {
      margin-top: 6px; font-size: 0.72rem; color: #8fa3b8; line-height: 1.4; max-width: 52rem;
    }
    .audience-note {
      margin: 0 0 16px;
      padding: 12px 16px;
      border-radius: 12px;
      border: 1px solid rgba(124, 196, 255, 0.45);
      background: rgba(10, 22, 40, 0.55);
      color: #dceefc;
      font-size: 0.92rem;
      line-height: 1.45;
    }
    .audience-note a {
      color: #7cc4ff;
      font-weight: 700;
      text-decoration: none;
    }
    .audience-note a:hover { text-decoration: underline; }
  </style>
</head>
<body>
  <div class="shell">
    <nav class="site-nav" aria-label="ReliefMatch apps">
      <a class="nav-brand" href="http://localhost:8080" target="_self">RELIEF<span>MATCH</span></a>
      <div class="nav-links">
        <a class="nav-link" href="http://localhost:8080" target="_self">Home</a>
        <a class="nav-link" href="http://localhost:8501" target="_self">Individuals</a>
        <a class="nav-link here" href="http://localhost:5050" target="_self">Organizations</a>
      </div>
    </nav>

    <div class="audience-note">
      This portal is for <strong>organizations managing resources and requests</strong> — not for coordinating personal help.
      If you need assistance, go to the
      <a href="http://localhost:8501" target="_self">Individuals</a> tab.
    </div>

    <div class="hero">
      <div>
        <h1>Disaster Relief Request Portal</h1>
        <p>Grounded by a live resource database, this command-center view tracks incoming requests and active inventory in real time.</p>
      </div>
      <div class="badge">⚡ Live Operations</div>
    </div>

    <div class="layout">
      <div class="panel">
        <h2>🧭 Active Support Requests</h2>
        <p class="muted">Capture a new support request and monitor the queue as the system searches for the best matching source.</p>

        <div class="form-grid">
          <form action="/submit" method="post">
            <div class="field">
              <label>Victim Group</label>
              <input name="victim_group" required placeholder="hospital, shelter, community" />
            </div>
            <div class="field">
              <label>Description</label>
              <textarea name="description" rows="3" required placeholder="Describe the emergency support need"></textarea>
            </div>
            <div class="field">
              <label>Requested Resource</label>
              <input name="requested_resource" list="resource-suggestions" required placeholder="oxygen cylinder, water, shelter" />
              <datalist id="resource-suggestions">
                {% for suggestion in resource_suggestions %}
                  <option value="{{ suggestion }}"></option>
                {% endfor %}
              </datalist>
              <div class="chip-row">
                <span class="chip">🧪 medical</span>
                <span class="chip">🥫 food</span>
                <span class="chip">🏕️ shelter</span>
              </div>
            </div>
            <div class="field">
              <label>Quantity Needed</label>
              <input name="quantity_needed" type="number" min="1" required value="5" />
            </div>
            <div class="field">
              <label>Location</label>
              <input name="location" required placeholder="Zone A" />
            </div>
            <div class="field">
              <label>Urgency Level</label>
              <div class="urgency">
                <select name="urgency_level">
                  <option value="1">🟢 1 - Low</option>
                  <option value="2">🟡 2 - Moderate</option>
                  <option value="3">🟠 3 - High</option>
                  <option value="4">🔴 4 - Severe</option>
                  <option value="5" selected>🚨 5 - Critical</option>
                </select>
              </div>
            </div>
            <button class="button" type="submit">Request Support</button>
          </form>
        </div>

        <h3>📋 Request Queue</h3>
        {% if request_queue %}
          <div class="queue">
            {% for item in request_queue %}
              <div class="request-card">
                <strong>{{ item.victim_group }} · {{ item.requested_resource }}</strong>
                <div class="muted">{{ item.description }} · {{ item.location }}</div>
                <div class="muted">Urgency {{ item.urgency_level }} · Qty {{ item.quantity_needed }}</div>
                <div class="progress"><span style="width: {{ item.progress_width }}%"></span></div>
                <div class="muted" style="margin-top: 6px;">{{ item.status }}</div>
              </div>
            {% endfor %}
          </div>
        {% else %}
          <div class="muted">No requests have been submitted yet.</div>
        {% endif %}

        <div class="processing-section">
          <h3>⚙️ Processing Live Feed</h3>
          <div class="muted">Watch the LLM decision flow and the agent hand-offs as each request is processed.</div>
          {% if processing_feed %}
            <div class="feed-list">
              {% for step in processing_feed %}
                <div class="feed-card">
                  <div class="feed-meta {{ step.tone }}">
                    <span class="feed-badge">{{ step.agent }}</span>
                    {{ step.title }}
                  </div>
                  <strong>{{ step.detail }}</strong>
                </div>
              {% endfor %}
            </div>
          {% else %}
            <div class="muted" style="margin-top: 8px;">The processing stream will appear here after the next request is submitted.</div>
          {% endif %}
        </div>
      </div>

      <div class="panel">
        <h2>📦 Resource Inventory</h2>
        <p class="muted">Manage the grounding sources that the matching engine can use for real allocations.</p>

        <div class="stack">
          <div class="action-card">
            <h3>➕ Add Resource</h3>
            <form action="/resources/add" method="post" class="form-grid">
              <div class="field">
                <label>Resource ID</label>
                <input name="resource_id" placeholder="res-22" required />
              </div>
              <div class="field">
                <label>Name</label>
                <input name="resource_name" placeholder="Portable Water Filter" required />
              </div>
              <div class="field">
                <label>Category</label>
                <input name="resource_category" placeholder="water" required />
              </div>
              <div class="field">
                <label>Quantity</label>
                <input name="resource_quantity" type="number" min="1" value="20" required />
              </div>
              <div class="field">
                <label>Location</label>
                <input name="resource_location" placeholder="Zone B" required />
              </div>
              <button class="button secondary" type="submit">Add Resource</button>
            </form>
          </div>

          <div class="action-card">
            <h3>🗑️ Remove Resource</h3>
            <form action="/resources/remove" method="post" class="form-grid">
              <div class="field">
                <label>Resource ID</label>
                <input name="resource_id" placeholder="resource id" required />
              </div>
              <button class="button" type="submit">Remove Resource</button>
            </form>
          </div>

          <div class="action-card">
            <h3>📊 Inventory Table</h3>
            {% if resources %}
              <table class="resource-table">
                <thead>
                  <tr>
                    <th>Resource</th>
                    <th>Type</th>
                    <th>Qty</th>
                    <th>Zone</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {% for resource in resources %}
                    <tr>
                      <td>{{ resource.name }}</td>
                      <td>{{ resource.category }}</td>
                      <td>{{ resource.quantity }}</td>
                      <td>{{ resource.location }}</td>
                      <td><span class="status-pill {% if resource.quantity > 0 %}status-available{% else %}status-deployed{% endif %}">{% if resource.quantity > 0 %}Available{% else %}Deployed{% endif %}</span></td>
                    </tr>
                  {% endfor %}
                </tbody>
              </table>
            {% else %}
              <div class="muted">No resources are currently in the database.</div>
            {% endif %}
          </div>
        </div>

        <h3>📝 Allocation Log</h3>
        {% if allocation_log %}
          <ul class="log-list">
            {% for entry in allocation_log %}
              <li>Resource {{ entry.resource_id }} allocated {{ entry.quantity }} units; remaining {{ entry.remaining }}</li>
            {% endfor %}
          </ul>
        {% else %}
          <div class="muted">No allocations yet.</div>
        {% endif %}
      </div>
    </div>

    {% if result %}
      <div class="result">
        <h3>✅ Allocation Result</h3>
        <div><strong>Status:</strong> {{ result.status }}</div>
        <div><strong>Allocated Quantity:</strong> {{ result.quantity_allocated }}</div>
        <div><strong>Resource ID:</strong> {{ result.resource_id }}</div>
        <div><strong>Reason:</strong> {{ result.confidence_reasoning }}</div>
      </div>
    {% endif %}

    <div class="site-footer">
      RELIEFMATCH ·
      <a href="http://localhost:8080" target="_self">Home</a>
      <a href="http://localhost:8501" target="_self">Individuals</a>
      <a href="http://localhost:5050" target="_self">Organizations</a>
      <div class="authors">
        Authors: Aditya Ramana Karthik (155), Divyansh Kaushik (173), Ghanshyam Saraswat (109)
      </div>
      <div class="attribution">
        Property of Aditya Ramana Karthik (155), Divyansh Kaushik (173), and Ghanshyam Saraswat (109),
        in partial fulfillment of the requirements of HIMSHIKHAR 2026 at IIT Mandi with MASAI SCHOOL.
      </div>
    </div>
  </div>
</body>
</html>
"""


def build_processing_feed(request_payload: dict[str, object], result: object | None) -> list[dict[str, str]]:
    request_name = str(request_payload.get("requested_resource") or "support request")
    location = str(request_payload.get("location") or "unknown")
    victim_group = str(request_payload.get("victim_group") or "unknown")

    steps = [
        {
            "agent": "Receiver Agent",
            "title": "Request captured",
            "detail": f"Received a {victim_group} request for {request_name} in {location}.",
            "tone": "info",
        },
        {
            "agent": "Orchestrator",
            "title": "Routing to matcher",
            "detail": "The request is being evaluated against the live inventory and urgency profile.",
            "tone": "info",
        },
        {
            "agent": "LLM Evaluator",
            "title": "Compatibility review",
            "detail": "The LLM decision layer is reviewing the best resource match and confidence score.",
            "tone": "info",
        },
    ]

    if result is None:
        steps.append(
            {
                "agent": "Matching Engine",
                "title": "Search completed",
                "detail": "No compatible source was available within the current inventory constraints.",
                "tone": "warning",
            }
        )
    else:
        steps.append(
            {
                "agent": "Matching Engine",
                "title": "Allocation prepared",
                "detail": f"Matched {request_name} with {getattr(result, 'resource_id', 'resource')} and prepared {getattr(result, 'quantity_allocated', 0)} unit(s).",
                "tone": "success",
            }
        )

    return steps


def create_app(resource_store_path: str | None = None) -> Flask:
    app = Flask(__name__)
    resource_store = ResourceStore(resource_file_path=resource_store_path)

    default_resources = [
        ResourceItem(id="res-1", name="Oxygen Cylinder", category="medical", quantity=50, location="Zone A"),
        ResourceItem(id="res-2", name="Emergency Rations", category="food", quantity=100, location="Zone B"),
        ResourceItem(id="res-3", name="First Aid Kit", category="medical", quantity=30, location="Zone A"),
        ResourceItem(id="res-4", name="Blankets", category="shelter", quantity=80, location="Zone A"),
        ResourceItem(id="res-5", name="High-Capacity Tents", category="shelter", quantity=25, location="Zone C"),
        ResourceItem(id="res-6", name="Potable Water Tanker (5000L)", category="water", quantity=4, location="Zone C"),
        ResourceItem(id="res-7", name="Water Purification Tablets (Box)", category="water", quantity=200, location="Zone B"),
        ResourceItem(id="res-8", name="Portable Diesel Generator (5kW)", category="power", quantity=15, location="Zone C"),
        ResourceItem(id="res-9", name="Diesel Fuel (50L Drum)", category="fuel", quantity=40, location="Zone C"),
        ResourceItem(id="res-10", name="Hydraulic Rescue Tool", category="rescue", quantity=8, location="Zone A"),
        ResourceItem(id="res-11", name="Rubble Clearing Excavator", category="heavy_machinery", quantity=2, location="Zone D"),
        ResourceItem(id="res-12", name="Swiftwater Rescue Boat", category="rescue", quantity=5, location="Zone B"),
        ResourceItem(id="res-13", name="Satellite Phone", category="communication", quantity=25, location="Zone A"),
        ResourceItem(id="res-14", name="VHF Radio Base Station", category="communication", quantity=5, location="Zone B"),
        ResourceItem(id="res-15", name="Mobile Cell Tower (COW)", category="communication", quantity=1, location="Zone D"),
        ResourceItem(id="res-16", name="All-Terrain Cargo Truck", category="transport", quantity=12, location="Zone D"),
        ResourceItem(id="res-17", name="Medevac Helicopter", category="transport", quantity=2, location="Zone A"),
        ResourceItem(id="res-18", name="Urban Search & Rescue Team", category="personnel", quantity=4, location="Zone B"),
        ResourceItem(id="res-19", name="Trauma Surgical Team", category="personnel", quantity=2, location="Zone A"),
        ResourceItem(id="res-20", name="Portable Latrine Unit", category="sanitation", quantity=50, location="Zone C"),
        ResourceItem(id="res-21", name="Biohazard Disposal Kits", category="sanitation", quantity=120, location="Zone A"),
    ]

    existing_resources = resource_store.load_resources()
    if not existing_resources:
        resource_store.save_resources(default_resources)
    else:
        existing_ids = {resource.id for resource in existing_resources}
        missing_resources = [resource for resource in default_resources if resource.id not in existing_ids]
        if missing_resources:
            resource_store.save_resources(existing_resources + missing_resources)

    receiver = ReceiverAgent()
    orchestrator = Orchestrator(receiver=receiver)
    request_history: list[dict[str, object]] = []

    def refresh_inventory() -> None:
        resources = resource_store.load_resources()
        orchestrator.bootstrap_inventory(resources)

    def build_request_queue() -> list[dict[str, object]]:
        return [
            {
                "victim_group": item["victim_group"],
                "requested_resource": item["requested_resource"],
                "description": item["description"],
                "location": item["location"],
                "urgency_level": item["urgency_level"],
                "quantity_needed": item["quantity_needed"],
                "progress_width": min(100, 30 + int(item["urgency_level"]) * 12),
                "status": item["status"],
            }
            for item in request_history
        ]

    def build_processing_view() -> list[dict[str, str]]:
        if not request_history:
            return []
        return list(request_history[-1].get("processing_feed", []))

    refresh_inventory()

    @app.get("/")
    def home() -> str:
        return render_template_string(
            HTML_TEMPLATE,
            result=None,
            resources=list(orchestrator.state_manager.get_available_inventory().values()),
            allocation_log=orchestrator.state_manager.get_allocation_log(),
            request_queue=build_request_queue(),
            processing_feed=build_processing_view(),
            resource_suggestions=[
                "oxygen cylinder",
                "ration",
                "blanket",
                "water",
                "generator",
                "tent",
                "rescue",
                "satellite phone",
            ],
        )

    @app.post("/submit")
    def submit_request() -> str:
        request_payload = {
            "id": f"req-{len(receiver.get_pending_requests()) + 1}",
            "victim_group": request.form.get("victim_group", "unknown"),
            "description": request.form.get("description", ""),
            "requested_resource": request.form.get("requested_resource", ""),
            "quantity_needed": int(request.form.get("quantity_needed", 1)),
            "location": request.form.get("location", "unknown"),
            "urgency_level": int(request.form.get("urgency_level", 1)),
        }
        incoming_request = receiver.ingest_request(request_payload)
        result = orchestrator.process_once(incoming_request)
        processing_feed = build_processing_feed(request_payload, result)
        request_history.append(
            {
                "victim_group": request_payload["victim_group"],
                "requested_resource": request_payload["requested_resource"],
                "description": request_payload["description"],
                "location": request_payload["location"],
                "urgency_level": request_payload["urgency_level"],
                "quantity_needed": request_payload["quantity_needed"],
                "status": "Matched" if result is not None else "Searching for compatible source",
                "processing_feed": processing_feed,
            }
        )
        if result is not None:
            resource_store.save_resources(list(orchestrator.state_manager.get_available_inventory().values()))
        return render_template_string(
            HTML_TEMPLATE,
            result=result,
            resources=list(orchestrator.state_manager.get_available_inventory().values()),
            allocation_log=orchestrator.state_manager.get_allocation_log(),
            request_queue=build_request_queue(),
            processing_feed=processing_feed,
            resource_suggestions=[
                "oxygen cylinder",
                "ration",
                "blanket",
                "water",
                "generator",
                "tent",
                "rescue",
                "satellite phone",
            ],
        )

    @app.post("/resources/add")
    def add_resource() -> str:
        resource_store.add_resource(
            ResourceItem(
                id=request.form.get("resource_id", ""),
                name=request.form.get("resource_name", ""),
                category=request.form.get("resource_category", ""),
                quantity=int(request.form.get("resource_quantity", 1)),
                location=request.form.get("resource_location", ""),
            )
        )
        refresh_inventory()
        refresh_inventory()
        return redirect(url_for("home"))

    @app.post("/resources/remove")
    def remove_resource() -> str:
        resource_store.remove_resource(request.form.get("resource_id", ""))
        refresh_inventory()
        return redirect(url_for("home"))

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5050, use_reloader=False)
