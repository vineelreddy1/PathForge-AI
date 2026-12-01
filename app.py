import os
import re
import gc
import json
import time
import uuid
import threading
from pathlib import Path
from flask import Flask, render_template, request, jsonify
import mysql.connector
import networkx as nx
import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2
from dotenv import load_dotenv
from google import genai as google_genai
from google.genai import types
from pypdf import PdfReader
import werkzeug
from db_config import get_db_connection, get_db_name
from seed_expanded_curriculum import ensure_tables, seed_database

load_dotenv()

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = './uploads'
os.makedirs('./uploads', exist_ok=True)

# Load Knowledge Graph
print("Loading Knowledge Graph...")
G = nx.read_graphml("knowledge_graph.graphml")
try:
    TOPO_ORDER = {node: idx for idx, node in enumerate(nx.topological_sort(G))}
except nx.NetworkXUnfeasible:
    TOPO_ORDER = {}
print(f"Graph Loaded: {len(G.nodes)} nodes, {len(G.edges)} edges.")

# Load ChromaDB with lightweight ONNX embedding function (no PyTorch/CUDA RAM overhead)
print("Loading local ONNX embedding model for ChromaDB...")
ONNXMiniLM_L6_V2.DOWNLOAD_PATH = Path("./.chroma_cache/onnx_models/all-MiniLM-L6-v2")
local_ef = DefaultEmbeddingFunction()
chroma_client = chromadb.PersistentClient(path="./chroma_db_data")
collection = chroma_client.get_or_create_collection(
    name="course_descriptions",
    embedding_function=local_ef
)
print(f"ChromaDB loaded: {collection.count()} vectors.")

# Gemini client
gemini_client = google_genai.Client(api_key=os.getenv('GOOGLE_API_KEY'))

# Correct model name — prefers gemini-2.5-flash with automatic fallback for newer keys
GEMINI_MODEL = 'models/gemini-2.5-flash'
GEMINI_MODEL_CANDIDATES = [
    GEMINI_MODEL,
    'models/gemini-3.1-flash-lite',
    'models/gemini-3.5-flash',
]
_active_gemini_model = GEMINI_MODEL


# --- HELPERS ---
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


def _generate_with_model_fallback(contents, config=None):
    """
    Shared Gemini invocation helper with model-deprecation fallback (404)
    and exponential backoff retries on 429/503.
    """
    global _active_gemini_model
    start_idx = GEMINI_MODEL_CANDIDATES.index(_active_gemini_model) if _active_gemini_model in GEMINI_MODEL_CANDIDATES else 0
    candidates = GEMINI_MODEL_CANDIDATES[start_idx:]

    for model_name in candidates:
        max_retries = 2
        base_delay = 2
        for attempt in range(max_retries):
            try:
                kwargs = {"model": model_name, "contents": contents}
                if config is not None:
                    kwargs["config"] = config
                response = gemini_client.models.generate_content(**kwargs)
                _active_gemini_model = model_name
                return response
            except Exception as e:
                err = str(e)
                is_deprecated = '404' in err or 'NOT_FOUND' in err or 'no longer available' in err.lower()
                if is_deprecated:
                    print(f"Gemini model '{model_name}' unavailable (404). Trying next fallback model...")
                    break
                is_transient = '429' in err or '503' in err or 'quota' in err.lower()
                if is_transient and attempt < max_retries - 1:
                    delay = base_delay * (2 ** attempt)
                    print(f"Gemini Busy/Rate-Limited (Attempt {attempt+1}/{max_retries}). Retrying in {delay}s...")
                    time.sleep(delay)
                else:
                    raise
    raise RuntimeError("No supported Gemini model available.")


def call_gemini(prompt, fallback=""):
    """Central Gemini text caller with fallback model and retry support."""
    try:
        response = _generate_with_model_fallback(prompt)
        return (response.text or "").strip() or fallback
    except Exception as e:
        err = str(e)
        print(f"Gemini check failed: {err[:120]}")
        if '429' in err or 'quota' in err.lower():
            return "ERROR: Google Gemini rate limit exceeded (API 429 Quota Exhausted)."
        return f"API ERROR: {err[:100]}"


