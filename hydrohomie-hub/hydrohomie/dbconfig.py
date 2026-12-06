def build_databases(env, data_dir):
    engine = env.get("DB_ENGINE", "sqlite").strip().lower()
    if engine == "postgres":
        return {"default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env["DB_NAME"],
            "USER": env["DB_USER"],
            "PASSWORD": env["DB_PASSWORD"],
            "HOST": env["DB_HOST"],
            "PORT": env.get("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"sslmode": env.get("DB_SSLMODE", "require")},
        }}
    if engine == "sqlite":
        return {"default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": data_dir / "db.sqlite3",
            "OPTIONS": {
                "timeout": 20,
                "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;",
            },
        }}
    raise RuntimeError("DB_ENGINE must be 'sqlite' or 'postgres'.")