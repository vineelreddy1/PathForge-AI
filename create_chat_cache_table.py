from db_config import get_db_connection

conn = get_db_connection()
cursor = conn.cursor()

cursor.execute("""
    CREATE TABLE IF NOT EXISTS ChatResponseCache (
        id            INT AUTO_INCREMENT PRIMARY KEY,
        question_hash CHAR(32) NOT NULL UNIQUE,
        question_text TEXT NOT NULL,
        response_text TEXT NOT NULL,
        created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
""")
conn.commit()
print("ChatResponseCache table created successfully.")
cursor.close()
conn.close()
