import os
import networkx as nx
from db_config import get_db_connection

GRAPHML_PATH = "knowledge_graph.graphml"

# 8 core CSE & AI tracks with 5-6 sequential stages (Beginner -> Intermediate -> Advanced)
CURRICULUM = [
    {
        "domain": "Natural Language Processing (NLP) & Transformers",
        "code_prefix": "CSENLP",
        "next_domains": ["Generative AI, LLMs & RAG Engineering"],
        "stages": [
            {
                "course_name": "Python Text Processing, Regex & Classical NLP",
                "course_url": "https://www.nltk.org/book/",
                "difficulty": "Easy",
                "skills_covered": "Tokenization, Regex, Stemming, Lemmatization, TF-IDF, Bag of Words, NLTK, spaCy",
            },
            {
                "course_name": "Word Embeddings: Word2Vec, GloVe & FastText",
                "course_url": "https://www.coursera.org/learn/nlp-sequence-models",
                "difficulty": "Easy",
                "skills_covered": "Distributional Semantics, Skip-gram, CBOW, Cosine Similarity, Subword Embeddings",
            },
            {
                "course_name": "Sequence Modeling with RNNs, LSTMs & Attention",
                "course_url": "https://web.stanford.edu/class/cs224n/",
                "difficulty": "Medium",
                "skills_covered": "Vanishing Gradients, LSTM, GRU, Seq2Seq, Bahdanau Attention, Beam Search",
            },
            {
                "course_name": "Transformer Architecture & Self-Attention",
                "course_url": "https://jalammar.github.io/illustrated-transformer/",
                "difficulty": "Medium",
                "skills_covered": "Scaled Dot-Product Attention, Multi-Head Attention, Positional Encoding, LayerNorm",
            },
            {
                "course_name": "Fine-Tuning BERT & GPT with Hugging Face",
                "course_url": "https://huggingface.co/learn/nlp-course/chapter1/1",
                "difficulty": "Hard",
                "skills_covered": "Hugging Face Transformers, Tokenizers, LoRA, Named Entity Recognition, Text Classification",
            },
            {
                "course_name": "Production NLP Systems, Evaluation & Inference",
                "course_url": "https://huggingface.co/docs/transformers/index",
                "difficulty": "Hard",
                "skills_covered": "BLEU, ROUGE, Quantization, ONNX, vLLM Serving, Latency Optimization",
            },
        ],
    },
    {
        "domain": "Machine Learning & Deep Learning",
        "code_prefix": "CSEML",
        "next_domains": ["Natural Language Processing (NLP) & Transformers", "Generative AI, LLMs & RAG Engineering"],
        "stages": [
            {
                "course_name": "Python Scientific Stack: NumPy, Pandas & Matplotlib",
                "course_url": "https://www.kaggle.com/learn/pandas",
                "difficulty": "Easy",
                "skills_covered": "Vectorized Arrays, DataFrames, Data Cleaning, Exploratory Plotting",
            },
            {
                "course_name": "Mathematics for ML: Linear Algebra, Calculus & Probability",
                "course_url": "https://www.coursera.org/specializations/mathematics-for-machine-learning-and-data-science",
                "difficulty": "Easy",
                "skills_covered": "Matrix Operations, Eigenvalues, Gradients, Bayes Theorem, Maximum Likelihood",
            },
            {
                "course_name": "Supervised & Unsupervised Classical ML Algorithms",
                "course_url": "https://scikit-learn.org/stable/user_guide.html",
                "difficulty": "Medium",
                "skills_covered": "Linear/Logistic Regression, SVM, Random Forests, XGBoost, K-Means, PCA, Cross-Validation",
            },
            {
                "course_name": "Neural Networks, Backpropagation & PyTorch",
                "course_url": "https://pytorch.org/tutorials/beginner/basics/intro.html",
                "difficulty": "Medium",
                "skills_covered": "Autograd, Loss Functions, Optimizers (Adam/SGD), MLPs, Batch Normalization",
            },
            {
                "course_name": "Convolutional Neural Networks & Modern Architectures",
                "course_url": "https://course.fast.ai/",
                "difficulty": "Hard",
                "skills_covered": "CNNs, ResNet, Transfer Learning, Object Detection, Data Augmentation",
            },
            {
                "course_name": "Regularization, Hyperparameter Tuning & ML Deployment",
                "course_url": "https://ml-ops.org/",
                "difficulty": "Hard",
                "skills_covered": "Dropout, Optuna, MLflow Tracking, FastAPI Model Serving, Drift Monitoring",
            },
        ],
    },
    {
        "domain": "Generative AI, LLMs & RAG Engineering",
        "code_prefix": "CSEGEN",
        "next_domains": ["Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"],
        "stages": [
            {
                "course_name": "Foundations of Large Language Models & Tokenization",
                "course_url": "https://developers.google.com/machine-learning/resources/intro-llms",
                "difficulty": "Easy",
                "skills_covered": "BPE Tokenization, Context Windows, Autoregressive Decoding, Temperature & Top-P",
            },
            {
                "course_name": "Structured Prompt Engineering & Tool Calling",
                "course_url": "https://ai.google.dev/gemini-api/docs",
                "difficulty": "Easy",
                "skills_covered": "Few-Shot Prompting, JSON Schema Outputs, Function Calling, Guardrails",
            },
            {
                "course_name": "Embeddings, Semantic Search & Vector Databases",
                "course_url": "https://docs.trychroma.com/",
                "difficulty": "Medium",
                "skills_covered": "Dense Embeddings, HNSW Indexing, ChromaDB, FAISS, Hybrid BM25+Vector Search",
            },
            {
                "course_name": "Retrieval-Augmented Generation (RAG) Pipelines",
                "course_url": "https://www.deeplearning.ai/short-courses/building-evaluating-advanced-rag/",
                "difficulty": "Medium",
                "skills_covered": "Chunking Strategies, Reranking, Grounded Citation, Anti-Hallucination Prompting",
            },
            {
                "course_name": "AI Agents, Knowledge Graphs & Multi-Step Reasoning",
                "course_url": "https://langchain-ai.github.io/langgraph/",
                "difficulty": "Hard",
                "skills_covered": "ReAct Agents, GraphRAG, Tool Orchestration, Memory State, DAG Verification",
            },
            {
                "course_name": "LLM Fine-Tuning (LoRA/QLoRA), Alignment & Evaluation",
                "course_url": "https://huggingface.co/docs/peft/index",
                "difficulty": "Hard",
                "skills_covered": "PEFT, QLoRA, DPO Alignment, RAGAS Evaluation, Hallucination Benchmarks",
            },
        ],
    },
    {
        "domain": "Data Science & Analytics",
        "code_prefix": "CSEDS",
        "next_domains": ["Machine Learning & Deep Learning"],
        "stages": [
            {
                "course_name": "Python for Data Analysis & Data Wrangling",
                "course_url": "https://www.kaggle.com/learn/python",
                "difficulty": "Easy",
                "skills_covered": "Pandas, Missing Data Imputation, Joins, GroupBy, Time-Series Resampling",
            },
            {
                "course_name": "Exploratory Data Analysis & Data Visualization",
                "course_url": "https://www.kaggle.com/learn/data-visualization",
                "difficulty": "Easy",
                "skills_covered": "Seaborn, Plotly, Distribution Analysis, Outlier Detection, Visual Storytelling",
            },
            {
                "course_name": "Applied Statistics, Hypothesis Testing & A/B Testing",
                "course_url": "https://www.khanacademy.org/math/statistics-probability",
                "difficulty": "Medium",
                "skills_covered": "Confidence Intervals, P-Values, T-Tests, Chi-Square, Experimental Design",
            },
            {
                "course_name": "SQL Analytics, Window Functions & BI Dashboards",
                "course_url": "https://mode.com/sql-tutorial/",
                "difficulty": "Medium",
                "skills_covered": "CTEs, Window Functions, Query Optimization, Cohort Analysis, KPI Dashboards",
            },
            {
                "course_name": "Predictive Modeling, Feature Engineering & Storytelling",
                "course_url": "https://www.kaggle.com/learn/feature-engineering",
                "difficulty": "Hard",
                "skills_covered": "Target Encoding, SHAP Explainability, Forecasting, Executive Recommendations",
            },
        ],
    },
    {
        "domain": "Full-Stack Web Development (React, Flask/FastAPI, SQL)",
        "code_prefix": "CSEWEB",
        "next_domains": ["Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)", "Generative AI, LLMs & RAG Engineering"],
        "stages": [
            {
                "course_name": "Modern HTML5, CSS3 & Responsive UI Design",
                "course_url": "https://developer.mozilla.org/en-US/docs/Learn",
                "difficulty": "Easy",
                "skills_covered": "Semantic HTML, Flexbox, CSS Grid, Accessibility (a11y), Responsive Breakpoints",
            },
            {
                "course_name": "JavaScript (ES6+), Async Programming & DOM APIs",
                "course_url": "https://javascript.info/",
                "difficulty": "Easy",
                "skills_covered": "Closures, Promises, Async/Await, Fetch API, Event Delegation, ES Modules",
            },
            {
                "course_name": "Frontend Architecture with React, Hooks & State Management",
                "course_url": "https://react.dev/learn",
                "difficulty": "Medium",
                "skills_covered": "Components, useState/useEffect, Context, React Router, Custom Hooks",
            },
            {
                "course_name": "Backend REST APIs with Flask & FastAPI",
                "course_url": "https://fastapi.tiangolo.com/tutorial/",
                "difficulty": "Medium",
                "skills_covered": "Routing, Pydantic Validation, Blueprints, Error Handling, OpenAPI Docs",
            },
            {
                "course_name": "Relational Databases, SQL Modeling & Authentication (JWT)",
                "course_url": "https://flask.palletsprojects.com/en/stable/",
                "difficulty": "Hard",
                "skills_covered": "3NF Schema Design, Joins, Indexing, Password Hashing, JWT & CORS",
            },
            {
                "course_name": "Full-Stack Integration, Testing & Production Deployment",
                "course_url": "https://fullstackopen.com/en/",
                "difficulty": "Hard",
                "skills_covered": "Pytest, Playwright/E2E Testing, Gunicorn, Nginx, Cloud Hosting",
            },
        ],
    },
    {
        "domain": "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)",
        "code_prefix": "CSEOPS",
        "next_domains": ["Data Engineer - Google Cloud Big Data and Machine Learning Fundamentals"],
        "stages": [
            {
                "course_name": "Linux Administration, Shell Scripting & Git Workflows",
                "course_url": "https://missing.csail.mit.edu/",
                "difficulty": "Easy",
                "skills_covered": "Bash, Permissions, systemd, SSH, Git Rebasing, Branching Strategies",
            },
            {
                "course_name": "Containerization Fundamentals with Docker & Compose",
                "course_url": "https://docs.docker.com/get-started/",
                "difficulty": "Easy",
                "skills_covered": "Dockerfiles, Multi-Stage Builds, Volumes, Bridge Networks, Docker Compose",
            },
            {
                "course_name": "Cloud Core Services on AWS & Google Cloud (IAM, Compute, Storage)",
                "course_url": "https://cloud.google.com/learn/training",
                "difficulty": "Medium",
                "skills_covered": "IAM Policies, EC2/GCE, S3/Cloud Storage, VPC Subnets, Managed SQL",
            },
            {
                "course_name": "CI/CD Automation with GitHub Actions & Automated Testing",
                "course_url": "https://docs.github.com/en/actions",
                "difficulty": "Medium",
                "skills_covered": "Workflows, Build Matrices, Artifact Caching, Automated Linting & Deploys",
            },
            {
                "course_name": "Kubernetes Orchestration & Microservices Networking",
                "course_url": "https://kubernetes.io/docs/tutorials/kubernetes-basics/",
                "difficulty": "Hard",
                "skills_covered": "Pods, Deployments, Services, Ingress, ConfigMaps, Helm Charts",
            },
            {
                "course_name": "Infrastructure as Code (Terraform) & Observability",
                "course_url": "https://developer.hashicorp.com/terraform/tutorials",
                "difficulty": "Hard",
                "skills_covered": "Terraform State, Modules, Prometheus, Grafana, Structured Logging",
            },
        ],
    },
    {
        "domain": "Data Structures, Algorithms & Competitive Programming",
        "code_prefix": "CSEDSA",
        "next_domains": ["Full-Stack Web Development (React, Flask/FastAPI, SQL)", "Machine Learning & Deep Learning"],
        "stages": [
            {
                "course_name": "Complexity Analysis, Arrays, Strings & Hashing",
                "course_url": "https://neetcode.io/roadmap",
                "difficulty": "Easy",
                "skills_covered": "Big-O Asymptotics, Hash Maps, Prefix Sums, Frequency Counting",
            },
            {
                "course_name": "Recursion, Two Pointers, Sliding Window & Binary Search",
                "course_url": "https://cp-algorithms.com/",
                "difficulty": "Easy",
                "skills_covered": "Backtracking, Search Space Reduction, Variable Sliding Windows",
            },
            {
                "course_name": "Linked Lists, Stacks, Queues & Monotonic Patterns",
                "course_url": "https://leetcode.com/explore/",
                "difficulty": "Medium",
                "skills_covered": "Fast/Slow Pointers, Monotonic Stack, Deque, LRU Cache Design",
            },
            {
                "course_name": "Trees, Heaps, Tries & Balanced Search Structures",
                "course_url": "https://visualgo.net/en",
                "difficulty": "Medium",
                "skills_covered": "BST, Tree Traversals, Lowest Common Ancestor, Priority Queues, Prefix Trees",
            },
            {
                "course_name": "Graph Algorithms: BFS, DFS, Shortest Paths & Union-Find",
                "course_url": "https://cses.fi/problemset/",
                "difficulty": "Hard",
                "skills_covered": "Topological Sort, Dijkstra, Bellman-Ford, Kruskal MST, Disjoint Set Union",
            },
            {
                "course_name": "Dynamic Programming, Greedy Proofs & Bit Manipulation",
                "course_url": "https://atcoder.jp/contests/dp",
                "difficulty": "Hard",
                "skills_covered": "Memoization, Tabulation, Knapsack, LIS, Bitmask DP, Interval Scheduling",
            },
        ],
    },
    {
        "domain": "Cybersecurity & Computer Networks",
        "code_prefix": "CSESEC",
        "next_domains": ["Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"],
        "stages": [
            {
                "course_name": "Computer Networking: TCP/IP, DNS, HTTP & Packet Analysis",
                "course_url": "https://www.wireshark.org/docs/",
                "difficulty": "Easy",
                "skills_covered": "OSI/TCP-IP Model, Subnetting, Routing, HTTP/HTTPS, Wireshark Inspection",
            },
            {
                "course_name": "Linux Security, Cryptography & TLS/PKI Foundations",
                "course_url": "https://cryptohack.org/",
                "difficulty": "Easy",
                "skills_covered": "AES, RSA, Hashing, Digital Signatures, X.509 Certificates, Least Privilege",
            },
            {
                "course_name": "Web Application Security & OWASP Top 10 Vulnerabilities",
                "course_url": "https://portswigger.net/web-security",
                "difficulty": "Medium",
                "skills_covered": "SQL Injection, XSS, CSRF, SSRF, Broken Access Control, Secure Input Validation",
            },
            {
                "course_name": "Network Security, Firewalls, VPNs & Intrusion Detection",
                "course_url": "https://tryhackme.com/",
                "difficulty": "Medium",
                "skills_covered": "iptables, WireGuard VPN, IDS/IPS, Port Scanning Defense, Zero Trust",
            },
            {
                "course_name": "Penetration Testing, Threat Modeling & Secure Architecture",
                "course_url": "https://owasp.org/www-project-threat-dragon/",
                "difficulty": "Hard",
                "skills_covered": "STRIDE Threat Modeling, Enumeration, Privilege Escalation Defense, Incident Response",
            },
        ],
    },
]