def init_cloud_db():
    """
    Ensure target database and all schema tables exist on startup,
    and automatically seed curriculum tables if empty (for first cloud deploy).
    """
    try:
        db_name = get_db_name()
        if not re.fullmatch(r'[A-Za-z0-9_]+', db_name):
            raise ValueError(f"Unsafe DB_NAME value: {db_name}")

        root_conn = get_db_connection(include_database=False)
        root_cur = root_conn.cursor()
        root_cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        root_conn.commit()
        root_cur.close()
        root_conn.close()

        conn = get_db_connection(include_database=True)
        cursor = conn.cursor()
        ensure_tables(cursor)
        conn.commit()

        cursor.execute("SELECT COUNT(*) FROM DomainPaths")
        dp_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM LearningModules")
        lm_count = cursor.fetchone()[0]
        cursor.close()

        if dp_count == 0 or lm_count == 0:
            print(f"Empty curriculum detected in '{db_name}' (DomainPaths={dp_count}, LearningModules={lm_count}). Seeding...")
            seed_database(conn=conn)
        else:
            print(f"Database '{db_name}' verified (DomainPaths={dp_count}, LearningModules={lm_count}).")

        conn.close()
    except Exception as e:
        print(f"Cloud DB initialization warning: {e}")


init_cloud_db()


def call_gemini_json(prompt, response_schema, temperature=0.2):
    """
    Call Gemini with strict JSON schema output and model-fallback/retry support.
    Returns parsed dict on success, or None if unavailable/rate-limited.
    """
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=temperature,
    )
    try:
        response = _generate_with_model_fallback(prompt, config=config)
        raw_text = (response.text or "").strip()
        if not raw_text:
            return None
        return json.loads(raw_text)
    except Exception as e:
        print(f"Gemini JSON call failed: {str(e)[:140]}")
        return None


def get_explanation_cached(course_name, user_goal, background_context=""):
    """Check MySQL cache first. Only call Gemini on a cache miss."""
    context_key = f"{user_goal} | {background_context}".strip(" |") if background_context else user_goal
    context_key = context_key[:150]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT explanation_text FROM ExplainabilityCache "
        "WHERE course_name=%s AND user_goal_context=%s",
        (course_name[:255], context_key)
    )
    cached = cursor.fetchone()
    conn.close()

    if cached:
        return cached['explanation_text']

    profile_line = f"Student background/profile: \"{background_context}\".\n" if background_context else ""
    prompt = f"""A student's learning goal is: "{user_goal}".
{profile_line}The recommended course/module is: "{course_name}".
Write 1 to 2 concise sentences starting with "This module is essential because" explaining
why this specific course is critical for achieving the student's goal and how it builds on or fits their background.
Be concrete — mention real skills or concepts the course teaches. Do not be generic."""

    fallback = (
        f"This module is essential because it builds the core practical skills "
        f"in {course_name} required to progress toward your goal of {user_goal}."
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
            "INSERT IGNORE INTO ExplainabilityCache "
            "(course_name, user_goal_context, explanation_text) VALUES (%s, %s, %s)",
            (course_name[:255], context_key, explanation)
        )
        conn.commit()
    except Exception as e:
        print(f"Cache insert error: {e}")
    finally:
        conn.close()

    return explanation


