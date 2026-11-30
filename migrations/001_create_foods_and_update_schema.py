#!/usr/bin/env python3
"""
Migration 001: Create foods table, add food_id to calorie_in_records,
and seed all 110 items from Indian_Food_macros.csv and general_foods.csv.
"""

import sys
import io
import sqlite3
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "calorie_tracker.db"
INDIAN_CSV = BASE_DIR / "data" / "Indian_Food_macros.csv"
GENERAL_CSV = BASE_DIR / "data" / "general_foods.csv"
CLASS_NAMES_CSV = BASE_DIR / "configs" / "class_names.csv"

def run_migration():
    print(f"Connecting to database: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 1. CREATE FOODS TABLE
    print("Creating 'foods' table if not exists...")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL DEFAULT 'indian_dish',
            class_name TEXT,
            serving_unit TEXT DEFAULT 'g',
            serving_weight_g REAL DEFAULT 100.0,
            calories_per_100g REAL NOT NULL,
            protein_per_100g REAL NOT NULL,
            carbs_per_100g REAL NOT NULL,
            fats_per_100g REAL NOT NULL,
            free_sugar_per_100g REAL DEFAULT 0.0,
            fibre_per_100g REAL DEFAULT 0.0,
            sodium_per_100g REAL DEFAULT 0.0,
            calcium_per_100g REAL DEFAULT 0.0,
            iron_per_100g REAL DEFAULT 0.0,
            vitamin_c_per_100g REAL DEFAULT 0.0,
            folate_per_100g REAL DEFAULT 0.0,
            is_custom INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_foods_name ON foods(name);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_foods_class_name ON foods(class_name);")

    # 2. ADD food_id COLUMN TO calorie_in_records IF NOT PRESENT
    print("Checking 'calorie_in_records' for 'food_id' column...")
    cols = [col["name"] for col in cursor.execute("PRAGMA table_info(calorie_in_records);").fetchall()]
    if "food_id" not in cols:
        print("Adding column 'food_id' to 'calorie_in_records'...")
        cursor.execute("ALTER TABLE calorie_in_records ADD COLUMN food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL;")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cal_in_food_id ON calorie_in_records(food_id);")
    else:
        print("Column 'food_id' already present.")

    # 3. LOAD MODEL CLASSES FOR EXACT MAPPING
    class_df = pd.read_csv(CLASS_NAMES_CSV)
    raw_classes = [str(x).strip().replace('"', '') for x in class_df[class_df.columns[0]].dropna()]
    class_map = {c.lower(): c for c in raw_classes}

    # 4. LOAD & SEED INDIAN FOODS (80 DISHES)
    with open(INDIAN_CSV, "r", encoding="utf-8-sig") as f:
        raw_indian = f.read().replace('"', '')
    indian_df = pd.read_csv(io.StringIO(raw_indian))
    indian_df.columns = indian_df.columns.str.strip()
    dish_col = [c for c in indian_df.columns if "dish" in c.lower()][0]

    indian_count = 0
    for _, row in indian_df.iterrows():
        dish_name = str(row[dish_col]).strip()
        matched_class = class_map.get(dish_name.lower())

        calories = float(row.get("Calories (kcal)", 0.0) or 0.0)
        carbs = float(row.get("Carbohydrates (g)", 0.0) or 0.0)
        protein = float(row.get("Protein (g)", 0.0) or 0.0)
        fats = float(row.get("Fats (g)", 0.0) or 0.0)
        free_sugar = float(row.get("Free Sugar (g)", 0.0) or 0.0)
        fibre = float(row.get("Fibre (g)", 0.0) or 0.0)
        sodium = float(row.get("Sodium (mg)", 0.0) or 0.0)
        calcium = float(row.get("Calcium (mg)", 0.0) or 0.0)
        iron = float(row.get("Iron (mg)", 0.0) or 0.0)
        vitamin_c = float(row.get("Vitamin C (mg)", 0.0) or 0.0)
        folate = float(row.get("Folate (µg)", 0.0) or 0.0)

        cursor.execute("""
            INSERT INTO foods (
                name, category, class_name, serving_unit, serving_weight_g,
                calories_per_100g, protein_per_100g, carbs_per_100g, fats_per_100g,
                free_sugar_per_100g, fibre_per_100g, sodium_per_100g, calcium_per_100g,
                iron_per_100g, vitamin_c_per_100g, folate_per_100g, is_custom
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                class_name = excluded.class_name,
                calories_per_100g = excluded.calories_per_100g,
                protein_per_100g = excluded.protein_per_100g,
                carbs_per_100g = excluded.carbs_per_100g,
                fats_per_100g = excluded.fats_per_100g
        """, (
            dish_name, "indian_dish", matched_class, "g", 100.0,
            calories, protein, carbs, fats,
            free_sugar, fibre, sodium, calcium,
            iron, vitamin_c, folate, 0
        ))
        indian_count += 1

    print(f"Seeded/Updated {indian_count} Indian food items.")

    # 5. LOAD & SEED GENERAL PRESET FOODS (30 DISHES)
    general_df = pd.read_csv(GENERAL_CSV)
    general_df.columns = general_df.columns.str.strip()
    gen_dish_col = [c for c in general_df.columns if "dish" in c.lower() or "food" in c.lower()][0]

    general_count = 0
    for _, row in general_df.iterrows():
        dish_name = str(row[gen_dish_col]).strip()

        # Check if already seeded under Indian foods
        existing = cursor.execute("SELECT id FROM foods WHERE LOWER(name) = LOWER(?)", (dish_name,)).fetchone()
        if existing:
            continue

        calories = float(row.get("Calories (kcal)", 0.0) or 0.0)
        carbs = float(row.get("Carbohydrates (g)", 0.0) or 0.0)
        protein = float(row.get("Protein (g)", 0.0) or 0.0)
        fats = float(row.get("Fats (g)", 0.0) or 0.0)
        free_sugar = float(row.get("Free Sugar (g)", 0.0) or 0.0)
        fibre = float(row.get("Fibre (g)", 0.0) or 0.0)
        sodium = float(row.get("Sodium (mg)", 0.0) or 0.0)
        calcium = float(row.get("Calcium (mg)", 0.0) or 0.0)
        iron = float(row.get("Iron (mg)", 0.0) or 0.0)
        vitamin_c = float(row.get("Vitamin C (mg)", 0.0) or 0.0)
        folate = float(row.get("Folate (µg)", 0.0) or 0.0)

        cursor.execute("""
            INSERT INTO foods (
                name, category, class_name, serving_unit, serving_weight_g,
                calories_per_100g, protein_per_100g, carbs_per_100g, fats_per_100g,
                free_sugar_per_100g, fibre_per_100g, sodium_per_100g, calcium_per_100g,
                iron_per_100g, vitamin_c_per_100g, folate_per_100g, is_custom
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                calories_per_100g = excluded.calories_per_100g,
                protein_per_100g = excluded.protein_per_100g,
                carbs_per_100g = excluded.carbs_per_100g,
                fats_per_100g = excluded.fats_per_100g
        """, (
            dish_name, "general_preset", None, "g", 100.0,
            calories, protein, carbs, fats,
            free_sugar, fibre, sodium, calcium,
            iron, vitamin_c, folate, 0
        ))
        general_count += 1

    print(f"Seeded/Updated {general_count} general preset food items.")

    # 6. BACKFILL food_id IN calorie_in_records
    print("Backfilling 'food_id' in calorie_in_records...")
    cursor.execute("""
        UPDATE calorie_in_records
        SET food_id = (
            SELECT id FROM foods
            WHERE LOWER(foods.name) = LOWER(calorie_in_records.dish_name)
            LIMIT 1
        )
        WHERE food_id IS NULL;
    """)
    matched_backfills = cursor.rowcount
    print(f"Backfilled {matched_backfills} calorie_in_records rows with food_id.")

    conn.commit()

    total_foods = cursor.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
    print(f"Migration completed successfully! Total foods in database: {total_foods}")
    conn.close()

if __name__ == "__main__":
    run_migration()
