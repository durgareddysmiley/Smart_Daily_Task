import os
import sqlite3
import ssl
from urllib.parse import parse_qs, unquote, urlparse

# Default local SQLite database path inside the backend folder
DB_PATH = os.path.join(os.path.dirname(__file__), "tasks.db")


def get_database_url():
    """Return the PostgreSQL connection URL if set, normalizing old postgres:// prefix."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def is_postgres():
    """Return True when configured to use PostgreSQL instead of SQLite."""
    return bool(get_database_url())


def get_db_error_types():
    """Return tuple of database exception classes for safe error handling."""
    error_types = [sqlite3.Error, OSError]
    try:
        import pg8000.exceptions

        error_types.extend([pg8000.exceptions.Error, pg8000.exceptions.InterfaceError])
    except ImportError:
        pass
    return tuple(error_types)


def _connect_postgres():
    """Connect to PostgreSQL (such as Neon) using pure-Python pg8000."""
    import pg8000.dbapi

    parsed = urlparse(get_database_url())
    query_params = parse_qs(parsed.query)
    ssl_mode = query_params.get("sslmode", [""])[0].lower()

    ssl_context = None
    is_local_host = parsed.hostname in ("localhost", "127.0.0.1")
    if ssl_mode in ("require", "verify-ca", "verify-full") or not is_local_host:
        ssl_context = ssl.create_default_context()

    return pg8000.dbapi.connect(
        user=unquote(parsed.username or ""),
        password=unquote(parsed.password or ""),
        host=parsed.hostname,
        port=parsed.port or 5432,
        database=parsed.path.lstrip("/"),
        ssl_context=ssl_context,
        timeout=10,
    )


def get_connection():
    """Open and return a database connection (PostgreSQL in production, SQLite locally)."""
    if is_postgres():
        return _connect_postgres()

    conn = sqlite3.connect(DB_PATH, timeout=10)
    # row_factory lets us access columns by name (like a dictionary)
    conn.row_factory = sqlite3.Row
    return conn


def adapt_sql(sql):
    """Convert SQLite '?' placeholders to PostgreSQL '%s' placeholders when needed."""
    return sql.replace("?", "%s") if is_postgres() else sql


def _rows_to_dicts(cursor, rows):
    """Convert database rows from either SQLite or pg8000 into plain dictionaries."""
    if not rows:
        return []
    if is_postgres():
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in rows]
    return [dict(row) for row in rows]


def fetch_all(conn, sql, params=()):
    """Run a SELECT query and return a list of plain Python dictionaries."""
    cursor = conn.cursor()
    cursor.execute(adapt_sql(sql), params)
    rows = cursor.fetchall()
    return _rows_to_dicts(cursor, rows)


def fetch_one(conn, sql, params=()):
    """Run a SELECT query and return a single dictionary row or None."""
    cursor = conn.cursor()
    cursor.execute(adapt_sql(sql), params)
    row = cursor.fetchone()
    if row is None:
        return None
    if is_postgres():
        columns = [col[0] for col in cursor.description]
        return dict(zip(columns, row))
    return dict(row)


def execute_query(conn, sql, params=()):
    """Execute an INSERT, UPDATE, or DELETE statement."""
    cursor = conn.cursor()
    cursor.execute(adapt_sql(sql), params)


def insert_and_get_id(conn, sql, params=()):
    """Insert a row and return its newly generated primary key id."""
    adapted = adapt_sql(sql)
    cursor = conn.cursor()
    if is_postgres():
        cursor.execute(f"{adapted} RETURNING id", params)
        return cursor.fetchone()[0]

    cursor.execute(adapted, params)
    return cursor.lastrowid


def init_db():
    """Create tables if missing and safely migrate existing tasks tables."""
    conn = get_connection()
    try:
        id_column = (
            "SERIAL PRIMARY KEY"
            if is_postgres()
            else "INTEGER PRIMARY KEY AUTOINCREMENT"
        )

        # 1. Users table for authentication
        execute_query(
            conn,
            f"""
            CREATE TABLE IF NOT EXISTS users (
                id {id_column},
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            )
            """,
        )

        # 2. Tasks table with user_id foreign key to isolate each user's tasks
        execute_query(
            conn,
            f"""
            CREATE TABLE IF NOT EXISTS tasks (
                id {id_column},
                user_id INTEGER REFERENCES users(id),
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                category TEXT NOT NULL DEFAULT 'General',
                priority TEXT NOT NULL DEFAULT 'Medium',
                due_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
            )
            """,
        )

        # 3. Safe migration if tasks table existed before user_id was added
        if is_postgres():
            execute_query(
                conn,
                "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id)",
            )
        else:
            columns = [
                row["name"]
                for row in fetch_all(conn, "PRAGMA table_info(tasks)")
            ]
            if "user_id" not in columns:
                execute_query(
                    conn,
                    "ALTER TABLE tasks ADD COLUMN user_id INTEGER REFERENCES users(id)",
                )

        # 4. Revoked tokens table so logout invalidates tokens on the server
        execute_query(
            conn,
            """
            CREATE TABLE IF NOT EXISTS revoked_tokens (
                token TEXT PRIMARY KEY
            )
            """,
        )

        conn.commit()
    finally:
        conn.close()
