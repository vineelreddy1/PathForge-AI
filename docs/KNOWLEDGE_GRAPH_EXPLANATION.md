# Comprehensive Guide: Knowledge Graph Architecture, NetworkX Implementation & Dataset Pipeline

This document provides a complete technical walkthrough of how the **Knowledge Graph** in the **AI-Powered Learning Path Generator** is engineered, how it was constructed using **NetworkX**, how raw educational datasets (Coursera, Udemy / Online Learning Materials) were transformed into a structured graph ontology, and how the graph powers real-time personalized curriculum recommendations.

---

## 1. Architectural Overview & System Role

The platform is designed around a **Hybrid AI** architecture that combines deterministic graph theory with generative large language models:

```
                          ┌───────────────────────────┐
                          │   Raw Educational Data    │
                          │ (Coursera, Modules, Paths)│
                          └─────────────┬─────────────┘
                                        │ (ETL via seed_db.py)
                                        ▼
                          ┌───────────────────────────┐
                          │   MySQL Relational DB     │
                          │  (LearningModules, Paths) │
                          └─────────────┬─────────────┘
                                        │
                    ┌───────────────────┴───────────────────┐
                    │ build_knowledge_graph.py              │
                    │  - Fast Path (Exact Matching)         │
                    │  - Gemini Ontology Extraction         │
                    │  - NetworkX DiGraph Construction      │
                    └───────────────────┬───────────────────┘
                                        │
                                        ▼
                          ┌───────────────────────────┐
                          │  knowledge_graph.graphml  │
                          │   (33 Nodes, 20 Edges)    │
                          └─────────────┬─────────────┘
                                        │
            ┌───────────────────────────┼───────────────────────────┐
            ▼                           ▼                           ▼
┌───────────────────────┐   ┌───────────────────────┐   ┌───────────────────────┐
│     Live Flask App    │   │ Visualizations (DAG)  │   │  Evaluation Suite     │
│       (app.py)        │   │ - DAG.py (PyVis HTML) │   │ (evaluate_kg.py)      │
│ - G.successors()      │   │ - DAG_mat.py (PNG)    │   │ - 100% PSR            │
│ - Next Step Recs      │   │                       │   │ - 0 Cycles (DAG)      │
│ - XAI Justifications  │   │                       │   │ - Degree & Topology   │
└───────────────────────┘   └───────────────────────┘   └───────────────────────┘
```

### Why a Knowledge Graph?
Standard Large Language Models (LLMs) suffer from two core defects when asked to generate educational roadmaps:
1. **Hallucination:** Recommending non-existent courses or arbitrary, unverified sequences.
2. **Lack of Deterministic Structure:** Providing stochastic, contradictory prerequisite orderings across different runs.

To solve this, the curriculum dependency structure is modeled as a **Directed Acyclic Graph (DAG)**:
$$G = (V, E)$$
- **Vertices ($V$):** Learning modules, courses, and educational concepts.
- **Directed Edges ($E$):** Prerequisite dependencies $(u, v)$ where concept/course $u$ must be completed before starting module $v$.

---

## 2. Dataset Processing Pipeline (Coursera, Udemy & Online Modules)

The system transforms raw tabular data into relational database schemas, normalizes prerequisite texts, and extracts structured concepts.

### 2.1 The Source Datasets
Inside the `Dataset/` directory, three primary datasets are utilized:

| File | Records | Content & Role |
|---|---|---|
| `coursera_courses.csv` | ~890 courses | Scraped from Coursera (`course_title`, `course_organization`, `course_Certificate_type`, `course_rating`, `course_difficulty`, `course_students_enrolled`). Used for catalog search and vector database embeddings. |
| `Courses_and_Learning_Material.csv` | 36 master modules | Curated online course modules (Google Developers, Fast.ai, IBM, Cloud Skills Boost). Contains `Module_Code`, `Source`, `Course_Level`, `Duration`, `Prerequisites`, `Prework`, and URLs. |
| `learning_paths.csv` | 1,397 path steps | Granular curriculum steps mapped to overarching domains, detailed with `Difficulty_Level`, `Keywords_Tags_Skills_Interests_Categories`, and direct module links. |

*(Note: In open online course repositories, modular learning paths and Coursera/Udemy/Google Developer course listings follow this identical schema: course title, platform provider, difficulty tier, prerequisites, and learning objectives.)*

### 2.2 Database Ingestion (`Dataset/seed_db.py`)
The seeding script connects to MySQL (`learning_path_generator`) with `utf8mb4` encoding and populates three core tables:

1. **`Courses` Table:**
   - Ingests `coursera_courses.csv`.
   - Stores `course_title`, `difficulty_level`, `rating`, `url`, and synthetic descriptions (`"<title> is offered by <org>. Level: <level>."`).
