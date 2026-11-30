# Personalized AI-Powered Learning Path Generator

A web platform that builds a personalized, prerequisite-correct learning roadmap for any goal (for example "Data Science") and explains every recommendation. It combines a **knowledge graph**, **DAG-based prerequisite ordering**, **retrieval-augmented generation (RAG)** and an **explainable-AI (XAI)** layer, so the curriculum stays grounded in real course data instead of LLM guesses.

Research paper: *"Personalized AI Powered Learning Path Generator"* by Parth Jadhav and Vanitha M (VIT Vellore), prepared for the IET SET conference. The paper is in [`docs/paper_IET_SET.pdf`](docs/paper_IET_SET.pdf).

![System architecture](docs/images/system_architecture.png)

## Why

LLMs can suggest learning resources, but they hallucinate courses and ignore prerequisite order. This system grounds every step in a curated course database and a prerequisite graph, then uses the LLM only to explain.

## How it works

1. **Knowledge graph.** `build_knowledge_graph.py` reads courses and modules from MySQL, extracts prerequisite relations (exact matching plus Gemini ontology extraction) and builds a NetworkX directed graph (`knowledge_graph.graphml`).
2. **DAG ordering.** Topological traversal of the graph guarantees prerequisites always come first.
3. **RAG.** Course content is embedded with Sentence Transformers and stored in ChromaDB; relevant chunks are retrieved for each goal and question.
4. **Explainable AI.** Each recommended step gets a natural-language reason. Explanations are cached in MySQL (`explainabilitycache`) so repeat requests skip the LLM call.
5. **Two dashboards.** Students get their roadmap and a chat assistant. Teachers can upload course material (PDF) to extend the curriculum.

![Prerequisite DAG](docs/images/dag_visualization.png)

## Results (from the paper, 30 evaluation queries)

| Metric | Result |
|---|---|
| Prerequisite satisfaction | **100%** (28/28 edges satisfied) |
| Retrieval hit rate | **100%** |
| Context precision | 55.2% |
| Avg. retrieval latency (ChromaDB) | 211.1 ms |
| Knowledge-graph traversal latency | ~5 µs |
| Repeat explanation latency with cache | 5.06 s → **89.6 ms** |

## Tech stack

Python · Flask · MySQL · NetworkX · PyVis · ChromaDB · Sentence Transformers · Google Gemini API · Vanilla JavaScript

## Project structure

```
├── app.py                     Flask backend (student + teacher dashboards, REST API)
├── build_knowledge_graph.py   Builds knowledge_graph.graphml from the course DB
├── setup_vectordb.py          Embeds course content into ChromaDB
├── DAG.py, DAG_mat.py         Interactive / static DAG visualizations
├── prereqs.py, update_full_prereqs.py, create_chat_cache_table.py   DB helpers
├── schema.sql                 MySQL schema (tables only, no data)
├── templates/, static/        Frontend
└── docs/                      Paper, technical analysis, knowledge-graph guide, diagrams
```

## Run locally

```bash
python -m venv venv
venv\Scripts\activate            # Windows (source venv/bin/activate on Linux/macOS)
pip install -r requirements.txt

# 1. Configure your environment variables
copy .env.example .env           # fill in GOOGLE_API_KEY and local/cloud DB settings

# 2. Seed curriculum & Knowledge Graph (also auto-runs on app startup if DB is empty)
python seed_expanded_curriculum.py
python setup_vectordb.py

# 3. Start the app
python app.py
```

## Deploy to Cloud (GitHub + TiDB Cloud + Render)

Full step-by-step deployment instructions are in [DEPLOYMENT.md](DEPLOYMENT.md):

1. **GitHub Repository**: `https://github.com/vineelreddy1/PathForge-AI.git`
2. **Database (TiDB Cloud Starter)**: Create/open your TiDB cluster, copy `DB_HOST`, `DB_PORT` (`4000`), `DB_USER`, and `DB_PASSWORD`, and set `DB_NAME=learning_path_generator` (do not use `sys`). TLS is auto-enabled via `certifi`, and `init_cloud_db()` automatically creates all 5 tables and seeds all 8 CSE/AI tracks on first boot.
3. **Web Service (Render)**: Connect the GitHub repo as a **Blueprint** (`render.yaml`) or Python Web Service:
   - **Build Command**: `pip install -r requirements.txt && python setup_vectordb.py`
   - **Start Command**: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`
   - **Environment Variables**: `GOOGLE_API_KEY`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`

## License

MIT, see [LICENSE](LICENSE).
