#!/usr/bin/env python3
"""
test_suite.py
Automated Verification Suite for Calorie Tracker & LSTM Weight Prediction Engine.
Validates:
1. Food items can be retrieved from database
2. Food recognition predictions match the correct nutrition records
3. Calories are calculated correctly for different serving weights
4. New food logs update daily calorie totals
5. Exercise logging updates calories burned
6. Recent daily records are correctly included in LSTM input
7. The LSTM can train and generate a prediction using valid database data
8. Existing user history remains intact
"""

import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import sqlite3
import pandas as pd
from datetime import datetime
from database import (
    get_connection,
    get_food_by_name,
    get_food_by_class_name,
    get_all_foods_from_db,
    search_foods_db,
    add_calorie_in_record,
    get_calorie_in_total,
    delete_calorie_in_record,
    add_calorie_out_record,
    get_calorie_out_total,
    delete_calorie_out_record,
    get_user_history_daily
)
from services.nutrition_service import get_nutrition, get_nutrition_per_100g, search_foods
from services.calorie_burn_service import calculate_calories_burned
from services.weight_prediction_service import prepare_user_time_series, predict_weight_trajectory

def run_tests():
    passed = 0
    total = 8
    print("=" * 60)
    print("RUNNING COMPREHENSIVE VERIFICATION SUITE")
    print("=" * 60)

    # -------------------------------------------------------------
    # Test 1: Food items retrieval from database
    # -------------------------------------------------------------
    print("\n[TEST 1] Food items can be retrieved from the database...")
    all_foods = get_all_foods_from_db()
    biryani = get_food_by_name("biryani")
    search_res = search_foods_db("paneer")
    assert len(all_foods) >= 110, f"Expected >= 110 foods, found {len(all_foods)}"
    assert biryani is not None, "Failed to retrieve 'biryani' from DB"
    assert len(search_res) >= 2, f"Expected multiple paneer dishes, found {len(search_res)}"
    print(f"  --> PASSED: {len(all_foods)} food items in database, sample '{biryani['name']}' ({biryani['calories_per_100g']} kcal/100g)")
    passed += 1

    # -------------------------------------------------------------
    # Test 2: Food recognition predictions match nutrition records
    # -------------------------------------------------------------
    print("\n[TEST 2] Food recognition classes match correct nutrition records...")
    class_df = pd.read_csv("configs/class_names.csv")
    class_names = [str(x).strip().replace('"', '') for x in class_df[class_df.columns[0]].dropna()]
    matched_classes = 0
    for c in class_names:
        food = get_food_by_class_name(c)
        if food is not None:
            matched_classes += 1
    assert matched_classes == len(class_names), f"Expected {len(class_names)} matches, got {matched_classes}"
    print(f"  --> PASSED: All {matched_classes}/{len(class_names)} EfficientNetB0 classes map directly to database food records")
    passed += 1

    # -------------------------------------------------------------
    # Test 3: Calories calculated correctly for different serving weights
    # -------------------------------------------------------------
    print("\n[TEST 3] Calories calculated correctly for different serving weights...")
    nut_100 = get_nutrition("biryani", 100)
    nut_200 = get_nutrition("biryani", 200)
    nut_50 = get_nutrition("biryani", 50)
    assert nut_100 is not None and nut_200 is not None and nut_50 is not None
    cal_100 = nut_100["Calories (kcal)"]
    assert round(nut_200["Calories (kcal)"], 1) == round(cal_100 * 2.0, 1), "200g should be exactly 2x 100g calories"
    assert round(nut_50["Calories (kcal)"], 1) == round(cal_100 * 0.5, 1), "50g should be exactly 0.5x 100g calories"
    print(f"  --> PASSED: biryani 100g = {cal_100} kcal, 200g = {nut_200['Calories (kcal)']} kcal, 50g = {nut_50['Calories (kcal)']} kcal")
    passed += 1

    # -------------------------------------------------------------
    # Test 4: New food logs update daily calorie totals
    # -------------------------------------------------------------
    print("\n[TEST 4] New food logs update daily calorie totals...")
    test_user_id = 39
    test_date = "2099-01-01"  # isolated test date
    before_tot = get_calorie_in_total(test_user_id, test_date)["Calories (kcal)"]
    assert before_tot == 0.0

    test_nut = get_nutrition("dal_tadka", 150)
    rec_id = add_calorie_in_record(
        user_id=test_user_id,
        dish_name="dal_tadka",
        quantity=150,
        meal_type="lunch",
        nutrition=test_nut,
        recorded_date=test_date
    )
    after_tot = get_calorie_in_total(test_user_id, test_date)["Calories (kcal)"]
    assert after_tot == test_nut["Calories (kcal)"], f"Expected {test_nut['Calories (kcal)']}, got {after_tot}"
    
    # Clean up test row
    delete_calorie_in_record(test_user_id, rec_id)
    cleanup_tot = get_calorie_in_total(test_user_id, test_date)["Calories (kcal)"]
    assert cleanup_tot == 0.0
    print(f"  --> PASSED: add_calorie_in_record successfully updated daily total to {after_tot} kcal and cleanly deleted")
    passed += 1

    # -------------------------------------------------------------
    # Test 5: Exercise logging updates calories burned
    # -------------------------------------------------------------
    print("\n[TEST 5] Exercise logging updates calories burned...")
    before_burn = get_calorie_out_total(test_user_id, test_date)
    assert before_burn == 0.0
    
    calc_burn = calculate_calories_burned(weight_kg=65.0, duration_minutes=45, met=5.0)
    ex_id = add_calorie_out_record(
        user_id=test_user_id,
        activity="Strength training",
        met=5.0,
        weight_kg=65.0,
        duration_minutes=45,
        calories_burned=calc_burn,
        recorded_date=test_date
    )
    after_burn = get_calorie_out_total(test_user_id, test_date)
    assert after_burn == calc_burn, f"Expected {calc_burn}, got {after_burn}"
    
    # Clean up test row
    delete_calorie_out_record(test_user_id, ex_id)
    cleanup_burn = get_calorie_out_total(test_user_id, test_date)
    assert cleanup_burn == 0.0
    print(f"  --> PASSED: add_calorie_out_record successfully updated calories burned to {after_burn} kcal and cleanly deleted")
    passed += 1

    # -------------------------------------------------------------
    # Test 6: Recent daily records included in LSTM input
    # -------------------------------------------------------------
    print("\n[TEST 6] Recent daily records correctly included in LSTM input...")
    series_39 = prepare_user_time_series(39)
    series_41 = prepare_user_time_series(41)
    assert len(series_39) >= 200, f"User 39 series too short: {len(series_39)}"
    assert len(series_41) >= 70, f"User 41 series too short: {len(series_41)}"
    assert series_39[-1]["date"] == "2026-12-01", f"User 39 latest date should be 2026-12-01, got {series_39[-1]['date']}"
    assert series_41[-1]["date"] == "2026-12-01", f"User 41 latest date should be 2026-12-01, got {series_41[-1]['date']}"
    print(f"  --> PASSED: User 39 has {len(series_39)} consecutive days ending on {series_39[-1]['date']}")
    print(f"  --> PASSED: User 41 has {len(series_41)} consecutive days ending on {series_41[-1]['date']}")
    passed += 1

    # -------------------------------------------------------------
    # Test 7: LSTM trains and generates prediction using database data
    # -------------------------------------------------------------
    print("\n[TEST 7] LSTM trains and generates predictions using valid database data...")
    res_39 = predict_weight_trajectory(39, forecast_days=30)
    res_41 = predict_weight_trajectory(41, forecast_days=30)
    
    assert res_39["status"] == "success" and res_39["lstm_unlocked"] is True, f"User 39 LSTM failed: {res_39}"
    assert res_41["status"] == "success" and res_41["lstm_unlocked"] is True, f"User 41 LSTM failed: {res_41}"
    assert len(res_39["trajectory"]) == 30, "User 39 trajectory length should be 30"
    assert len(res_41["trajectory"]) == 30, "User 41 trajectory length should be 30"
    print(f"  --> PASSED: User 39 LSTM model trained & forecast 30 days ({res_39['model_name']})")
    print(f"       Validation MAE: {res_39['validation_metrics']['weight_mae']} kg, RMSE: {res_39['validation_metrics']['weight_rmse']} kg")
    print(f"  --> PASSED: User 41 LSTM model trained & forecast 30 days ({res_41['model_name']})")
    print(f"       Validation MAE: {res_41['validation_metrics']['weight_mae']} kg, RMSE: {res_41['validation_metrics']['weight_rmse']} kg")
    passed += 1

    # -------------------------------------------------------------
    # Test 8: Existing user history remains intact
    # -------------------------------------------------------------
    print("\n[TEST 8] Existing user history remains intact...")
    conn = get_connection()
    c = conn.cursor()
    all_users = [r["username"] for r in c.execute("SELECT username FROM users ORDER BY id").fetchall()]
    assert "joe" in all_users and "joefat" in all_users and "joeslim" in all_users and "gouri" in all_users and "joeveryslim" in all_users
    u40_count = c.execute("SELECT COUNT(*) FROM calorie_in_records WHERE user_id = 40").fetchone()[0]
    u42_count = c.execute("SELECT COUNT(*) FROM calorie_in_records WHERE user_id = 42").fetchone()[0]
    u43_count = c.execute("SELECT COUNT(*) FROM calorie_in_records WHERE user_id = 43").fetchone()[0]
    assert u40_count == 125, f"User 40 food records changed! Expected 125, got {u40_count}"
    assert u42_count == 5, f"User 42 food records changed! Expected 5, got {u42_count}"
    assert u43_count == 81, f"User 43 food records changed! Expected 81, got {u43_count}"
    conn.close()
    print(f"  --> PASSED: All 5 users and historical records for users 40, 42, and 43 completely preserved")
    passed += 1

    print("\n" + "=" * 60)
    print(f"ALL {passed}/{total} TESTS PASSED SUCCESSFULLY!")
    print("=" * 60)

if __name__ == "__main__":
    run_tests()
