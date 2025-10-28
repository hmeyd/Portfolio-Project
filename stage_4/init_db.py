import sqlite3, os
from flask_bcrypt import Bcrypt
from flask import Flask

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "users.db")

schema = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  phone TEXT UNIQUE,
  password TEXT NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

app = Flask(__name__)
bcrypt = Bcrypt(app)

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.executescript(schema)

email = "test@example.com"
phone = "0612345678"
password_hash = bcrypt.generate_password_hash("Test1234!").decode("utf-8")
cur.execute("INSERT OR IGNORE INTO users(email, phone, password) VALUES(?, ?, ?)",
            (email, phone, password_hash))

conn.commit()
conn.close()
print(f"DB ok → {DB_PATH}")
