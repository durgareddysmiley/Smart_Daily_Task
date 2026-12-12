from datetime import date, timedelta
from functools import wraps
import logging
import os
import re
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from flask_cors import CORS
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from database import (
    execute_query,
    fetch_all,
    fetch_one,
    get_connection,
    get_database_url,
    get_db_error_types,
    init_db,
    insert_and_get_id,
    is_postgres,
)

# Load local .env variables from backend/.env regardless of working directory
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("taskflow")

app = Flask(__name__)

# Detect production environment (e.g., Render sets RENDER=true or FLASK_ENV=production)
IS_PRODUCTION = bool(
    os.environ.get("RENDER") or os.environ.get("FLASK_ENV") == "production"
)

if IS_PRODUCTION and not get_database_url():
    raise RuntimeError("DATABASE_URL environment variable must be set in production.")

secret_key = os.environ.get("SECRET_KEY", "").strip()
if not secret_key:
    if IS_PRODUCTION:
        raise RuntimeError("SECRET_KEY environment variable must be set in production.")
    secret_key = "taskflow-local-dev-secret-change-me"

app.config["SECRET_KEY"] = secret_key
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "None" if IS_PRODUCTION else "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION

# Configure allowed frontend origins from environment variables (strip trailing slashes)
raw_origins = os.environ.get(
    "CORS_ORIGINS",
    os.environ.get("FRONTEND_URL", "http://localhost:5173,http://127.0.0.1:5173"),
)
allowed_origins = [
    origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()
]

CORS(
    app,
    origins=allowed_origins,
    supports_credentials=True,
    allow_headers=["Content-Type", "Authorization"],
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)

# Token serializer (valid for 7 days by default)
TOKEN_SALT = "taskflow-auth-token"
TOKEN_MAX_AGE_SECONDS = 60 * 60 * 24 * 7
serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])

VALID_PRIORITIES = {"High", "Medium", "Low"}
VALID_STATUSES = {"Pending", "Completed"}
DB_ERROR_TYPES = get_db_error_types()

# Track whether database tables have been verified/created
db_initialized = False


def try_init_db():
    """Initialize database tables without crashing the app if DB is temporarily unavailable."""
    global db_initialized
    try:
        init_db()
        db_initialized = True
    except DB_ERROR_TYPES:
        logger.warning(
            "Database initialization deferred: database is currently unreachable."
        )
        db_initialized = False


# Attempt initial setup at startup, but do not crash if Neon is waking up
try_init_db()


@app.before_request
def ensure_db_ready():
    """Ensure tables exist before handling API requests if startup init was deferred."""
    if request.endpoint in ("home", "health_check") or request.method == "OPTIONS":
        return None
    if not db_initialized:
        try_init_db()
        if not db_initialized:
            return (
                jsonify(
                    {
                        "error": "Database is temporarily unavailable. Please try again shortly."
                    }
                ),
                503,
            )
    return None


@app.errorhandler(Exception)
def handle_unexpected_error(err):
    """Return safe JSON errors without exposing internal details or credentials."""
    if isinstance(err, DB_ERROR_TYPES):
        logger.error("Database operation failed: %s", type(err).__name__)
        return (
            jsonify(
                {
                    "error": "Database is temporarily unavailable. Please try again shortly."
                }
            ),
            503,
        )
    logger.exception("Unexpected server error")
    return jsonify({"error": "An unexpected server error occurred."}), 500


@app.errorhandler(404)
def handle_not_found(_err):
    return jsonify({"error": "Endpoint not found."}), 404


@app.errorhandler(405)
def handle_method_not_allowed(_err):
    return jsonify({"error": "HTTP method not allowed."}), 405


def create_auth_token(user_id):
    """Create a signed token containing the authenticated user's ID."""
    return serializer.dumps({"user_id": user_id}, salt=TOKEN_SALT)


def verify_auth_token(token):
    """Verify the signed token and return user_id, or None if invalid/expired."""
    try:
        payload = serializer.loads(
            token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE_SECONDS
        )
        return payload.get("user_id")
    except (BadSignature, SignatureExpired):
        return None


