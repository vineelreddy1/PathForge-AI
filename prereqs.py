import os
from dotenv import load_dotenv
load_dotenv()
import mysql.connector

# Ensure this matches your database credentials
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': os.getenv('DB_PASSWORD'),
    'database': 'learning_path_generator'
}

# A logical map mapping the course code to its ACTUAL prerequisite course name
prereq_updates = {
    "CLMML01": "Introduction to Machine Learning",             # ML Crash Course needs Intro
    "CLMML04": "Data Preparation and Feature Engineering in ML", # Testing needs Data Prep
    "CLMML11": "Machine Learning Crash Course (Foundation)",     # ML Engineer Path needs Crash Course
    "CLMML12": "Machine Learning Engineer Learning Path",        # Advanced needs ML Engineer Path
    "CLMF001": "Introduction to Machine Learning",             # Fast.ai needs Intro
    "CLMGA02": "Introduction to Generative AI Learning Path"     # Gen AI Dev needs Intro to Gen AI
}

def fix_database():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        
        print("Fixing prerequisite data in MySQL...")
        for code, prereq_text in prereq_updates.items():
            query = "UPDATE LearningModules SET prerequisites = %s WHERE module_code = %s"
            cursor.execute(query, (prereq_text, code))
            print(f"Updated {code} -> Requires: {prereq_text}")
            
        conn.commit()
        print("✅ Database successfully updated!")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    fix_database()