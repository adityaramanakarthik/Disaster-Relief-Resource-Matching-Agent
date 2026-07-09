# Disaster Relief Resource Matching Agent

This project implements a local, Llama-backed disaster relief resource matching system. It combines a deterministic priority-based greedy matching loop with LLM-based validation through Ollama.

## Features
- Thread-safe in-memory state management for inventory and requests
- Strictly typed Pydantic models for requests, resources, and matches
- Resilient Ollama client with retry logic and JSON-mode validation
- Receiver and resource-agent modules for ingestion and inventory updates
- Pytest coverage for matching and agent behavior

## Setup
1. Create and activate a virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Ensure Ollama is running locally at `http://localhost:11434`.
4. Run tests with `pytest`.

## Example Run
```bash
python main.py
```