def ensure_tables(cursor):
    """Ensure all core schema tables exist in MySQL / TiDB Cloud."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS LearningModules (
            id            INT AUTO_INCREMENT PRIMARY KEY,
            module_code   VARCHAR(50) NOT NULL UNIQUE,
            module_name   VARCHAR(255) NOT NULL,
            prerequisites TEXT DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS DomainPaths (
            id             INT AUTO_INCREMENT PRIMARY KEY,
            domain         VARCHAR(150) NOT NULL,
            course_name    VARCHAR(255) NOT NULL,
            course_url     VARCHAR(500) DEFAULT NULL,
            difficulty     VARCHAR(50) DEFAULT 'Easy',
            skills_covered TEXT DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ExplainabilityCache (
            id                INT AUTO_INCREMENT PRIMARY KEY,
            course_name       VARCHAR(255) NOT NULL,
            user_goal_context VARCHAR(150) NOT NULL,
            explanation_text  TEXT NOT NULL,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_course_goal (course_name, user_goal_context)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ChatResponseCache (
            id            INT AUTO_INCREMENT PRIMARY KEY,
            question_hash CHAR(32) NOT NULL UNIQUE,
            question_text TEXT NOT NULL,
            response_text TEXT NOT NULL,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ModuleActionCache (
            id                INT AUTO_INCREMENT PRIMARY KEY,
            course_name       VARCHAR(255) NOT NULL,
            user_goal_context VARCHAR(150) NOT NULL,
            actions_json      LONGTEXT NOT NULL,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_module_action_course_goal (course_name, user_goal_context)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)


def seed_database(conn=None):
    owns_conn = conn is None
    if owns_conn:
        conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    ensure_tables(cursor)

    domain_inserts = 0
    domain_updates = 0
    module_upserts = 0

    for track in CURRICULUM:
        domain = track["domain"]
        prefix = track["code_prefix"]

        prev_module_name = "None"
        for idx, stage in enumerate(track["stages"], start=1):
            course_name = stage["course_name"]
            course_url = stage["course_url"]
            difficulty = stage["difficulty"]
            skills = stage["skills_covered"]
            module_code = f"{prefix}{idx:02d}"

            # Idempotent check on DomainPaths by (domain, course_name)
            cursor.execute(
                "SELECT id FROM DomainPaths WHERE domain=%s AND course_name=%s LIMIT 1",
                (domain, course_name),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.execute(
                    "UPDATE DomainPaths SET course_url=%s, difficulty=%s, skills_covered=%s WHERE id=%s",
                    (course_url, difficulty, skills, existing["id"]),
                )
                domain_updates += 1
            else:
                cursor.execute(
                    "INSERT INTO DomainPaths (domain, course_name, course_url, difficulty, skills_covered) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (domain, course_name, course_url, difficulty, skills),
                )
                domain_inserts += 1

            # Idempotent upsert into LearningModules
            cursor.execute(
                """
                INSERT INTO LearningModules (module_code, module_name, prerequisites)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    module_name = VALUES(module_name),
                    prerequisites = VALUES(prerequisites)
                """,
                (module_code, course_name, prev_module_name),
            )
            module_upserts += 1
            prev_module_name = course_name

    conn.commit()
    cursor.close()
    if owns_conn:
        conn.close()

    print(
        f"MySQL seeded successfully: {domain_inserts} DomainPaths inserted, "
        f"{domain_updates} updated, {module_upserts} LearningModules upserted."
    )
    return domain_inserts, domain_updates, module_upserts


def update_knowledge_graph():
    if os.path.exists(GRAPHML_PATH):
        G = nx.read_graphml(GRAPHML_PATH)
    else:
        G = nx.DiGraph()

    for track in CURRICULUM:
        domain = track["domain"]
        prefix = track["code_prefix"]

        # Add domain-level concept node
        G.add_node(domain, type="concept", code=f"{prefix}00")

        # Add sequential module nodes and prerequisite edges within the track
        prev_course = None
        for idx, stage in enumerate(track["stages"], start=1):
            course_name = stage["course_name"]
            G.add_node(course_name, type="course", code=f"{prefix}{idx:02d}")
            if prev_course is not None:
                G.add_edge(prev_course, course_name, relation="prerequisite")
            prev_course = course_name

        # Add cross-domain progression edges (kept strictly acyclic)
        for next_dom in track["next_domains"]:
            if next_dom not in G.nodes:
                G.add_node(next_dom, type="concept", code="TRACK")
            G.add_edge(domain, next_dom, relation="prerequisite")

    if not nx.is_directed_acyclic_graph(G):
        cycles = list(nx.simple_cycles(G))
        raise RuntimeError(f"Knowledge Graph contains cycles! {cycles}")

    nx.write_graphml(G, GRAPHML_PATH)
    print(
        f"Knowledge Graph updated: {G.number_of_nodes()} nodes, "
        f"{G.number_of_edges()} edges, valid DAG={nx.is_directed_acyclic_graph(G)}."
    )


if __name__ == "__main__":
    seed_database()
    update_knowledge_graph()