def _fallback_module_actions(course_name, user_goal, skills_covered=""):
    """Deterministic structured fallback when Gemini API is unavailable."""
    topic = course_name.split(":")[0].strip()
    skills_note = skills_covered or topic
    return {
        "practice_resources": [
            {
                "title": f"{topic} Interactive Exercises",
                "platform": "Kaggle / Official Docs",
                "focus": f"Hands-on notebooks and guided drills covering {skills_note}.",
                "url": "https://www.kaggle.com/learn",
            },
            {
                "title": f"{topic} Problem Solving Drills",
                "platform": "LeetCode / HackerRank",
                "focus": f"Timed coding challenges and conceptual checkpoints for {topic}.",
                "url": "https://leetcode.com/problemset/",
            },
        ],
        "quiz": [
            {
                "question": f"What is the primary engineering objective when studying '{course_name}'?",
                "options": [
                    f"Mastering core concepts and workflows in {topic}",
                    "Skipping foundational abstractions entirely",
                    "Replacing version control with manual backups",
                    "Avoiding evaluation metrics during development",
                ],
                "correct_index": 0,
                "explanation": f"This stage focuses on building solid mastery of {skills_note} before advancing.",
            },
            {
                "question": "Which practice strategy best reinforces concepts from this module?",
                "options": [
                    "Passive reading without running code",
                    "Building small reproducible experiments and verifying edge cases",
                    "Memorizing syntax without testing outputs",
                    "Jumping directly to production deployment without validation",
                ],
                "correct_index": 1,
                "explanation": "Active experimentation and validation expose subtle edge cases early.",
            },
            {
                "question": f"Before moving past '{topic}' in your '{user_goal[:60]}' roadmap, what should you verify?",
                "options": [
                    "That you can apply the core techniques independently in a mini-project",
                    "That you only watched introductory videos",
                    "That you avoided debugging any errors",
                    "That no documentation was consulted",
                ],
                "correct_index": 0,
                "explanation": "Completing a small end-to-end artifact confirms readiness for the next stage.",
            },
        ],
        "projects": [
            {
                "title": f"{topic} Starter Sandbox",
                "tech_stack": ["Python", "Git", "Jupyter / VS Code"],
                "expected_outcome": f"A clean, documented repository demonstrating core concepts of {course_name}.",
            },
            {
                "title": f"End-to-End {topic} Mini-App",
                "tech_stack": ["Python", "REST API / CLI", "Automated Tests"],
                "expected_outcome": f"A runnable portfolio project applying {skills_note} to a realistic CSE problem.",
            },
        ],
    }


def _is_valid_actions_payload(data):
    """Validate structured module actions payload returned by Gemini."""
    if not isinstance(data, dict):
        return False
    practice = data.get("practice_resources")
    quiz = data.get("quiz")
    projects = data.get("projects")
    if not (isinstance(practice, list) and len(practice) >= 1):
        return False
    if not (isinstance(quiz, list) and len(quiz) == 3):
        return False
    for q in quiz:
        if (
            not isinstance(q, dict)
            or not q.get("question")
            or not isinstance(q.get("options"), list)
            or len(q["options"]) != 4
            or not isinstance(q.get("correct_index"), int)
            or not (0 <= q["correct_index"] <= 3)
        ):
            return False
    if not (isinstance(projects, list) and len(projects) >= 2):
        return False
    return True


