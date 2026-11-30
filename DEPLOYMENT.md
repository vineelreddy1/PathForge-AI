# Production Deployment Guide (GitHub + TiDB Cloud + Render)

This guide walks through pushing the project to your own GitHub repository, connecting a **TiDB Cloud Starter** MySQL database, and deploying on **Render**.

---

## 1. Push to Your GitHub Repository

This repository is configured to push to `https://github.com/vineelreddy1/PathForge-AI.git`:

```bash
git remote -v
# origin -> https://github.com/vineelreddy1/PathForge-AI.git
git status
```

> Confirm `.env` and `venv/` do **not** appear in `git status`, while `knowledge_graph.graphml`, `Dataset/coursera_courses.csv`, `render.yaml`, `.python-version`, `db_config.py`, and `seed_expanded_curriculum.py` **do** appear.

To commit and push updates:

```bash
git add .
git commit -m "Update PathForge AI for Render and TiDB Cloud deployment"
git branch -M main
git push -u origin main
```

---

## 2. Configure TiDB Cloud Starter (MySQL)

1. Sign in to [TiDB Cloud](https://tidbcloud.com/) and open your **Starter** cluster.
2. Click **Connect** → choose **Python / MySQL Connector** and copy:
   - **Host** → `DB_HOST` (e.g., `gateway01.<region>.prod.aws.tidbcloud.com`)
   - **Port** → `DB_PORT` (`4000`)
   - **User** → `DB_USER` (e.g., `<cluster-prefix>.root`)
   - **Password** → `DB_PASSWORD` (generate/save your cluster password)
   - **Database** → `DB_NAME` (set to `learning_path_generator` — avoid `sys`, which is TiDB's system schema)
3. **Zero manual SQL import required**: When `app.py` boots, `init_cloud_db()` automatically enables TLS via `certifi`, creates the `learning_path_generator` database and all 5 tables (`LearningModules`, `DomainPaths`, `ExplainabilityCache`, `ChatResponseCache`, `ModuleActionCache`), and seeds the 8 CSE & AI tracks if empty.

---

## 3. Deploy on Render

### Option A: Render Blueprint (`render.yaml`)
1. In the [Render Dashboard](https://dashboard.render.com/), click **New +** → **Blueprint**.
2. Connect your new GitHub repository. Render automatically detects `render.yaml` (`3.11.9`, build command `pip install -r requirements.txt && python setup_vectordb.py`, start command `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`).
3. Fill in the prompted environment variables when creating the Blueprint:

| Key | Value |
|---|---|
| `GOOGLE_API_KEY` | Your Gemini API key |
| `DB_HOST` | Your TiDB Cloud host (`gateway01....tidbcloud.com`) |
| `DB_PORT` | `4000` |
| `DB_USER` | Your TiDB Cloud username (`<prefix>.root`) |
| `DB_PASSWORD` | Your TiDB Cloud password |
| `DB_NAME` | `learning_path_generator` |

### Option B: Manual Web Service
1. Click **New +** → **Web Service** and select your GitHub repository.
2. Set:
   - **Runtime**: `Python 3` (uses `.python-version` = `3.11.9`)
   - **Build Command**: `pip install -r requirements.txt && python setup_vectordb.py`
   - **Start Command**: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`
3. Add the 6 environment variables from the table above under **Environment** and click **Deploy Web Service**.

> [!NOTE]
> On Render's free tier, local disk is ephemeral. The base course vectors (`./chroma_db_data`) are pre-built during every deploy by `setup_vectordb.py`, while educator-uploaded PDFs in `uploads/` persist only until the container restarts or redeploys unless backed by a Render Persistent Disk.
