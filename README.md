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

# 1. Create the database
mysql -u root -p -e "CREATE DATABASE learning_path_generator"
mysql -u root -p learning_path_generator < schema.sql

# 2. Add your keys
copy .env.example .env           # then fill in GOOGLE_API_KEY and DB_PASSWORD

# 3. Load your course data into the tables, then build the graph and vector store
python build_knowledge_graph.py
python setup_vectordb.py

# 4. Start the app
python app.py
```

Course datasets are not included in this repository.

## License

MIT, see [LICENSE](LICENSE).