def get_module_actions_cached(course_name, user_goal, background_context="", skills_covered=""):
    """Fetch cached practice resources, 3-MCQ mini-quiz, and hands-on projects from MySQL or Gemini."""
    context_key = f"{user_goal} | {background_context}".strip(" |") if background_context else user_goal
    context_key = context_key[:150]

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT actions_json FROM ModuleActionCache "
            "WHERE course_name=%s AND user_goal_context=%s",
            (course_name[:255], context_key),
        )
        cached = cursor.fetchone()
        conn.close()
        if cached:
            parsed = json.loads(cached["actions_json"])
            return parsed, True
    except Exception as e:
        print(f"ModuleActionCache read error (non-fatal): {e}")

    schema = {
        "type": "OBJECT",
        "properties": {
            "practice_resources": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING"},
                        "platform": {"type": "STRING"},
                        "focus": {"type": "STRING"},
                        "url": {"type": "STRING"},
                    },
                    "required": ["title", "platform", "focus", "url"],
                },
            },
            "quiz": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "question": {"type": "STRING"},
                        "options": {"type": "ARRAY", "items": {"type": "STRING"}},
                        "correct_index": {"type": "INTEGER"},
                        "explanation": {"type": "STRING"},
                    },
                    "required": ["question", "options", "correct_index", "explanation"],
                },
            },
            "projects": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING"},
                        "tech_stack": {"type": "ARRAY", "items": {"type": "STRING"}},
                        "expected_outcome": {"type": "STRING"},
                    },
                    "required": ["title", "tech_stack", "expected_outcome"],
                },
            },
        },
        "required": ["practice_resources", "quiz", "projects"],
    }

    profile_line = f"Student profile: \"{background_context}\".\n" if background_context else ""
    skills_line = f"Skills covered: \"{skills_covered}\".\n" if skills_covered else ""
    prompt = f"""You are a senior Computer Science & AI mentor designing actionable study material for a CSE student.
Student goal: "{user_goal}".
{profile_line}Module title: "{course_name}".
{skills_line}
Generate a JSON object with:
1. "practice_resources": 2 to 3 specific, real practice platforms/exercises (e.g., Kaggle notebooks, LeetCode/HackerRank tags, Hugging Face Spaces/courses, PortSwigger Web Security Academy, official interactive tutorials) with valid HTTPS URLs and concrete exercise focus.
2. "quiz": EXACTLY 3 multiple-choice questions testing real technical understanding of "{course_name}". Each question must have "options" as an array of EXACTLY 4 concise choices, "correct_index" as an integer 0-3, and a brief 1-sentence "explanation".
3. "projects": 2 to 3 concrete hands-on portfolio mini-projects tailored to this module, each with a crisp "title", "tech_stack" (list of 3-5 real tools/libraries), and "expected_outcome" (1-2 sentences describing what the student builds and verifies)."""

    generated = call_gemini_json(prompt, schema, temperature=0.25)
    if _is_valid_actions_payload(generated):
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT IGNORE INTO ModuleActionCache "
                "(course_name, user_goal_context, actions_json) VALUES (%s, %s, %s)",
                (course_name[:255], context_key, json.dumps(generated)),
            )
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"ModuleActionCache write error (non-fatal): {e}")
        return generated, False

    return _fallback_module_actions(course_name, user_goal, skills_covered), False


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

