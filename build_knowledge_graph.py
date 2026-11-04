import os
from dotenv import load_dotenv
import mysql.connector
import networkx as nx
from google import genai
import json
import time

load_dotenv()

# --- CONFIGURATION ---
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': os.getenv('DB_PASSWORD'),
    'database': 'learning_path_generator'
}

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
client = genai.Client(api_key=GOOGLE_API_KEY)

def fetch_modules_from_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)
    query = "SELECT module_code, module_name, prerequisites FROM LearningModules"
    cursor.execute(query)
    results = cursor.fetchall()
    conn.close()
    return results

def ai_extract_with_retry(course_name, prereq_text):
    prompt = f"""
    You are an educational ontology expert.
    Analyze the prerequisite text for the course: "{course_name}".
    Prerequisite Text: "{prereq_text}"
    Identify the specific topics or concepts required.
    Return ONLY a JSON list of strings. Example: ["Linear Algebra", "Python"]
    """
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model='gemini-2.0-flash', 
                contents=prompt
            )
            cleaned_text = response.text.replace("```json", "").replace("```", "").strip()
            return json.loads(cleaned_text)
        except Exception as e:
            error_str = str(e).lower()
            if "429" in error_str or "quota" in error_str:
                print(f"      [!] API Busy. Waiting 15s...")
                time.sleep(15)
            else:
                return []
    return []

def build_knowledge_graph():
    print("1. Fetching data from MySQL...")
    modules = fetch_modules_from_db()
    print(f"   -> Found {len(modules)} modules.")

    # Create a list of all exact course names for our "Fast Path"
    all_course_names = [m['module_name'].strip().lower() for m in modules]

    G = nx.DiGraph()
    print("\n2. Building Ontology...")
    
    for i, module in enumerate(modules): 
        code = module['module_code']
        name = module['module_name']
        prereq_raw = module['prerequisites']
        
        G.add_node(name, type='course', code=code)
        
        # Check if prerequisite exists
        if prereq_raw and str(prereq_raw).lower() not in ["no", "none", "nan"]:
            print(f"   [{i+1}/{len(modules)}] Analysing: {name}...")
            
            clean_prereq = str(prereq_raw).strip()
            
            # THE FAST PATH: If the DB text exactly matches a course name, skip the AI!
            if clean_prereq.lower() in all_course_names:
                print("      -> (Clean Data Detected: Bypassing AI to save Quota)")
                required_topics = [clean_prereq]
            else:
                # Only use AI if the text is messy
                required_topics = ai_extract_with_retry(name, prereq_raw)
                time.sleep(3) # Be polite to the API
            
            # Draw the arrows (Edges)
            for topic in required_topics:
                G.add_node(topic, type='concept')
                G.add_edge(topic, name, relation='prerequisite')
                print(f"      -> GRAPH LINK ADDED: {topic} --> {name}")

    print("\n3. Saving Graph...")
    nx.write_graphml(G, "knowledge_graph.graphml")
    print("   -> Graph saved to 'knowledge_graph.graphml'. SUCCESS!")

if __name__ == "__main__":
    build_knowledge_graph()