import os
import json
import time
from flask import Flask, render_template, request, jsonify
import mysql.connector
import networkx as nx
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from dotenv import load_dotenv
from google import genai as google_genai
from pypdf import PdfReader
import werkzeug

load_dotenv()

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = './uploads'
os.makedirs('./uploads', exist_ok=True)

# --- CONFIGURATION ---
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': os.getenv('DB_PASSWORD'),
    'database': 'learning_path_generator',
    'charset': 'utf8mb4'
}

# Load Knowledge Graph
print("Loading Knowledge Graph...")
G = nx.read_graphml("knowledge_graph.graphml")
print(f"Graph Loaded: {len(G.nodes)} nodes.")

# Load ChromaDB with LOCAL embedding function (no API calls for embeddings)
print("Loading local embedding model for ChromaDB...")
local_ef = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
chroma_client = chromadb.PersistentClient(path="./chroma_db_data")
collection = chroma_client.get_or_create_collection(
    name="course_descriptions",
    embedding_function=local_ef
)
print(f"ChromaDB loaded: {collection.count()} vectors.")

# Gemini client
gemini_client = google_genai.Client(api_key=os.getenv('GOOGLE_API_KEY'))

# Correct model name — verified from your account's model list
GEMINI_MODEL = 'models/gemini-2.5-flash'


# --- HELPERS ---
def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)


def recommend_next_step(current_topic):
    if current_topic not in G.nodes:
        return []
    return list(G.successors(current_topic))


def chunk_text(text, chunk_size=500, overlap=50):
    """Split text into overlapping chunks for better RAG retrieval."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks


def call_gemini(prompt, fallback=""):
    """
    Central Gemini caller with Exponential Backoff retry logic.
    Retries on 429 (Rate Limit) and 503 (Busy) errors.
    """
    max_retries = 2       # Reduced: fail fast rather than block for 14s
    base_delay = 2
    
    for attempt in range(max_retries):
        try:
            response = gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt
            )
            return response.text.strip()
        except Exception as e:
            err = str(e)
            
            # Identify transient errors that deserve a retry
            is_transient = '429' in err or '503' in err or 'quota' in err.lower()
            
            if is_transient and attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)  # 2s, 4s, 8s
                print(f"Gemini Busy/Rate-Limited (Attempt {attempt+1}/{max_retries}). Retrying in {delay}s...")
                time.sleep(delay)
            else:
                # Permanent error or we ran out of retries
                print(f"Gemini check failed permanently on Attempt {attempt+1}: {err[:100]}")
                if '429' in err or 'quota' in err.lower():
                    return "ERROR: Google Gemini rate limit exceeded (API 429 Quota Exhausted)."
                return f"API ERROR: {err[:100]}"
                
    return fallback


def get_explanation_cached(course_name, user_goal):
    """Check MySQL cache first. Only call Gemini on a cache miss."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT explanation_text FROM ExplainabilityCache "
        "WHERE course_name=%s AND user_goal_context=%s",
        (course_name[:255], user_goal[:150])
    )
    cached = cursor.fetchone()
    conn.close()

    if cached:
        return cached['explanation_text']

    # Cache miss — call Gemini with a specific, detailed prompt
    prompt = f"""A student's learning goal is: "{user_goal}".
The recommended course/module is: "{course_name}".
Write exactly ONE sentence starting with "This module is essential because" explaining
why this specific course is critical for achieving the student's goal.
Be concrete — mention real skills or concepts the course teaches. Do not be generic."""

    fallback = (
        f"This module is essential because it builds the foundational skills "
        f"in {course_name.lower()} required to progress toward your goal of {user_goal}."
    )
    explanation = call_gemini(prompt, fallback)

    # Do not permanently cache API quota errors!
    if explanation.startswith("ERROR:") or explanation.startswith("API ERROR:"):
        return fallback

    # Save to cache — so same pair never hits API again
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO ExplainabilityCache "
            "(course_name, user_goal_context, explanation_text) VALUES (%s, %s, %s)",
            (course_name[:255], user_goal[:150], explanation)
        )
        conn.commit()
    except Exception as e:
        print(f"Cache insert error: {e}")
    finally:
        conn.close()

    return explanation


