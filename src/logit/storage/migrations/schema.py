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
    (
        """CREATE TABLE snapshots (
            source TEXT NOT NULL,
            scope TEXT NOT NULL,
            day TEXT NOT NULL,
            synced INTEGER NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY(source, scope, day)
        )""",
    ),
    (
        "ALTER TABLE entries ADD COLUMN closed_at TEXT",
        "CREATE INDEX entries_closed ON entries(closed_at)",
    ),
)
