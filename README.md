# Disaster Relief Resource-Matching Agent

AI-assisted matching of disaster relief **needs** to available **resources**, with humans in the loop for sensitive decisions.

This repository unifies two complementary interfaces behind one landing page:

| Path | Audience | Stack | Port |
|------|----------|-------|------|
| [DRA_1](DRA_1/) | **Individuals** who need help | Streamlit chat agent | `8501` |
| [DRA_2](DRA_2/) | **Organizations** managing inventory & requests | Flask operations portal | `5000` |
| [landing](landing/) | Product overview & entry | Static page | `8080` |

## Who it's for

- **Individuals** — describe what you need in natural language; the Streamlit agent gathers missing details, retrieves survival guidance, and recommends resources from inventory.
- **Organizations** — submit and track support requests, manage live inventory, and watch the matching engine allocate resources in a command-center view.

## Prerequisites

1. **Python 3.10+**
2. **[Ollama](https://ollama.com/)** running locally (`http://localhost:11434`) with a model pulled, e.g.:
   ```bash
   ollama pull llama3.1:8b
   # or for DRA_2 defaults:
   ollama pull llama3.2
   ollama serve
   ```
3. Optional: copy `DRA_2/.env.example` to `DRA_2/.env` and adjust model/endpoint.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

You can also install each app’s deps separately via `DRA_1/requirements.txt` and `DRA_2/requirements.txt`.

## Run (launcher)

From the repo root, with the venv activated and Ollama running:

```bash
python start.py
# or: ./start.sh
```

This starts:

1. **Landing page** → http://localhost:8080  
2. **Individuals (DRA_1)** → http://localhost:8501  
3. **Organizations (DRA_2)** → http://localhost:5000  

Open the landing page, pick your audience, and follow the CTA. Press `Ctrl+C` in the terminal to stop all three processes.

### Run apps separately

```bash
# Individuals
cd DRA_1 && streamlit run app.py

# Organizations
cd DRA_2 && python app.py
```

## How to use

1. Start the launcher (`python start.py`).
2. Open http://localhost:8080.
3. Choose **Need help** (individuals) or **Manage resources** (organizations).
4. Individuals: chat about location, resource, quantity, and urgency.  
   Organizations: add inventory, submit requests, and review matches / allocation logs.

## Project layout

```
├── landing/          # Product landing page
├── DRA_1/            # Streamlit conversational agent (individuals)
├── DRA_2/            # Flask resource portal (organizations)
├── start.py          # Launches landing + both apps
├── start.sh          # Thin shell wrapper
└── requirements.txt  # Combined dependencies
```

See [DRA_1/README.md](DRA_1/README.md) and [DRA_2/README.md](DRA_2/README.md) for architecture, guardrails, and tests.
