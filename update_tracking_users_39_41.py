#!/usr/bin/env python3
"""
update_tracking_users_39_41.py
Safely updates daily tracking for User 39 (joe) and User 41 (joeslim)
from their last recorded dates up to today (2026-12-01).

Uses authentic food records from the database 'foods' table,
calculating calories and macros per serving weight.
Uses authentic activities with MET formulas for calories burned.
Records physiological body weights matching their goals:
- User 39: Weight Loss (gradual deficit, declining weight ~65.9kg -> ~64.6kg)
- User 41: Muscle Gain (gradual surplus, increasing weight ~55.0kg -> ~56.8kg)
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta
import random

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database import get_connection, add_calorie_in_record, add_calorie_out_record, add_weight_record
from services.nutrition_service import get_nutrition

def get_food_id_map(cursor):
    rows = cursor.execute("SELECT id, name FROM foods").fetchall()
    return {r["name"].lower(): r["id"] for r in rows}

# Meal options using authentic foods in the database
USER_39_MEALS = {
    "breakfast": [
        [("kuzhi_paniyaram", 140), ("dal_tadka", 120)],
        [("idli", 120), ("Sambar", 120)],
        [("ChapatiRoti", 90), ("dal_tadka", 130)],
        [("Dosa", 120), ("Sambar", 100)],
        [("poornalu", 100), ("lassi", 130)]
    ],
    "lunch": [
        [("ChapatiRoti", 100), ("palak_paneer", 180), ("dal_makhani", 120)],
        [("Rice, cooked", 150), ("Fish Curry", 150), ("Avial", 100)],
        [("biryani", 280), ("lassi", 140)],
        [("ChapatiRoti", 110), ("bhindi_masala", 130), ("dal_tadka", 130)],
        [("Rice, cooked", 140), ("Chicken Curry", 140), ("Thoran", 100)]
    ],
    "snack": [
        [("lassi", 200)],
        [("chikki", 45)],
        [("dharwad_pedha", 45)],
        [("sandesh", 60)],
        [("ras_malai", 80)]
    ],
    "dinner": [
        [("chicken_tikka", 180), ("ChapatiRoti", 80), ("dal_tadka", 100)],
        [("kadai_paneer", 160), ("ChapatiRoti", 100)],
        [("dal_makhani", 160), ("ChapatiRoti", 100), ("bhindi_masala", 100)],
        [("Fish Fry", 120), ("ChapatiRoti", 90), ("dal_tadka", 100)],
        [("palak_paneer", 170), ("ChapatiRoti", 90)]
    ]
}

USER_41_MEALS = {
    "breakfast": [
        [("Omelette", 140), ("Chapati", 100), ("lassi", 200)],
        [("Egg, boiled", 120), ("Dosa", 150), ("Sambar", 120)],
        [("Bhatura", 120), ("chana_masala", 180), ("lassi", 200)],
        [("Appam", 160), ("Egg Curry", 160), ("lassi", 180)]
    ],
    "lunch": [
        [("Chicken Biriyani", 350), ("Curd", 120), ("boondi", 60)],
        [("Ghee Rice", 250), ("Beef Fry", 160), ("Parippu Curry", 140)],
        [("Rice, cooked", 250), ("butter_chicken", 200), ("dal_makhani", 150)],
        [("ChapatiRoti", 150), ("chicken_tikka_masala", 200), ("dal_makhani", 150)]
    ],
    "snack": [
        [("Egg, boiled", 100), ("chikki", 60), ("lassi", 200)],
        [("sandesh", 80), ("lassi", 220)],
        [("mysore_pak", 70), ("lassi", 200)],
        [("aloo_tikki", 130), ("lassi", 180)]
    ],
    "dinner": [
        [("chicken_tikka_masala", 220), ("ChapatiRoti", 130), ("dal_makhani", 150)],
        [("Beef Curry", 200), ("Kerala Parotta", 180), ("dal_tadka", 120)],
        [("paneer_butter_masala", 220), ("ChapatiRoti", 140), ("dal_makhani", 140)],
        [("chicken_razala", 220), ("ChapatiRoti", 130), ("dal_tadka", 120)]
    ]
}

USER_39_WORKOUTS = [
    ("Strength training (weight lifting, free weights & machines)", 5.0, [45, 50, 60]),
    ("Walking, 3.5 mph, level, brisk pace", 3.8, [45, 50, 60]),
    ("Bicycling, leisure / moderate effort", 7.5, [40, 45]),
    ("Running, 6 mph (10 min/mile)", 9.8, [30, 35]),
    ("Skipping, 5.5-6.0 mph", 11.5, [15, 20])
]

USER_41_WORKOUTS = [
    ("Strength training (weight lifting, free weights & machines)", 5.0, [55, 60, 70]),
    ("Calisthenics (pushups, situps, pullups, vigorous)", 8.0, [35, 45]),
    ("Strength training (weight lifting, free weights & machines)", 5.0, [60, 65]),
    ("Football / Soccer, casual match", 7.0, [45, 60])
]

def update_user_tracking(user_id, start_date_str, end_date_str, start_weight, target_weight, meals_config, workout_config, seed=42):
    rng = random.Random(seed)
    conn = get_connection()
    cursor = conn.cursor()
    food_id_map = get_food_id_map(cursor)

    start_dt = datetime.strptime(start_date_str, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d")
    total_days = (end_dt - start_dt).days + 1

    print(f"\nUpdating User {user_id} from {start_date_str} to {end_date_str} ({total_days} days)...")

    # Linear weight trajectory with small natural day-to-day noise (+/- 0.15 kg)
    for day_i in range(total_days):
        current_dt = start_dt + timedelta(days=day_i)
        date_str = current_dt.strftime("%Y-%m-%d")

        # 1. Weight calculation
        progress = day_i / float(max(1, total_days - 1))
        base_weight = start_weight + progress * (target_weight - start_weight)
        noise = rng.uniform(-0.15, 0.15)
        day_weight = round(base_weight + noise, 2)

        # Check if weight record already exists for this date
        existing_w = cursor.execute("SELECT id FROM weight_records WHERE user_id = ? AND recorded_date = ?", (user_id, date_str)).fetchone()
        if not existing_w:
            cursor.execute("INSERT INTO weight_records (user_id, weight_kg, recorded_date) VALUES (?, ?, ?)",
                           (user_id, day_weight, date_str))

        # 2. Food records for the day (Breakfast, Lunch, Snack, Dinner)
        existing_foods = cursor.execute("SELECT id FROM calorie_in_records WHERE user_id = ? AND recorded_date = ?", (user_id, date_str)).fetchall()
        if not existing_foods:
            times = {
                "breakfast": "08:30:00",
                "lunch": "13:00:00",
                "snack": "17:15:00",
                "dinner": "20:30:00"
            }
            for m_type in ["breakfast", "lunch", "snack", "dinner"]:
                menu_choices = meals_config[m_type]
                chosen_items = rng.choice(menu_choices)
                rec_time = times[m_type]

                for dish_name, weight_g in chosen_items:
                    nut = get_nutrition(dish_name, weight_g)
                    if not nut:
                        continue
                    f_id = food_id_map.get(dish_name.lower())

                    cursor.execute("""
                        INSERT INTO calorie_in_records (
                            user_id, food_id, dish_name, quantity, meal_type,
                            calories, carbohydrates, protein, fats,
                            free_sugar, fibre, sodium, calcium, iron,
                            vitamin_c, folate, notes, recorded_date, recorded_time
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        user_id, f_id, dish_name, float(weight_g), m_type,
                        float(nut.get("Calories (kcal)", 0.0)),
                        float(nut.get("Carbohydrates (g)", 0.0)),
                        float(nut.get("Protein (g)", 0.0)),
                        float(nut.get("Fats (g)", 0.0)),
                        float(nut.get("Free Sugar (g)", 0.0)),
                        float(nut.get("Fibre (g)", 0.0)),
                        float(nut.get("Sodium (mg)", 0.0)),
                        float(nut.get("Calcium (mg)", 0.0)),
                        float(nut.get("Iron (mg)", 0.0)),
                        float(nut.get("Vitamin C (mg)", 0.0)),
                        float(nut.get("Folate (µg)", 0.0)),
                        "", date_str, rec_time
                    ))

        # 3. Workout records (6 out of 7 days, 1 rest day)
        existing_ex = cursor.execute("SELECT id FROM calorie_out_records WHERE user_id = ? AND recorded_date = ?", (user_id, date_str)).fetchall()
        if not existing_ex and (current_dt.weekday() != 6 or rng.random() > 0.5):
            act_name, met_val, dur_list = rng.choice(workout_config)
            duration = float(rng.choice(dur_list))
            cal_burned = round((met_val * 3.5 * day_weight / 200.0) * duration, 2)

            cursor.execute("""
                INSERT INTO calorie_out_records (
                    user_id, activity, met, weight_kg, duration_minutes,
                    calories_burned, recorded_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, act_name, met_val, day_weight, duration, cal_burned, date_str))

    conn.commit()
    conn.close()
    print(f"User {user_id} tracking updated through {end_date_str} successfully.")

def main():
    today_str = "2026-12-01"

    # User 39: Last date was 2026-10-19. Update from 2026-10-20 to 2026-12-01
    update_user_tracking(
        user_id=39,
        start_date_str="2026-10-20",
        end_date_str=today_str,
        start_weight=65.96,
        target_weight=64.60,
        meals_config=USER_39_MEALS,
        workout_config=USER_39_WORKOUTS,
        seed=101
    )

    # User 41: Last date was 2026-10-05. Update from 2026-10-06 to 2026-12-01
    update_user_tracking(
        user_id=41,
        start_date_str="2026-10-06",
        end_date_str=today_str,
        start_weight=55.00,
        target_weight=56.85,
        meals_config=USER_41_MEALS,
        workout_config=USER_41_WORKOUTS,
        seed=202
    )

if __name__ == "__main__":
    main()