def extract_bearer_token():
    """Read the Bearer token from the Authorization header."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return ""


def login_required(route_fn):
    """Protect routes so only authenticated users with valid, unrevoked tokens can access."""

    @wraps(route_fn)
    def wrapper(*args, **kwargs):
        token = extract_bearer_token()
        if not token:
            return jsonify({"error": "Authentication required. Please log in."}), 401

        user_id = verify_auth_token(token)
        if user_id is None:
            return (
                jsonify({"error": "Invalid or expired session. Please log in again."}),
                401,
            )

        conn = get_connection()
        try:
            revoked = fetch_one(
                conn, "SELECT token FROM revoked_tokens WHERE token = ?", (token,)
            )
            if revoked is not None:
                return (
                    jsonify(
                        {"error": "Session has been logged out. Please log in again."}
                    ),
                    401,
                )

            user = fetch_one(
                conn, "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
            )
        finally:
            conn.close()

        if user is None:
            return jsonify({"error": "User account not found."}), 401

        g.current_user = user
        g.current_token = token
        return route_fn(*args, **kwargs)

    return wrapper


def row_to_dict(row):
    """Convert a database task row into a plain Python dictionary."""
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "title": row["title"],
        "description": row["description"],
        "category": row["category"],
        "priority": row["priority"],
        "due_date": row["due_date"],
        "status": row["status"],
    }


def is_valid_email(email):
    """Simple email format check."""
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))


def is_valid_iso_date(value):
    """Validate YYYY-MM-DD date strings."""
    try:
        date.fromisoformat(value)
        return True
    except (TypeError, ValueError):
        return False


def validate_task_fields(
    title, description, category, priority, due_date, status
):
    """Validate and normalize task fields; return an error message or None."""
    if not title:
        return "Title is required."
    if len(title) > 200:
        return "Title must be 200 characters or fewer."
    if len(description) > 1000:
        return "Description must be 1000 characters or fewer."
    if not category or len(category) > 50:
        return "Category must be between 1 and 50 characters."
    if priority not in VALID_PRIORITIES:
        return "Priority must be High, Medium, or Low."
    if not is_valid_iso_date(due_date):
        return "Due date must be a valid date (YYYY-MM-DD)."
    if status not in VALID_STATUSES:
        return "Status must be Pending or Completed."
    return None


@app.route("/", methods=["GET"])
def home():
    """Root endpoint confirming the API service is online."""
    return (
        jsonify(
            {"message": "TaskFlow API is running successfully!", "status": "online"}
        ),
        200,
    )


@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint for Render."""
    try:
        conn = get_connection()
        try:
            fetch_one(conn, "SELECT 1 AS ok")
        finally:
            conn.close()
        return jsonify({"status": "ok", "database": "connected"}), 200
    except DB_ERROR_TYPES:
        return jsonify({"status": "degraded", "database": "unavailable"}), 200


# -------------------- Authentication Routes --------------------


@app.route("/auth/register", methods=["POST"])
def register():
    """Register a new user account with a securely hashed password."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if not name or len(name) > 100:
        return jsonify({"error": "Full name is required (max 100 characters)."}), 400
    if not is_valid_email(email) or len(email) > 254:
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 6 or len(password) > 128:
        return jsonify({"error": "Password must be 6 to 128 characters long."}), 400
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match."}), 400

    conn = get_connection()
    try:
        existing_user = fetch_one(
            conn, "SELECT id FROM users WHERE email = ?", (email,)
        )
        if existing_user is not None:
            return jsonify({"error": "An account with this email already exists."}), 409

        password_hash = generate_password_hash(password)
        new_user_id = insert_and_get_id(
            conn,
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash),
        )
        conn.commit()
    finally:
        conn.close()

    return (
        jsonify(
            {
                "message": "Registration successful! Please log in.",
                "user": {"id": new_user_id, "name": name, "email": email},
            }
        ),
        201,
    )


@app.route("/auth/login", methods=["POST"])
def login():
    """Verify user email and password and return an authentication token."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    conn = get_connection()
    try:
        user = fetch_one(
            conn,
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (email,),
        )
    finally:
        conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    token = create_auth_token(user["id"])
    return (
        jsonify(
            {
                "message": "Login successful.",
                "token": token,
                "user": {
                    "id": user["id"],
                    "name": user["name"],
                    "email": user["email"],
                },
            }
        ),
        200,
    )