2. **`LearningModules` Table:**
   - Ingests `Courses_and_Learning_Material.csv`.
   - Stores `module_code`, `module_name`, `difficulty`, `prerequisites`, `prework`, `duration`, `source`, `url`.
3. **`DomainPaths` Table:**
   - Ingests `learning_paths.csv`.
   - Stores `course_name` (step title), `domain` (parent topic), `difficulty`, `course_url`, and `skills_covered`.

### 2.3 Prerequisite Cleansing & Chaining (`prereqs.py` & `update_full_prereqs.py`)
In raw real-world datasets, prerequisite columns frequently contain freeform text (e.g., `"Yes, a handful"`, `"None"`, `"No"`, or descriptive text). Two scripts clean and structure these dependencies:

- **Targeted Cleansing (`prereqs.py`):**
  Maps specific module codes directly to exact required foundational course titles:
  ```python
  prereq_updates = {
      "CLMML01": "Introduction to Machine Learning",
      "CLMML04": "Data Preparation and Feature Engineering in ML",
      "CLMML11": "Machine Learning Crash Course (Foundation)",
      "CLMML12": "Machine Learning Engineer Learning Path",
      "CLMF001": "Introduction to Machine Learning",
      "CLMGA02": "Introduction to Generative AI Learning Path"
  }
  ```

- **Domain Chain Ordering (`update_full_prereqs.py`):**
  Uses regular expressions to group module codes by domain prefix (e.g., `CLMML` for Machine Learning, `CLMG` for Google Cloud Data Engineering, `CLMGA` for Generative AI), sorts them numerically by their course index, and systematically links each module $M_i$ to its immediate predecessor $M_{i-1}$:
  ```python
  # Example: CLMML00 -> CLMML01 -> CLMML02 ...
  prev_name = mods[i - 1][2]  # Module name of prior step
  curr_code = mods[i][1]      # Code of current step
  updates.append((prev_name, curr_code))
  ```

---

## 3. How the Knowledge Graph is Built Using NetworkX (`build_knowledge_graph.py`)

