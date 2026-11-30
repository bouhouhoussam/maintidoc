import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://maintidoc:maintidoc@localhost:5433/maintidoc",
)


def connexion() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL)


if __name__ == "__main__":
    with connexion() as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        version = conn.execute("SELECT version()").fetchone()[0]
        ext = conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()[0]
        distance = conn.execute(
            "SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector"
        ).fetchone()[0]
    print(version)
    print("pgvector :", ext)
    print("Distance entre [1,2,3] et [1,2,4] :", distance)