from datetime import datetime

MAX_AGE_MIN = 60  # tables are loaded every 30 minutes


def age_minutes(table) -> int:
    # loaded_at is written by the loader as Vienna wall clock time
    loaded = datetime.strptime(table.properties["loaded_at"], "%Y-%m-%d %H:%M:%S")
    return int((datetime.now() - loaded).total_seconds() // 60)


def check(table):
    age = age_minutes(table)
    if age > MAX_AGE_MIN:
        alert(f"{table.name} is {age} minutes old, allowed {MAX_AGE_MIN}")