@app.route("/auth/logout", methods=["POST"])
@login_required
def logout():
    """Revoke the current authentication token."""
    conn = get_connection()
    try:
        if is_postgres():
            execute_query(
                conn,
                "INSERT INTO revoked_tokens (token) VALUES (?) ON CONFLICT (token) DO NOTHING",
                (g.current_token,),
            )
        else:
            execute_query(
                conn,
                "INSERT OR IGNORE INTO revoked_tokens (token) VALUES (?)",
                (g.current_token,),
            )
        conn.commit()
    finally:
        conn.close()

    return jsonify({"message": "Logged out successfully."}), 200


@app.route("/auth/me", methods=["GET"])
@login_required
def get_current_user():
    """Return the currently authenticated user's profile."""
    return jsonify({"user": g.current_user}), 200


# -------------------- Protected Task Routes --------------------


@app.route("/tasks", methods=["GET"])
@login_required
def get_tasks():
    """Get all tasks belonging to the logged-in user."""
    user_id = g.current_user["id"]
    conn = get_connection()
    try:
        rows = fetch_all(
            conn,
            "SELECT * FROM tasks WHERE user_id = ? ORDER BY due_date ASC, id DESC",
            (user_id,),
        )
    finally:
        conn.close()

    return jsonify([row_to_dict(row) for row in rows]), 200