# ═══════════════════════════════════════════
# ROUTES
# ═══════════════════════════════════════════

@app.route('/')
def home():
    return render_template('index.html')


@app.route('/student')
def student_dashboard():
    return render_template('student.html')


@app.route('/teacher')
def teacher_dashboard():
    return render_template('teacher.html')


# ── API 1: Generate Learning Path ──────────────────────────────────────────

# Map common user queries to the closest real domain in DomainPaths
QUERY_ALIASES = {
    # Python / programming
    "python":               "Introduction to Machine Learning",
    "programming":          "Introduction to Machine Learning",
    "coding":               "Introduction to Machine Learning",
    # ML / AI basics
    "machine learning":     "Introduction to Machine Learning",
    "ml":                   "Introduction to Machine Learning",
    "ai":                   "Introduction to Machine Learning",
    "artificial intelligence": "Introduction to Machine Learning",
    # Deep learning
    "deep learning":        "Machine Learning Advance Courses",
    "neural network":       "Machine Learning Advance Courses",
    "tensorflow":            "Machine Learning Advance Courses",
    "pytorch":              "Machine Learning Advance Courses",
    # NLP
    "nlp":                  "Machine Learning Advance Courses",
    "natural language":     "Machine Learning Advance Courses",
    # Data science
    "data science":         "Machine Learning Crash Course (Foundation)",
    "statistics":           "Machine Learning Crash Course (Foundation)",
    "data analysis":        "Data Preparation and Feature Engineering in ML",
    # Data engineering
    "data engineering":     "Data Engineer - Google Cloud Big Data and Machine Learning Fundamentals",
    "bigquery":             "Data Engineer - Quest: Build and Optimize Data Warehouses with BigQuery",
    "dataflow":             "Data Engineer - Serverless Data Processing with Dataflow: Foundations",
    "pipeline":             "Data Engineer - Building Batch Data Pipelines on Google Cloud",
    # GenAI
    "generative ai":        "Introduction to Generative",
    "genai":                "Introduction to Generative",
    "llm":                  "Generative AI for Developers",
    "chatgpt":              "Introduction to Generative",
    "prompt":               "Introduction to Generative",
    # Cloud
    "google cloud":         "Data Engineer - Google Cloud Big Data and Machine Learning Fundamentals",
    "gcp":                  "Data Engineer - Google Cloud Big Data and Machine Learning Fundamentals",
    # Specific topics
    "clustering":           "Introduction to Machine Learning",
    "classification":       "Machine Learning Crash Course (Foundation)",
    "recommendation":       "Machine Learning Crash Course (Foundation)",
    "computer vision":      "Machine Learning Advance Courses",
    "image":                "Machine Learning Advance Courses",
    "fast.ai":              "Fast.ai",
    "fastai":               "Fast.ai",
    "ethics":               "AI Ethics Resources",
    "fairness":             "AI Ethics Resources",
}

# Map frontend difficulty labels to DB values (DB stores Easy/Medium/Hard)
DIFF_MAP = {
    "Beginner":     "Easy",
    "Intermediate": "Medium",
    "Advanced":     "Hard",
    "All Levels":   None
}

