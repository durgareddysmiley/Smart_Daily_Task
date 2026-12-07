import os
import sqlite3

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


def get_connection():
    """Open and return a database connection (PostgreSQL in production, SQLite locally)."""
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(get_database_url(), row_factory=dict_row)

    conn = sqlite3.connect(DB_PATH)
    # row_factory lets us access columns by name (like a dictionary)
    conn.row_factory = sqlite3.Row
    return conn


def adapt_sql(sql):
    """Convert SQLite '?' placeholders to PostgreSQL '%s' placeholders when needed."""
    return sql.replace("?", "%s") if is_postgres() else sql


def fetch_all(conn, sql, params=()):
    """Run a SELECT query and return a list of dictionary-like rows."""
    cursor = conn.execute(adapt_sql(sql), params)
    return cursor.fetchall()


def fetch_one(conn, sql, params=()):
    """Run a SELECT query and return a single row or None."""
    cursor = conn.execute(adapt_sql(sql), params)
    return cursor.fetchone()


def execute_query(conn, sql, params=()):
    """Execute an INSERT, UPDATE, or DELETE statement."""
    conn.execute(adapt_sql(sql), params)


def insert_and_get_id(conn, sql, params=()):
    """Insert a row and return its newly generated primary key id."""
    adapted = adapt_sql(sql)
    if is_postgres():
        row = conn.execute(f"{adapted} RETURNING id", params).fetchone()
        return row["id"]

    cursor = conn.cursor()
    cursor.execute(adapted, params)
    return cursor.lastrowid


def init_db():
    """Create tables if missing and safely migrate existing SQLite tasks table."""
    conn = get_connection()
    id_column = (
        "SERIAL PRIMARY KEY" if is_postgres() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    )

    # 1. Users table for authentication
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS users (
            id {id_column},
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
        """
    )

    # 2. Tasks table with user_id foreign key to isolate each user's tasks
    conn.execute(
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
        """
    )

    # 3. Safe migration for existing SQLite databases created before user_id existed
    if not is_postgres():
        columns = [
            row["name"]
            for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
        ]
        if "user_id" not in columns:
            conn.execute(
                "ALTER TABLE tasks ADD COLUMN user_id INTEGER REFERENCES users(id)"
            )

    # 4. Revoked tokens table so logout invalidates tokens on the server
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            token TEXT PRIMARY KEY
        )
        """
    )

    conn.commit()
    conn.close()
