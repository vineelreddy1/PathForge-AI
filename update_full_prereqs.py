import os
from dotenv import load_dotenv
load_dotenv()
import mysql.connector
import re

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': os.getenv('DB_PASSWORD'),
    'database': 'learning_path_generator'
}

def update_prereqs():
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)
    
    # 1. First, fetch all modules
    cursor.execute("SELECT module_code, module_name, prerequisites FROM LearningModules")
    modules = cursor.fetchall()
    
    # Group by prefix
    domains = {}
    for mod in modules:
        code = mod['module_code']
        # e.g., CLMML10 -> prefix 'CLMML', num 10
        match = re.match(r"([A-Za-z]+)(\d+)", code)
        if match:
            prefix = match.group(1).upper()
            num = int(match.group(2))
            
            # Special case for duplicates or strange numbers (like handling multiple CLMML10)
            # Let's just group them and sort.
            if prefix not in domains:
                domains[prefix] = []
            domains[prefix].append((num, code, mod['module_name']))

    # 2. Sort and update
    updates = []
    for prefix, mods in domains.items():
        # Sort by the numeric part
        mods.sort()
        
        for i in range(1, len(mods)):
            # The prerequisite is the EXACT module_name of the previous module in the chain
            prev_name = mods[i-1][2]
            curr_code = mods[i][1]
            curr_name = mods[i][2]
            
            updates.append((prev_name, curr_code))
            print(f"[{prefix}] {curr_name} -> Prereq: {prev_name}")

    # 3. Apply updates to the database
    update_query = "UPDATE LearningModules SET prerequisites = %s WHERE module_code = %s"
    cursor.executemany(update_query, updates)
    conn.commit()
    
    print(f"\nSuccessfully updated {len(updates)} module prerequisites.")
    
    cursor.close()
    conn.close()

if __name__ == '__main__':
    update_prereqs()