@app.route('/api/generate_path', methods=['POST'])
def generate_path():
    user_goal = request.json.get('goal', '').strip()
    user_diff = request.json.get('difficulty', 'All Levels')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ── Step 1: Resolve domain ──────────────────────────────────────────────
    # First try alias map (exact keyword match, case-insensitive)
    goal_lower = user_goal.lower()
    parent_course = None
    for alias, domain in QUERY_ALIASES.items():
        if alias in goal_lower:
            parent_course = domain
            break

    # If no alias matched, fall back to DB search (domain name preferred over skills)
    if not parent_course:
        search_term = f"%{user_goal}%"
        # Try domain match first (most relevant)
        cursor.execute(
            "SELECT DISTINCT domain FROM DomainPaths WHERE domain LIKE %s LIMIT 1",
            (search_term,)
        )
        match = cursor.fetchone()

        # Then try course_name match
        if not match:
            cursor.execute(
                "SELECT DISTINCT domain FROM DomainPaths WHERE course_name LIKE %s LIMIT 1",
                (search_term,)
            )
            match = cursor.fetchone()

        # Last resort: skills_covered
        if not match:
            cursor.execute(
                "SELECT DISTINCT domain FROM DomainPaths WHERE skills_covered LIKE %s LIMIT 1",
                (search_term,)
            )
            match = cursor.fetchone()

        if not match:
            conn.close()
            return jsonify({
                "status": "error",
                "message": f"No path found for '{user_goal}'. Try 'Machine Learning', 'Data Engineering', or 'Generative AI'."
            })
        parent_course = match['domain']

    # ── Step 2: Fetch steps with difficulty filter ──────────────────────────
    db_diff = DIFF_MAP.get(user_diff, None)
    difficulty_fallback = False  # Whether we had to drop the difficulty filter

    if db_diff:
        cursor.execute(
            "SELECT course_name, course_url, difficulty FROM DomainPaths WHERE domain=%s AND difficulty=%s",
            (parent_course, db_diff)
        )
        steps = cursor.fetchall()

        # Graceful fallback: if < 2 results, widen to All Levels
        if len(steps) < 2:
            difficulty_fallback = True
            cursor.execute(
                "SELECT course_name, course_url, difficulty FROM DomainPaths WHERE domain=%s",
                (parent_course,)
            )
            steps = cursor.fetchall()
    else:
        cursor.execute(
            "SELECT course_name, course_url, difficulty FROM DomainPaths WHERE domain=%s",
            (parent_course,)
        )
        steps = cursor.fetchall()

    conn.close()

    future_courses = recommend_next_step(parent_course)

    path_data = []
    for i, step in enumerate(steps, start=1):
        course = step['course_name']
        url = step.get('course_url', '') or ''
        difficulty = step.get('difficulty', 'Easy') or 'Easy'

        path_data.append({
            "step": i,
            "title": course,
            "type": "Module",
            "url": url,
            "difficulty": difficulty,
            "explanation": None   # Loaded lazily via /api/explain_step on user request
        })

    next_num = len(path_data) + 1
    if future_courses:
        next_course = future_courses[0]
        path_data.append({
            "step": next_num,
            "title": next_course,
            "type": "AI-Path",
            "url": "",
            "difficulty": user_diff,
            "explanation": None
        })

    return jsonify({
        "status": "success",
        "path": path_data,
        "domain": parent_course,
        "difficulty_fallback": difficulty_fallback,
        "fallback_reason": f"No '{user_diff}' courses found for this topic — showing all levels instead." if difficulty_fallback else None
    })



# ── API 2: RAG Chat (Anti-Hallucination) ───────────────────────────────────
@app.route('/api/chat', methods=['POST'])
def chat_rag():
    user_query = request.json.get('message', '')
    if not user_query:
        return jsonify({"response": "Please ask a question."})

    # ── Cache check: same question answered before? ────────────────────────
    try:
        conn_c = get_db_connection()
        cur_c  = conn_c.cursor(dictionary=True)
        cur_c.execute(
            "SELECT response_text FROM ChatResponseCache WHERE question_hash = MD5(%s) LIMIT 1",
            (user_query[:500],)
        )
        cached = cur_c.fetchone()
        conn_c.close()
        if cached:
            print(f"[RAG Cache HIT] '{user_query[:60]}'")
            return jsonify({"response": cached['response_text'], "cached": True})
    except Exception as e:
        print(f"Cache lookup error (non-fatal): {e}")

    # RETRIEVE — search ONLY textbook chunks
    docs = []
    try:
        tb_results = collection.query(
            query_texts=[user_query],
            n_results=10,
            where={"type": "textbook"}
        )
        docs = tb_results['documents'][0] if tb_results['documents'] else []
    except Exception as e:
        print(f"ChromaDB query error: {e}")
        docs = []

    if not docs:
        return jsonify({
            "response": "I cannot answer this from the verified curriculum. Please upload a relevant textbook PDF first."
        })

    print(f"[RAG] '{user_query}' -> {len(docs)} textbook chunks retrieved")
    trusted_context = "\n\n---\n\n".join(docs)

    strict_prompt = f"""You are an academic tutor for an online learning platform.

RULES:
- Use the Context provided below to answer the student's question. 
- Synthesize the information intelligently. Do not just copy-paste; explain it clearly.
- If the concept is present in the Context but requires some reasoning to connect, do so.
- Keep your answer concise (2-4 sentences).
- If the Context does NOT contain the necessary information to answer the question, you MUST start your response with exactly: "That concept isn't explicitly covered in the verified curriculum, but generally speaking: " and then provide a brief, accurate general answer.

CONTEXT:
{trusted_context}

STUDENT QUESTION:
{user_query}

ANSWER:"""

    fallback = "I cannot answer this from the verified curriculum."
    answer = call_gemini(strict_prompt, fallback)

    # Return friendly message if quota exhausted
    if answer.startswith("ERROR:") or answer.startswith("API ERROR:"):
        return jsonify({
            "response": "⚠️ AI quota temporarily exhausted. Please wait a minute and try again."
        })

    # ── Save to cache so same question never hits API again ────────────────
    try:
        conn_c = get_db_connection()
        cur_c  = conn_c.cursor()
        cur_c.execute(
            "INSERT IGNORE INTO ChatResponseCache (question_hash, question_text, response_text) "
            "VALUES (MD5(%s), %s, %s)",
            (user_query[:500], user_query[:500], answer)
        )
        conn_c.commit()
        conn_c.close()
    except Exception as e:
        print(f"Cache insert error (non-fatal): {e}")

    return jsonify({"response": answer})



