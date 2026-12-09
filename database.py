import os
import sqlite3

DB_NAME = os.getenv("DB_PATH", "epic_bot.db")


def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS subscribers (
                chat_id INTEGER PRIMARY KEY,
                subscribed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sent_games (
                game_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
    CREATE TABLE IF NOT EXISTS sent_game_recipients (
        game_id TEXT NOT NULL,
        chat_id INTEGER NOT NULL,
        sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (game_id, chat_id)
        )
    """)


def subscribe(chat_id):
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO subscribers (chat_id) VALUES (?)",
            (chat_id,)
        )


def unsubscribe(chat_id):
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            "DELETE FROM subscribers WHERE chat_id = ?",
            (chat_id,)
        )


def get_subscribers():
    with sqlite3.connect(DB_NAME) as conn:
        rows = conn.execute(
            "SELECT chat_id FROM subscribers"
        ).fetchall()

    return [row[0] for row in rows]


def is_game_sent(game_id):
    with sqlite3.connect(DB_NAME) as conn:
        row = conn.execute(
            "SELECT 1 FROM sent_games WHERE game_id = ?",
            (str(game_id),)
        ).fetchone()

    return row is not None


def mark_game_sent(game_id, title):
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO sent_games (game_id, title)
            VALUES (?, ?)
            """,
            (str(game_id), title)
        )


def is_game_sent_to_chat(game_id, chat_id):
    with sqlite3.connect(DB_NAME) as conn:
        row = conn.execute(
            """
            SELECT 1 FROM sent_game_recipients
            WHERE game_id = ? AND chat_id = ?
            """,
            (str(game_id), chat_id)
        ).fetchone()

    return row is not None


def mark_game_sent_to_chat(game_id, chat_id):
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO sent_game_recipients
            (game_id, chat_id)
            VALUES (?, ?)
            """,
            (str(game_id), chat_id)
        )