@app.route("/tasks", methods=["POST"])
@login_required
def add_task():
    """Create a new task owned by the logged-in user."""
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    category = (data.get("category") or "General").strip()
    priority = (data.get("priority") or "Medium").strip()
    due_date = (data.get("due_date") or date.today().isoformat()).strip()
    status = (data.get("status") or "Pending").strip()

    validation_error = validate_task_fields(
        title, description, category, priority, due_date, status
    )
    if validation_error:
        return jsonify({"error": validation_error}), 400

    # Always use the verified user ID from the token (never trust frontend user_id)
    user_id = g.current_user["id"]

    conn = get_connection()
    try:
        new_id = insert_and_get_id(
            conn,
            """
            INSERT INTO tasks (user_id, title, description, category, priority, due_date, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, title, description, category, priority, due_date, status),
        )
        conn.commit()

        new_row = fetch_one(
            conn, "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (new_id, user_id)
        )
    finally:
        conn.close()

    return jsonify(row_to_dict(new_row)), 201


@app.route("/tasks/<int:task_id>", methods=["PUT"])
@login_required
def update_task(task_id):
    """Update an existing task after verifying ownership."""
    user_id = g.current_user["id"]
    data = request.get_json(silent=True) or {}

    conn = get_connection()
    try:
        existing = fetch_one(conn, "SELECT * FROM tasks WHERE id = ?", (task_id,))
        if existing is None:
            return jsonify({"error": "Task not found."}), 404

        if existing["user_id"] != user_id:
            return (
                jsonify({"error": "You do not have permission to update this task."}),
                403,
            )

        title = (
            data["title"].strip()
            if "title" in data and data["title"] is not None
            else existing["title"]
        )
        description = (
            data["description"].strip()
            if "description" in data and data["description"] is not None
            else existing["description"]
        )
        category = (
            data["category"].strip()
            if "category" in data and data["category"] is not None
            else existing["category"]
        )
        priority = (data.get("priority") or existing["priority"]).strip()
        due_date = (data.get("due_date") or existing["due_date"]).strip()
        status = (data.get("status") or existing["status"]).strip()

        validation_error = validate_task_fields(
            title, description, category, priority, due_date, status
        )
        if validation_error:
            return jsonify({"error": validation_error}), 400

        execute_query(
            conn,
            """
            UPDATE tasks
            SET title = ?, description = ?, category = ?, priority = ?, due_date = ?, status = ?
            WHERE id = ? AND user_id = ?
            """,
            (title, description, category, priority, due_date, status, task_id, user_id),
        )
        conn.commit()

        updated = fetch_one(
            conn, "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        )
    finally:
        conn.close()

    return jsonify(row_to_dict(updated)), 200


@app.route("/tasks/<int:task_id>", methods=["DELETE"])
@login_required
def delete_task(task_id):
    """Delete a task after verifying ownership."""
    user_id = g.current_user["id"]
    conn = get_connection()
    try:
        existing = fetch_one(conn, "SELECT * FROM tasks WHERE id = ?", (task_id,))
        if existing is None:
            return jsonify({"error": "Task not found."}), 404

        if existing["user_id"] != user_id:
            return (
                jsonify({"error": "You do not have permission to delete this task."}),
                403,
            )

        execute_query(
            conn, "DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({"message": "Task deleted successfully."}), 200


@app.route("/tasks/<int:task_id>/complete", methods=["PATCH"])
@login_required
def complete_task(task_id):
    """Mark a task as Completed or Pending after verifying ownership."""
    user_id = g.current_user["id"]
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "Completed").strip()

    if new_status not in VALID_STATUSES:
        return jsonify({"error": "Status must be Pending or Completed."}), 400

    conn = get_connection()
    try:
        existing = fetch_one(conn, "SELECT * FROM tasks WHERE id = ?", (task_id,))
        if existing is None:
            return jsonify({"error": "Task not found."}), 404

        if existing["user_id"] != user_id:
            return (
                jsonify({"error": "You do not have permission to update this task."}),
                403,
            )

        execute_query(
            conn,
            "UPDATE tasks SET status = ? WHERE id = ? AND user_id = ?",
            (new_status, task_id, user_id),
        )
        conn.commit()

        updated = fetch_one(
            conn, "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        )
    finally:
        conn.close()

    return jsonify(row_to_dict(updated)), 200


@app.route("/dashboard", methods=["GET"])
@login_required
def get_dashboard():
    """Calculate and return dashboard statistics for the logged-in user only."""
    user_id = g.current_user["id"]
    today = date.today()
    today_str = today.isoformat()
    week_start_str = (today - timedelta(days=6)).isoformat()

    conn = get_connection()
    try:
        rows = fetch_all(
            conn, "SELECT status, due_date FROM tasks WHERE user_id = ?", (user_id,)
        )
    finally:
        conn.close()

    total_tasks = len(rows)
    completed_tasks = 0
    pending_tasks = 0
    todays_tasks = 0
    todays_completed = 0
    weekly_completed_tasks = 0
    daily_counts = {}

    for row in rows:
        task_status = row["status"]
        due = row["due_date"]

        if task_status == "Completed":
            completed_tasks += 1
        else:
            pending_tasks += 1

        if due == today_str:
            todays_tasks += 1
            if task_status == "Completed":
                todays_completed += 1

        if task_status == "Completed" and week_start_str <= due <= today_str:
            weekly_completed_tasks += 1

        counts = daily_counts.setdefault(due, {"total": 0, "completed": 0})
        counts["total"] += 1
        if task_status == "Completed":
            counts["completed"] += 1

    # Build 7-day chart data for the logged-in user (last 6 days + today)
    weekly_chart = []
    for days_ago in range(6, -1, -1):
        day_date = today - timedelta(days=days_ago)
        day_str = day_date.isoformat()
        day_stats = daily_counts.get(day_str, {"total": 0, "completed": 0})

        weekly_chart.append(
            {
                "day": day_date.strftime("%a"),
                "date": day_str,
                "completed": day_stats["completed"],
                "total": day_stats["total"],
            }
        )

    # Avoid division by zero when there are no tasks
    completion_percentage = (
        round((completed_tasks / total_tasks) * 100, 1) if total_tasks > 0 else 0
    )
    daily_completion_percentage = (
        round((todays_completed / todays_tasks) * 100, 1)
        if todays_tasks > 0
        else 0
    )

    return (
        jsonify(
            {
                "total_tasks": total_tasks,
                "completed_tasks": completed_tasks,
                "pending_tasks": pending_tasks,
                "todays_tasks": todays_tasks,
                "todays_completed": todays_completed,
                "completion_percentage": completion_percentage,
                "daily_completion_percentage": daily_completion_percentage,
                "weekly_completed_tasks": weekly_completed_tasks,
                "weekly_chart": weekly_chart,
            }
        ),
        200,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=not IS_PRODUCTION, host="0.0.0.0", port=port)
