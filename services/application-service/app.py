from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import os
import requests

app = Flask(__name__)
CORS(app)

DB_PATH = "/data/applications.db"
AUTH_SERVICE_URL = os.environ.get("AUTH_SERVICE_URL", "http://auth-service:5001")
JOB_SERVICE_URL = os.environ.get("JOB_SERVICE_URL", "http://job-service:5002")

def get_db():
    os.makedirs("/data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                job_title TEXT NOT NULL,
                company TEXT NOT NULL,
                applicant_id INTEGER NOT NULL,
                applicant_email TEXT NOT NULL,
                applicant_name TEXT NOT NULL,
                cover_letter TEXT,
                status TEXT DEFAULT 'pending',
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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

def get_job(job_id):
    try:
        response = requests.get(f"{JOB_SERVICE_URL}/jobs/{job_id}")
        return response.json() if response.status_code == 200 else None
    except Exception:
        return None

def get_token(request):
    return request.headers.get("Authorization", "").replace("Bearer ", "")

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "service": "application-service"})

@app.route("/applications", methods=["POST"])
def apply_for_job():
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    if user.get("role") != "jobseeker":
        return jsonify({"error": "Only job seekers can apply for jobs"}), 403

    data = request.get_json()
    job_id = data.get("job_id")
    if not job_id:
        return jsonify({"error": "job_id is required"}), 400

    job = get_job(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404

    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM applications WHERE job_id = ? AND applicant_id = ?",
            (job_id, user["user_id"])
        ).fetchone()

        if existing:
            return jsonify({"error": "You have already applied for this job"}), 409

        cursor = conn.execute("""
            INSERT INTO applications (job_id, job_title, company, applicant_id, applicant_email, applicant_name, cover_letter)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            job_id, job["title"], job["company"],
            user["user_id"], user["email"],
            data.get("applicant_name", user["email"]),
            data.get("cover_letter", "")
        ))
        app_id = cursor.lastrowid

    return jsonify({"message": "Application submitted successfully", "application_id": app_id}), 201

@app.route("/applications/mine", methods=["GET"])
def my_applications():
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    with get_db() as conn:
        apps = conn.execute(
            "SELECT * FROM applications WHERE applicant_id = ? ORDER BY applied_at DESC",
            (user["user_id"],)
        ).fetchall()

    return jsonify([dict(a) for a in apps])

@app.route("/applications/job/<int:job_id>", methods=["GET"])
def applications_for_job(job_id):
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    if user.get("role") != "employer":
        return jsonify({"error": "Only employers can view job applications"}), 403

    with get_db() as conn:
        apps = conn.execute(
            "SELECT * FROM applications WHERE job_id = ? ORDER BY applied_at DESC",
            (job_id,)
        ).fetchall()

    return jsonify([dict(a) for a in apps])

@app.route("/applications/<int:app_id>/status", methods=["PUT"])
def update_status(app_id):
    token = get_token(request)
    user_data = verify_token(token)

    if not user_data or not user_data.get("valid"):
        return jsonify({"error": "Unauthorized"}), 401

    user = user_data.get("user", {})
    if user.get("role") != "employer":
        return jsonify({"error": "Only employers can update application status"}), 403

    data = request.get_json()
    new_status = data.get("status")
    if new_status not in ["pending", "reviewed", "shortlisted", "rejected", "hired"]:
        return jsonify({"error": "Invalid status"}), 400

    with get_db() as conn:
        conn.execute("UPDATE applications SET status = ? WHERE id = ?", (new_status, app_id))

    return jsonify({"message": f"Application status updated to {new_status}"})

@app.route("/applications/stats", methods=["GET"])
def stats():
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) as count FROM applications").fetchone()["count"]
        by_status = conn.execute(
            "SELECT status, COUNT(*) as count FROM applications GROUP BY status"
        ).fetchall()

    return jsonify({
        "total_applications": total,
        "by_status": [dict(s) for s in by_status]
    })

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5003, debug=False)
