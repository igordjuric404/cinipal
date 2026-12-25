"""Forget the judge button's cooldown, daily count and running incident: `python -m app.judge_reset`.

For test and demo setup, with the connector stopped (it would write its own copy back).
"""

from .store import DEFAULT_ORG_ID, PostgresStore, database_url_from_env, migrate, tasks

if __name__ == "__main__":
    url = database_url_from_env()
    migrate.apply_migrations(url)
    tasks.reset_judge_state(PostgresStore(url), DEFAULT_ORG_ID)
    print("judge state reset")
