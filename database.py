
import os
import sqlite3
from pathlib import Path

# Project directory
BASE_DIR = Path(__file__).resolve().parent

# Database location:
# Windows: database/expense_tracker.db
# Render: /var/data/expense_tracker.db
DATABASE_PATH = os.environ.get("DATABASE_PATH")

if DATABASE_PATH:
    DB_PATH = Path(DATABASE_PATH)
else:
    DB_PATH = BASE_DIR / "database" / "expense_tracker.db"

# Ensure database directory exists
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    connection = get_connection()

    try:
        # Load existing application schema
        schema_path = BASE_DIR / "schema.sql"

        with open(schema_path, "r", encoding="utf-8") as file:
            sql_script = file.read()

        connection.executescript(sql_script)

        # Create users table using the actual project schema
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Check whether expenses already has user_id
        columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(expenses)"
            ).fetchall()
        ]

        if "user_id" not in columns:
            connection.execute("""
                ALTER TABLE expenses
                ADD COLUMN user_id INTEGER REFERENCES users(id)
            """)

        if "place" not in columns:
            connection.execute("""
                ALTER TABLE expenses
                ADD COLUMN place TEXT
            """)

        # Index for user-specific queries
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_expenses_user_id
            ON expenses(user_id)
        """)

        connection.commit()

        print("Database initialization successful!")
        print("Users table ready.")
        print("Expenses table ready.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    init_db()