# Ordered longest/most-specific first with word-boundary regex matching (used as deterministic fallback)
FALLBACK_KEYWORD_RULES = [
    ("natural language processing", "Natural Language Processing (NLP) & Transformers"),
    ("natural language",            "Natural Language Processing (NLP) & Transformers"),
    ("transformers",                "Natural Language Processing (NLP) & Transformers"),
    ("hugging face",                "Natural Language Processing (NLP) & Transformers"),
    ("huggingface",                 "Natural Language Processing (NLP) & Transformers"),
    ("nlp",                         "Natural Language Processing (NLP) & Transformers"),
    ("rag",                         "Generative AI, LLMs & RAG Engineering"),
    ("retrieval augmented",         "Generative AI, LLMs & RAG Engineering"),
    ("generative ai",               "Generative AI, LLMs & RAG Engineering"),
    ("genai",                       "Generative AI, LLMs & RAG Engineering"),
    ("large language",              "Generative AI, LLMs & RAG Engineering"),
    ("llm",                         "Generative AI, LLMs & RAG Engineering"),
    ("llms",                        "Generative AI, LLMs & RAG Engineering"),
    ("prompt engineering",          "Generative AI, LLMs & RAG Engineering"),
    ("chatgpt",                     "Generative AI, LLMs & RAG Engineering"),
    ("full-stack",                  "Full-Stack Web Development (React, Flask/FastAPI, SQL)"),
    ("full stack",                  "Full-Stack Web Development (React, Flask/FastAPI, SQL)"),
    ("web development",             "Full-Stack Web Development (React, Flask/FastAPI, SQL)"),
    ("react",                       "Full-Stack Web Development (React, Flask/FastAPI, SQL)"),
    ("fastapi",                     "Full-Stack Web Development (React, Flask/FastAPI, SQL)"),
    ("flask",                       "Full-Stack Web Development (React, Flask/FastAPI, SQL)"),
    ("cloud computing",             "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("devops",                      "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("kubernetes",                  "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("docker",                      "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("ci/cd",                       "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("terraform",                   "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("aws",                         "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("competitive programming",     "Data Structures, Algorithms & Competitive Programming"),
    ("data structures",             "Data Structures, Algorithms & Competitive Programming"),
    ("algorithms",                  "Data Structures, Algorithms & Competitive Programming"),
    ("leetcode",                    "Data Structures, Algorithms & Competitive Programming"),
    ("dsa",                         "Data Structures, Algorithms & Competitive Programming"),
    ("cybersecurity",               "Cybersecurity & Computer Networks"),
    ("cyber security",              "Cybersecurity & Computer Networks"),
    ("computer networks",           "Cybersecurity & Computer Networks"),
    ("networking",                  "Cybersecurity & Computer Networks"),
    ("owasp",                       "Cybersecurity & Computer Networks"),
    ("penetration testing",         "Cybersecurity & Computer Networks"),
    ("data science",                "Data Science & Analytics"),
    ("data analytics",              "Data Science & Analytics"),
    ("data analysis",               "Data Science & Analytics"),
    ("analytics",                   "Data Science & Analytics"),
    ("statistics",                  "Data Science & Analytics"),
    ("deep learning",               "Machine Learning & Deep Learning"),
    ("neural network",              "Machine Learning & Deep Learning"),
    ("neural networks",             "Machine Learning & Deep Learning"),
    ("machine learning",            "Machine Learning & Deep Learning"),
    ("pytorch",                     "Machine Learning & Deep Learning"),
    ("tensorflow",                  "Machine Learning & Deep Learning"),
    ("computer vision",             "Machine Learning & Deep Learning"),
    ("data engineering",            "Data Engineer - Google Cloud Big Data and Machine Learning Fundamentals"),
    ("bigquery",                    "Data Engineer - Google Cloud Big Data and Machine Learning Fundamentals"),
    ("gcp",                         "Cloud Computing & DevOps (Docker, AWS/GCP, CI/CD)"),
    ("ml",                          "Machine Learning & Deep Learning"),
    ("ai",                          "Machine Learning & Deep Learning"),
    ("python",                      "Machine Learning & Deep Learning"),
]

# Map frontend difficulty labels to DB values (DB stores Easy/Medium/Hard)
DIFF_MAP = {
    "Beginner":     "Easy",
    "Intermediate": "Medium",
    "Advanced":     "Hard",
    "All Levels":   None
}


def fallback_intent_parse(user_goal, available_domains):
    """Word-boundary deterministic intent parser when Gemini is unavailable."""
    goal_lower = user_goal.lower()
    domain_set = set(available_domains)

    target_domain = None
    for kw, mapped_domain in FALLBACK_KEYWORD_RULES:
        pattern = r'(?<![a-z0-9])' + re.escape(kw) + r'(?![a-z0-9])'
        if re.search(pattern, goal_lower) and mapped_domain in domain_set:
            target_domain = mapped_domain
            break

    if any(w in goal_lower for w in ("advanced", "expert", "production", "senior")):
        level = "Advanced"
    elif any(w in goal_lower for w in ("intermediate", "experience with", "familiar with", "already know")):
        level = "Intermediate"
    else:
        level = "Beginner"

    return {
        "target_domain": target_domain,
        "current_skill_level": level,
        "background_context": user_goal[:120],
        "parser_source": "fallback",
    }


def parse_student_intent(user_goal, available_domains):
    """
    Use Gemini 2.5 Flash with strict JSON schema to extract target_domain,
    current_skill_level, and background_context from natural-language prompts.
    Falls back cleanly to word-boundary matching if Gemini is unavailable.
    """
    if not available_domains:
        return fallback_intent_parse(user_goal, available_domains)

    intent_schema = {
        "type": "OBJECT",
        "properties": {
            "target_domain": {
                "type": "STRING",
                "enum": available_domains,
                "description": "The single best matching domain from DomainPaths for what the student wants to learn."
            },
            "current_skill_level": {
                "type": "STRING",
                "enum": ["Beginner", "Intermediate", "Advanced"],
                "description": "Student's current proficiency level in the target domain."
            },
            "background_context": {
                "type": "STRING",
                "description": "Concise summary of the student's background and prior skills (under 100 chars)."
            }
        },
        "required": ["target_domain", "current_skill_level", "background_context"],
    }

    prompt = f"""Analyze this student's learning request and map their PRIMARY learning goal to one of the exact curriculum domains below.
Important: Distinguish between what the student ALREADY knows (background) and what they WANT TO LEARN (target_domain).
For example, if a student says "I am a CSE student who knows basic Python and wants to learn NLP", the target_domain is "Natural Language Processing (NLP) & Transformers", NOT Machine Learning or Python.

Available curriculum domains:
{json.dumps(available_domains, indent=2)}

Student prompt: "{user_goal}"
"""

    parsed = call_gemini_json(prompt, intent_schema, temperature=0.0)
    if isinstance(parsed, dict) and parsed.get("target_domain") in available_domains:
        level = parsed.get("current_skill_level", "Beginner")
        if level not in ("Beginner", "Intermediate", "Advanced"):
            level = "Beginner"
        return {
            "target_domain": parsed["target_domain"],
            "current_skill_level": level,
            "background_context": (parsed.get("background_context") or user_goal)[:120],
            "parser_source": "gemini",
        }

    return fallback_intent_parse(user_goal, available_domains)


@app.route('/api/generate_path', methods=['POST'])
def generate_path():
    payload = request.get_json(silent=True) or {}
    user_goal = payload.get('goal', '').strip()
    user_diff = payload.get('difficulty', 'All Levels')

    if not user_goal:
        return jsonify({"status": "error", "message": "Please enter a learning goal."})

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch canonical list of domains from DomainPaths
    cursor.execute("SELECT DISTINCT domain FROM DomainPaths ORDER BY domain")
    available_domains = [row['domain'] for row in cursor.fetchall()]

    # ── Step 1: Natural-language intent resolution ──────────────────────────
    intent = parse_student_intent(user_goal, available_domains)
    parent_course = intent.get("target_domain")

    # Last-resort SQL LIKE search if neither Gemini nor word-boundary rules matched
    if not parent_course:
        search_term = f"%{user_goal}%"
        for col in ("domain", "course_name", "skills_covered"):
            cursor.execute(
                f"SELECT DISTINCT domain FROM DomainPaths WHERE {col} LIKE %s LIMIT 1",
                (search_term,)
            )
            match = cursor.fetchone()
            if match:
                parent_course = match['domain']
                intent["target_domain"] = parent_course
                break

    if not parent_course:
        conn.close()
        return jsonify({
            "status": "error",
            "message": (
                f"Could not match '{user_goal}' to a curriculum track. "
                "Try mentioning NLP, Machine Learning, Generative AI, Full-Stack Web Dev, "
                "Cloud/DevOps, DSA, Data Science, or Cybersecurity."
            )
        })

    # ── Step 2: Fetch steps with difficulty filter & deterministic DAG ordering ─
    db_diff = DIFF_MAP.get(user_diff, None)
    difficulty_fallback = False

    if db_diff:
        cursor.execute(
            "SELECT id, course_name, course_url, difficulty, skills_covered "
            "FROM DomainPaths WHERE domain=%s AND difficulty=%s ORDER BY id ASC",
            (parent_course, db_diff)
        )
        steps = cursor.fetchall()

        # Graceful fallback: if < 2 results, widen to All Levels
        if len(steps) < 2:
            difficulty_fallback = True
            cursor.execute(
                "SELECT id, course_name, course_url, difficulty, skills_covered "
                "FROM DomainPaths WHERE domain=%s ORDER BY id ASC",
                (parent_course,)
            )
            steps = cursor.fetchall()
    else:
        cursor.execute(
            "SELECT id, course_name, course_url, difficulty, skills_covered "
            "FROM DomainPaths WHERE domain=%s ORDER BY id ASC",
            (parent_course,)
        )
        steps = cursor.fetchall()

    conn.close()

    # Deterministic prerequisite ordering from knowledge_graph.graphml DAG
    if TOPO_ORDER:
        steps.sort(key=lambda s: (TOPO_ORDER.get(s['course_name'], 999999), s['id']))

    future_courses = recommend_next_step(parent_course)

    path_data = []
    for i, step in enumerate(steps, start=1):
        course = step['course_name']
        url = step.get('course_url', '') or ''
        difficulty = step.get('difficulty', 'Easy') or 'Easy'
        skills = step.get('skills_covered', '') or ''

        path_data.append({
            "step": i,
            "title": course,
            "type": "Module",
            "url": url,
            "difficulty": difficulty,
            "skills_covered": skills,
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
            "difficulty": "Advanced",
            "skills_covered": "Recommended Next Track",
            "explanation": None
        })

    return jsonify({
        "status": "success",
        "path": path_data,
        "domain": parent_course,
        "parsed_intent": intent,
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
    payload = request.get_json(silent=True) or {}
    course_name = payload.get('course_name', '')
    user_goal = payload.get('user_goal', '')
    background_context = payload.get('background_context', '')
    if not course_name or not user_goal:
        return jsonify({"explanation": "This module is part of your personalized learning path."})
    explanation = get_explanation_cached(course_name, user_goal, background_context)
    return jsonify({"explanation": explanation})


# ── API 3b: Actionable Module Details (Practice, Quiz & Projects) ─────────
@app.route('/api/module_actions', methods=['POST'])
def module_actions():
    payload = request.get_json(silent=True) or {}
    course_name = payload.get('course_name', '').strip()
    user_goal = payload.get('user_goal', '').strip()
    background_context = payload.get('background_context', '').strip()
    skills_covered = payload.get('skills_covered', '').strip()

    if not course_name:
        return jsonify({"status": "error", "message": "course_name is required."}), 400

    actions, cached = get_module_actions_cached(
        course_name=course_name,
        user_goal=user_goal or course_name,
        background_context=background_context,
        skills_covered=skills_covered,
    )
    return jsonify({
        "status": "success",
        "cached": cached,
        "actions": actions,
    })


UPLOAD_JOBS = {}
UPLOAD_JOBS_LOCK = threading.Lock()


def _embed_chunks_batched(documents, metadatas, ids, job_id=None):
    """Embed textbook chunks in small low-memory batches for Render Free Tier."""
    batch_size = 16
    added = 0
    for start in range(0, len(documents), batch_size):
        end = start + batch_size
        collection.add(
            documents=documents[start:end],
            metadatas=metadatas[start:end],
            ids=ids[start:end],
        )
        added = min(end, len(documents))
        if job_id:
            with UPLOAD_JOBS_LOCK:
                if job_id in UPLOAD_JOBS:
                    UPLOAD_JOBS[job_id]["chunks_added"] = added
        gc.collect()
    return added


def _run_upload_job(job_id, filename, documents, metadatas, ids):
    """Background worker for embedding multi-page textbooks without hitting proxy timeouts."""
    try:
        added = _embed_chunks_batched(documents, metadatas, ids, job_id=job_id)
        with UPLOAD_JOBS_LOCK:
            UPLOAD_JOBS[job_id].update({
                "status": "success",
                "message": f"Textbook '{filename}' processed successfully.",
                "chunks_added": added,
                "total_vectors": collection.count(),
            })
    except Exception as e:
        with UPLOAD_JOBS_LOCK:
            UPLOAD_JOBS[job_id].update({
                "status": "error",
                "message": f"Embedding/VectorDB error: {str(e)}",
            })


# ── API 4: Upload Textbook PDF (RAG Knowledge Base) ────────────────────────
@app.route('/api/upload_textbook', methods=['POST'])
def upload_textbook():
    if 'file' not in request.files:
        return jsonify({"status": "error", "message": "No file uploaded."}), 400

    file = request.files['file']
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        return jsonify({"status": "error", "message": "Only PDF files are accepted."}), 400

    filename = werkzeug.utils.secure_filename(file.filename) or "uploaded_textbook.pdf"
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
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
        return jsonify({"status": "error", "message": f"Could not read PDF: {str(e)}"}), 400

    if not full_text.strip():
        return jsonify({"status": "error", "message": "PDF appears to be empty or image-only (no extractable text)."}), 400

    chunks = chunk_text(full_text, chunk_size=800, overlap=80)
    batch_uid = uuid.uuid4().hex[:8]

    documents, metadatas, ids = [], [], []
    for i, chunk in enumerate(chunks):
        if chunk.strip():
            documents.append(chunk)
            metadatas.append({
                "source": filename,
                "chunk": i,
                "type": "textbook"   # tagged so RAG prioritises these
            })
            ids.append(f"textbook_{filename}_{batch_uid}_{i}")

    if not documents:
        return jsonify({"status": "error", "message": "No non-empty text chunks extracted from PDF."}), 400

    # Small PDFs finish synchronously; larger textbooks run asynchronously to avoid Render 100s 502 timeouts
    if len(documents) <= 32:
        try:
            added = _embed_chunks_batched(documents, metadatas, ids)
        except Exception as e:
            return jsonify({"status": "error", "message": f"Embedding/VectorDB error: {str(e)}"}), 500
        return jsonify({
            "status": "success",
            "message": f"Textbook '{filename}' processed successfully.",
            "chunks_added": added,
            "total_vectors": collection.count()
        })

    job_id = uuid.uuid4().hex[:12]
    with UPLOAD_JOBS_LOCK:
        UPLOAD_JOBS[job_id] = {
            "status": "processing",
            "message": f"Embedding '{filename}' in background...",
            "chunks_added": 0,
            "total_chunks": len(documents),
            "total_vectors": collection.count(),
        }

    thread = threading.Thread(
        target=_run_upload_job,
        args=(job_id, filename, documents, metadatas, ids),
        daemon=True,
    )
    thread.start()

    return jsonify({
        "status": "processing",
        "job_id": job_id,
        "total_chunks": len(documents),
        "message": f"Uploading '{filename}' ({len(documents)} chunks)...",
    })


@app.route('/api/upload_status/<job_id>', methods=['GET'])
def upload_status(job_id):
    with UPLOAD_JOBS_LOCK:
        job = UPLOAD_JOBS.get(job_id)
        if not job:
            return jsonify({"status": "error", "message": "Upload job not found."}), 404
        return jsonify(dict(job))


# ── API 5: Textbooks list ─────────────────────────────────────────────────
@app.route('/api/textbooks', methods=['GET'])
def list_textbooks():
    uploads_dir = app.config['UPLOAD_FOLDER']
    os.makedirs(uploads_dir, exist_ok=True)
    files = [f for f in os.listdir(uploads_dir) if f.lower().endswith('.pdf')]
    try:
        vec_count = collection.count()
    except Exception:
        vec_count = 0
    return jsonify({"textbooks": files, "total_vectors": vec_count})


# ── API 6: Graph nodes ────────────────────────────────────────────────────
@app.route('/api/nodes', methods=['GET'])
def get_graph_nodes():
    if G is not None:
        return jsonify({"nodes": list(G.nodes)})
    return jsonify({"nodes": []})


if __name__ == '__main__':
    app.run(debug=True, use_reloader=False, port=5000)