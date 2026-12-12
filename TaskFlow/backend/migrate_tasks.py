"""
Safe migration helper for existing TaskFlow SQLite databases.

Usage:
    python migrate_tasks.py --email your_email@example.com
"""

import argparse
import os
from dotenv import load_dotenv
from database import execute_query, fetch_all, fetch_one, get_connection, init_db

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def migrate_unassigned_tasks(user_email):
    """Assign existing tasks (where user_id IS NULL) to the specified user account."""
    init_db()
    conn = get_connection()

    unassigned_count = fetch_one(
        conn, "SELECT COUNT(*) AS count FROM tasks WHERE user_id IS NULL"
    )["count"]

    print(f"Found {unassigned_count} existing unassigned task(s).")
    if unassigned_count == 0:
        conn.close()
        return

    if not user_email:
        users = fetch_all(conn, "SELECT id, name, email FROM users ORDER BY id ASC")
        if not users:
            print("No users registered yet. Register an account first, then run this script again.")
            conn.close()
            return

        print("Registered users:")
        for u in users:
            print(f"  - ID {u['id']}: {u['name']} ({u['email']})")

        user_email = input("Enter the email to assign existing tasks to: ").strip().lower()

    target_user = fetch_one(
        conn, "SELECT id, name, email FROM users WHERE email = ?", (user_email.lower(),)
    )

    if target_user is None:
        print(f"No user found with email '{user_email}'. Existing tasks were kept untouched.")
        conn.close()
        return

    execute_query(
        conn,
        "UPDATE tasks SET user_id = ? WHERE user_id IS NULL",
        (target_user["id"],),
    )
    conn.commit()
    conn.close()

    print(
        f"Successfully assigned {unassigned_count} existing task(s) to {target_user['name']} ({target_user['email']})."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Assign legacy tasks to a user account.")
    parser.add_argument("--email", help="Email of the registered user to own existing tasks.")
    args = parser.parse_args()
    migrate_unassigned_tasks(args.email)