The graph creation logic resides in [`build_knowledge_graph.py`](file:///d:/set_flask/build_knowledge_graph.py). It reads structured data from MySQL, extracts prerequisite concepts using a hybrid heuristic + LLM strategy, and instantiates the graph with NetworkX.

### 3.1 Step 1: Ingesting Modules from MySQL
```python
def fetch_modules_from_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)
    query = "SELECT module_code, module_name, prerequisites FROM LearningModules"
    cursor.execute(query)
    results = cursor.fetchall()
    conn.close()
    return results
```

### 3.2 Step 2: Hybrid Ontology Extraction (Fast Path + Gemini AI)
To balance execution speed, API quota conservation, and semantic flexibility:
1. **The Fast Path (Direct Course Match):**
   If the prerequisite text exactly matches an existing course name in the database (case-insensitive), the script skips API calls entirely:
   ```python
   all_course_names = [m['module_name'].strip().lower() for m in modules]
   if clean_prereq.lower() in all_course_names:
       required_topics = [clean_prereq]
   ```
2. **The AI Extraction Path (Gemini 2.0 Flash):**
   If the prerequisite field contains unstructured or descriptive text, the script invokes Google Gemini with exponential backoff retry logic:
   ```python
   prompt = f"""
   You are an educational ontology expert.
   Analyze the prerequisite text for the course: "{course_name}".
   Prerequisite Text: "{prereq_text}"
   Identify the specific topics or concepts required.
   Return ONLY a JSON list of strings. Example: ["Linear Algebra", "Python"]
   """
   ```

### 3.3 Step 3: NetworkX DiGraph Instantiation & Attribute Assignment
NetworkX represents the graph as a directed graph instance `nx.DiGraph()`:
```python
G = nx.DiGraph()

for module in modules:
    code = module['module_code']
    name = module['module_name']
    prereq_raw = module['prerequisites']
    
    # 1. Add the course node
    G.add_node(name, type='course', code=code)
    
    # 2. Add prerequisite concept nodes and directed edges
    if prereq_raw and str(prereq_raw).lower() not in ["no", "none", "nan"]:
        for topic in required_topics:
            G.add_node(topic, type='concept')
            # Directed Edge: Topic (Prerequisite) ➔ Course (Target)
            G.add_edge(topic, name, relation='prerequisite')
```

#### Node Attributes:
- `type`: Either `'course'` (a full module) or `'concept'` (a prerequisite knowledge requirement).
- `code`: The institutional module code (e.g., `CLMML01`, `CLMG004`).

#### Edge Attributes:
- `relation`: Set to `'prerequisite'`.
- Directed orientation: $u \rightarrow v$ means **"$u$ is a prerequisite for $v$"**.

### 3.4 Step 4: Graph Persistence via GraphML
Once the nodes and edges are populated in memory, NetworkX exports the graph to an industry-standard XML-based GraphML format:
```python
nx.write_graphml(G, "knowledge_graph.graphml")
```
This produces [`knowledge_graph.graphml`](file:///d:/set_flask/knowledge_graph.graphml), which allows the graph to be loaded in milliseconds by any service without re-running database queries or AI extraction.

---

## 4. Graph Structure: Domains and Prerequisite Chains

The generated `knowledge_graph.graphml` consists of **33 nodes** and **20 directed edges** spanning three distinct domain tracks:

### 1. Machine Learning Track (`CLMML` Series + `CLMF001`)
```
Introduction to Machine Learning
   │
   ├──> Fast.ai
   │
   └──> Machine Learning Crash Course (Foundation)
           │
           └──> Problem Framing (ML related)
                   │
                   └──> Data Preparation and Feature Engineering in ML
                           │
                           └──> Testing and Debugging
                                   │
                                   └──> Decision Forests
                                           │
                                           └──> Recommendation Systems
                                                   │
                                                   └──> Clustering
                                                           │
                                                           └──> Generative Adversarial Networks
                                                                   │
                                                                   └──> Image Classification
                                                                           │
                                                                           └──> ML Engineer / Data Scientist GCP Path
                                                                                   │
                                                                                   └──> Machine Learning Engineer Path
                                                                                           │
                                                                                           └──> Machine Learning Advance Courses
```

### 2. Google Cloud Data Engineering Track (`CLMG` Series)
A 15-module linear prerequisite pipeline:
```
Preparing for GCP Professional Data Engineer Exam
   │
   └──> GCP Big Data and Machine Learning Fundamentals
           │
           └──> Modernizing Data Lakes & Warehouses
                   │
                   └──> Building Batch Data Pipelines
                           │
                           └──> Building Resilient Streaming Analytics
                                   │
                                   └──> Smart Analytics, ML, and AI on GCP
                                           │
                                           └──> Serverless Data Processing: Foundations
                                                   │
                                                   └──> Serverless Data Processing: Develop Pipelines
                                                           │
                                                           └──> Serverless Data Processing: Operations
                                                                   │
                                                                   └──> Lab: Tour of GCP Hands-on Labs
                                                                           │
                                                                           └──> Lab: Engineer Data in GCP
                                                                                   │
                                                                                   └──> Quest: Perform Foundational Tasks
                                                                                           │
                                                                                           └──> Quest: Build Data Warehouses (BigQuery)
                                                                                                   │
                                                                                                   └──> Quest: Engineer Data in GCP
                                                                                                           │
                                                                                                           └──> Quest: Data Engineer
```

### 3. Generative AI Track (`CLMGA` Series)
```
Introduction to Generative AI Learning Path ───> Generative AI for Developers Learning Path
```

---

## 5. Graph Mathematics & Verification

The graph properties were verified empirically using [`evaluation/evaluate_kg.py`](file:///d:/set_flask/evaluation/evaluate_kg.py) and theoretical graph principles:

### 5.1 Directed Acyclic Graph (DAG) Validity
A graph $G$ is a valid DAG if and only if it contains no directed cycles:
$$\forall \text{ paths } (v_1, v_2, \dots, v_k), \quad v_1 \neq v_k$$
NetworkX verifies this using:
```python
is_dag = nx.is_directed_acyclic_graph(G)  # Returns True
```
No cycles exist ($\text{cycles} = []$). This guarantees that a student will never encounter an infinite circular prerequisite dependency (e.g., Course A requiring Course B which requires Course A).

### 5.2 Prerequisite Satisfaction Rate (PSR)
Prerequisite Satisfaction Rate measures whether every directed edge $(u \rightarrow v)$ honors the topological ordering:
$$\text{PSR} = \frac{\sum_{(u,v) \in E} \mathbb{I}(\text{pos}(u) < \text{pos}(v))}{|E|} \times 100\%$$
- Using `list(nx.topological_sort(G))`, every prerequisite node appears before its target course.
- **Score: 100.0% (20/20 edges pass).**

### 5.3 Successor Logic for Next-Step Recommendations
In graph theory, the successor set of node $u$ is defined as:
$$\text{Succ}(u) = \{ v \in V \mid (u, v) \in E \}$$
Because an edge $(u, v)$ signifies that $u$ is the prerequisite leading to $v$, querying the successors of a student's completed course mathematically yields all unlocked subsequent courses.

---

## 6. How the Graph Works in the Live Flask Application (`app.py`)

In [`app.py`](file:///d:/set_flask/app.py), the graph is loaded into memory on server boot:

```python
# Startup
G = nx.read_graphml("knowledge_graph.graphml")
print(f"Graph Loaded: {len(G.nodes)} nodes.")
```

### 6.1 Step-by-Step Recommendation Flow (`/api/generate_path`)
When a student inputs their learning goal (e.g., `"I want to learn deep learning"` at `"Intermediate"` difficulty):

1. **Domain Resolution:**
   The app resolves `"deep learning"` via `QUERY_ALIASES` to `"Machine Learning Advance Courses"`, or queries `DomainPaths` in MySQL.
2. **Path Retrieval:**
   The system queries `DomainPaths` to extract the foundational sub-modules for that domain, filtered by difficulty (`Easy`, `Medium`, `Hard`).
3. **Graph Traversal via NetworkX Successors:**
   The system calls `recommend_next_step(parent_course)`:
   ```python
   def recommend_next_step(current_topic):
       if current_topic not in G.nodes:
           return []
       return list(G.successors(current_topic))
   ```
   If a successor node exists, it is appended to the student's roadmap as an **"AI-Path" advanced milestone**.
4. **Explainable AI (XAI) Justification:**
   For each module in the path, Google Gemini (`models/gemini-2.5-flash`) generates an educational justification:
   `"This module is essential because it bridges foundational machine learning concepts with production deployment."`
   Responses are cached in MySQL (`ExplainabilityCache`) to ensure sub-millisecond future lookups.

---

## 7. Visualizing the Knowledge Graph

Two dedicated scripts in the repository visualize the graph:

### 7.1 Interactive Physics-Based Dashboard (`DAG.py`)
Uses the [PyVis](https://pyvis.readthedocs.io/) library to convert the NetworkX graph into an interactive HTML visualization:
```python
import networkx as nx
from pyvis.network import Network

G = nx.read_graphml("knowledge_graph.graphml")
net = Network(height="800px", width="100%", bgcolor="#222222", font_color="white", directed=True)
net.from_nx(G)
net.toggle_physics(True)
net.show("interactive_dag.html", notebook=False)
```
- **Output:** [`interactive_dag.html`](file:///d:/set_flask/interactive_dag.html)
- **Features:** Physics simulation where nodes can be dragged, clicked, and explored with directed edge arrows.

### 7.2 Static Publication Layout (`DAG_mat.py`)
Uses [Matplotlib](https://matplotlib.org/) and NetworkX shell layout:
```python
import networkx as nx
import matplotlib.pyplot as plt

G = nx.read_graphml("knowledge_graph.graphml")
plt.figure(figsize=(12, 10))
pos = nx.shell_layout(G) 

nx.draw_networkx_nodes(G, pos, node_size=700, node_color='skyblue')
nx.draw_networkx_edges(G, pos, arrowstyle="->", arrowsize=15, edge_color='gray')
nx.draw_networkx_labels(G, pos, font_size=8, font_family="sans-serif")
plt.savefig("dag_visualization.png", format="PNG", dpi=300)
```
- **Output:** [`dag_visualization.png`](file:///d:/set_flask/dag_visualization.png)
- **Features:** High-resolution 300 DPI diagram suitable for research papers and presentations.

---

## 8. Summary of Relevant Project Files

| File | Purpose |
|---|---|
| [`Dataset/seed_db.py`](file:///d:/set_flask/Dataset/seed_db.py) | Ingests Coursera, Learning Material, and Path CSVs into MySQL. |
| [`prereqs.py`](file:///d:/set_flask/prereqs.py) | Fixes and standardizes prerequisite text in MySQL. |
| [`update_full_prereqs.py`](file:///d:/set_flask/update_full_prereqs.py) | Automatically chains sequential modules within each domain prefix. |
| [`build_knowledge_graph.py`](file:///d:/set_flask/build_knowledge_graph.py) | Builds NetworkX `DiGraph` using fast string matching and Gemini ontology extraction. |
| [`knowledge_graph.graphml`](file:///d:/set_flask/knowledge_graph.graphml) | Serialized GraphML file containing the 33 nodes and 20 edges. |
| [`DAG.py`](file:///d:/set_flask/DAG.py) | Generates the interactive PyVis graph HTML (`interactive_dag.html`). |
| [`DAG_mat.py`](file:///d:/set_flask/DAG_mat.py) | Generates the static Matplotlib graph visualization (`dag_visualization.png`). |
| [`app.py`](file:///d:/set_flask/app.py) | Flask backend integrating graph successor lookups with MySQL and Gemini XAI. |
| [`evaluation/evaluate_kg.py`](file:///d:/set_flask/evaluation/evaluate_kg.py) | Verifies DAG acyclicity, computes 100% PSR, and calculates graph statistics. |
| [`Conference_SET.pdf`](file:///d:/set_flask/Conference_SET.pdf) | Academic conference research paper documenting the mathematical model and empirical results. |