# ── API 3: XAI Explain Step ────────────────────────────────────────────────
@app.route('/api/explain_step', methods=['POST'])
def explain_step():
    course_name = request.json.get('course_name', '')
    user_goal   = request.json.get('user_goal', '')
    if not course_name or not user_goal:
        return jsonify({"explanation": "This module is part of your personalized learning path."})
    explanation = get_explanation_cached(course_name, user_goal)
    return jsonify({"explanation": explanation})


# ── API 4: Upload Textbook PDF (RAG Knowledge Base) ────────────────────────
@app.route('/api/upload_textbook', methods=['POST'])
def upload_textbook():
    if 'file' not in request.files:
        return jsonify({"status": "error", "message": "No file uploaded."})

    file = request.files['file']
    if not file.filename.endswith('.pdf'):
        return jsonify({"status": "error", "message": "Only PDF files are accepted."})

    filename = werkzeug.utils.secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    try:
        reader = PdfReader(filepath)
        full_text = ""
        for page in reader.pages:
            text = page.extract_text()
            if text:
                full_text += text + "\n"
    except Exception as e:
        return jsonify({"status": "error", "message": f"Could not read PDF: {str(e)}"})

    if not full_text.strip():
        return jsonify({"status": "error", "message": "PDF appears to be empty or unreadable."})

    chunks = chunk_text(full_text, chunk_size=500, overlap=50)
    existing = collection.count()

    documents, metadatas, ids = [], [], []
    for i, chunk in enumerate(chunks):
        if chunk.strip():
            documents.append(chunk)
            metadatas.append({
                "source": filename,
                "chunk": i,
                "type": "textbook"   # tagged so RAG prioritises these
            })
            ids.append(f"textbook_{filename}_{existing + i}")

    collection.add(documents=documents, metadatas=metadatas, ids=ids)

    return jsonify({
        "status": "success",
        "message": f"Textbook '{filename}' processed successfully.",
        "chunks_added": len(documents),
        "total_vectors": collection.count()
    })


# ── API 5: Textbooks list ─────────────────────────────────────────────────
@app.route('/api/textbooks', methods=['GET'])
def list_textbooks():
    uploads_dir = app.config['UPLOAD_FOLDER']
    files = [f for f in os.listdir(uploads_dir) if f.endswith('.pdf')]
    return jsonify({"textbooks": files, "total_vectors": collection.count()})


# ── API 6: Graph nodes ────────────────────────────────────────────────────
@app.route('/api/nodes', methods=['GET'])
def get_graph_nodes():
    if G is not None:
        return jsonify({"nodes": list(G.nodes)})
    return jsonify({"nodes": []})


if __name__ == '__main__':
    app.run(debug=True, port=5000)