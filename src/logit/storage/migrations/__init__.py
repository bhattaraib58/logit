MIGRATIONS = (
    (
        """CREATE TABLE entries (
            id TEXT PRIMARY KEY,
            at TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL
        )""",
        "CREATE INDEX entries_at ON entries(at)",
        "CREATE TABLE associations (identity TEXT PRIMARY KEY, target TEXT NOT NULL)",
    ),
)
