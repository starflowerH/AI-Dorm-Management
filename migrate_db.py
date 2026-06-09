"""
Database migration script: Add missing columns to user_habits and governance_revisions tables.
"""
import mysql.connector

DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "app_user",
    "password": "app_password_2026",
    "database": "dormitory_autonomy_db",
}

# Columns to add to user_habits
NEW_COLUMNS_USER_HABITS = [
    ("expected_sleep_time", "VARCHAR(20) DEFAULT NULL"),
    ("expected_wake_time", "VARCHAR(20) DEFAULT NULL"),
    ("weekend_diff", "VARCHAR(50) DEFAULT NULL"),
    ("alarm_habit", "VARCHAR(50) DEFAULT NULL"),
    ("shower_freq", "VARCHAR(20) DEFAULT NULL"),
    ("clothes_wash", "VARCHAR(20) DEFAULT NULL"),
    ("trash_duty", "VARCHAR(20) DEFAULT NULL"),
    ("meal_regularity", "VARCHAR(20) DEFAULT NULL"),
    ("strong_food", "VARCHAR(20) DEFAULT NULL"),
    ("delivery_freq", "VARCHAR(20) DEFAULT NULL"),
    ("ac_habit", "VARCHAR(20) DEFAULT NULL"),
    ("night_light", "VARCHAR(20) DEFAULT NULL"),
    ("video_call_tolerance", "VARCHAR(20) DEFAULT NULL"),
    ("video_call_freq", "VARCHAR(20) DEFAULT NULL"),
    ("has_partner", "TINYINT(1) DEFAULT 0"),
    ("partner_call_freq", "VARCHAR(20) DEFAULT NULL"),
    ("exam_behavior", "VARCHAR(20) DEFAULT NULL"),
    ("remote_work", "TINYINT(1) DEFAULT 0"),
    ("room_time", "VARCHAR(20) DEFAULT NULL"),
    ("item_sharing", "VARCHAR(20) DEFAULT NULL"),
    ("borrow_tolerance", "VARCHAR(20) DEFAULT NULL"),
    ("eat_near_desk", "VARCHAR(20) DEFAULT NULL"),
    ("public_space", "VARCHAR(20) DEFAULT NULL"),
    ("conflict_resolution", "VARCHAR(20) DEFAULT NULL"),
    ("covenant_willingness", "TINYINT(1) DEFAULT 0"),
    ("duty_system", "VARCHAR(20) DEFAULT NULL"),
]

# Columns to add to governance_revisions
NEW_COLUMNS_GOVERNANCE_REVISIONS = [
    ("covenant_content", "TEXT DEFAULT NULL"),
]


def get_existing_columns(cursor, table_name):
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {row[0] for row in cursor.fetchall()}


def migrate():
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    # Migrate user_habits
    existing = get_existing_columns(cursor, "user_habits")
    added = 0
    for col_name, col_def in NEW_COLUMNS_USER_HABITS:
        if col_name not in existing:
            sql = f"ALTER TABLE user_habits ADD COLUMN {col_name} {col_def}"
            print(f"  Adding: {col_name} ...")
            cursor.execute(sql)
            added += 1
        else:
            print(f"  Already exists: {col_name}")
    print(f"\nuser_habits: {added} columns added.")

    # Migrate governance_revisions
    existing = get_existing_columns(cursor, "governance_revisions")
    added2 = 0
    for col_name, col_def in NEW_COLUMNS_GOVERNANCE_REVISIONS:
        if col_name not in existing:
            sql = f"ALTER TABLE governance_revisions ADD COLUMN {col_name} {col_def}"
            print(f"  Adding: {col_name} ...")
            cursor.execute(sql)
            added2 += 1
        else:
            print(f"  Already exists: {col_name}")
    print(f"\ngovernance_revisions: {added2} columns added.")

    conn.commit()
    cursor.close()
    conn.close()
    print("\nMigration complete!")


if __name__ == "__main__":
    migrate()
