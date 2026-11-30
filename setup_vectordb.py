import pandas as pd
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
import os

# 1. Initialize ChromaDB with LOCAL embedding function (matches app.py)
local_ef = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
chroma_client = chromadb.PersistentClient(path="./chroma_db_data")
collection = chroma_client.get_or_create_collection(
    name="course_descriptions",
    embedding_function=local_ef
)



# 3. Load the Coursera CSV — correct path inside Dataset folder
csv_file = "Dataset/coursera_courses.csv"

if not os.path.exists(csv_file):
    print(f"ERROR: File not found at {csv_file}")
    print("Files in Dataset folder:", os.listdir("Dataset"))
    exit()

print(f"Loading {csv_file}...")
df = pd.read_csv(csv_file)
print(f"Found {len(df)} courses. Embedding now...")

# 4. Build documents and insert into ChromaDB
documents, metadatas, ids = [], [], []

for index, row in df.iterrows():
    title = str(row.get('course_title', ''))
    level = str(row.get('course_difficulty', 'Beginner'))
    org   = str(row.get('course_organization', ''))

    text = f"Course: {title}. Provider: {org}. Level: {level}."
    documents.append(text)
    metadatas.append({"title": title, "difficulty": level,"type": "course" })
    ids.append(str(index))

batch_size = 100
for start in range(0, len(documents), batch_size):
    end = start + batch_size
    collection.upsert(
        documents=documents[start:end],
        metadatas=metadatas[start:end],
        ids=ids[start:end],
    )
print(f"Done! {len(documents)} courses embedded into ChromaDB (total vectors: {collection.count()}).")