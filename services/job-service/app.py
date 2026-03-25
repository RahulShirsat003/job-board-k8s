from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import os
import requests

app = Flask(__name__)
CORS(app)

DB_PATH = "/data/jobs.db"
AUTH_SERVICE_URL = os.environ.get("AUTH_SERVICE_URL", "http://auth-service:5001")

def get_db():
    os.makedirs("/data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                location TEXT NOT NULL,
                job_type TEXT DEFAULT 'full-time',
                salary TEXT,
                description TEXT NOT NULL,
                requirements TEXT,
                employer_id INTEGER NOT NULL,
                employer_email TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

def verify_token(token):
    try:
        response = requests.post(
            f"{AUTH_SERVICE_URL}/auth/verify",
            headers={"Authorization": f"Bearer {token}"}
        )
        return response.json() if response.status_code == 200 else None
    except Exception:
        return None

def get_token(request):
    return request.headers.get("Authorization", "").replace("Bearer ", "")

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "service": "job-service"})

@app.route("/jobs", methods=["GET"])
def list_jobs():
    search = request.args.get("search", "")
    location = request.args.get("location", "")
    job_type = request.args.get("job_type", "")

    query = "SELECT * FROM jobs WHERE status = 'active'"
    params = []

    if search:
        query += " AND (title LIKE ? OR company LIKE ? OR description LIKE ?)"
        params += [f"%{search}%", f"%{search}%", f"%{search}%"]
    if location:
        query += " AND location LIKE ?"
        params.append(f"%{location}%")
    if job_type:
        query += " AND job_type = ?"
        params.append(job_type)

    query += " ORDER BY created_at DESC"

    with get_db() as conn:
        jobs = conn.execute(query, params).fetchall()

    return jsonify([dict(j) for j in jobs])

@app.route("/jobs/<int:job_id>", methods=["GET"])
def get_job(job_id):
    with get_db() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(dict(job))

@app.route("/jobs", methods=["POST"])
def create_job():
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    if user.get("role") != "employer":
        return jsonify({"error": "Only employers can post jobs"}), 403

    data = request.get_json()
    required = ["title", "company", "location", "description"]
    if not all(data.get(f) for f in required):
        return jsonify({"error": "title, company, location, description are required"}), 400

    with get_db() as conn:
        cursor = conn.execute("""
            INSERT INTO jobs (title, company, location, job_type, salary, description, requirements, employer_id, employer_email)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["title"], data["company"], data["location"],
            data.get("job_type", "full-time"), data.get("salary", ""),
            data["description"], data.get("requirements", ""),
            user["user_id"], user["email"]
        ))
        job_id = cursor.lastrowid

    return jsonify({"message": "Job posted successfully", "job_id": job_id}), 201

@app.route("/jobs/<int:job_id>", methods=["PUT"])
def update_job(job_id):
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    with get_db() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            return jsonify({"error": "Job not found"}), 404
        if job["employer_id"] != user["user_id"]:
            return jsonify({"error": "You can only edit your own jobs"}), 403

        data = request.get_json()
        conn.execute("""
            UPDATE jobs SET title=?, location=?, job_type=?, salary=?, description=?, requirements=?, status=?
            WHERE id=?
        """, (
            data.get("title", job["title"]),
            data.get("location", job["location"]),
            data.get("job_type", job["job_type"]),
            data.get("salary", job["salary"]),
            data.get("description", job["description"]),
            data.get("requirements", job["requirements"]),
            data.get("status", job["status"]),
            job_id
        ))

    return jsonify({"message": "Job updated successfully"})

@app.route("/jobs/<int:job_id>", methods=["DELETE"])
def delete_job(job_id):
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    with get_db() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            return jsonify({"error": "Job not found"}), 404
        if job["employer_id"] != user["user_id"]:
            return jsonify({"error": "You can only delete your own jobs"}), 403
        conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

    return jsonify({"message": "Job deleted successfully"})

@app.route("/jobs/employer/mine", methods=["GET"])
def my_jobs():
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    with get_db() as conn:
        jobs = conn.execute(
            "SELECT * FROM jobs WHERE employer_id = ? ORDER BY created_at DESC",
            (user["user_id"],)
        ).fetchall()

    return jsonify([dict(j) for j in jobs])

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5002, debug=False)
