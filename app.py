"""Desi Calorie Tracker - a simple calorie tracker for Pakistani meals.

Built with Streamlit. Uses a free Groq model for meal ideas and for
estimating the nutrition of custom foods. Data is saved in data.json.
"""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------- settings
DATA_FILE = Path(__file__).with_name("data.json")
DEFAULT_MODEL = "openai/gpt-oss-120b"  # free Groq model (can be changed in secrets)

MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]

ACTIVITY = {
    "Sedentary (little or no exercise)": 1.2,
    "Lightly active (exercise 1-3 days a week)": 1.375,
    "Moderately active (exercise 3-5 days a week)": 1.55,
    "Very active (hard exercise 6-7 days a week)": 1.725,
}

# Daily calorie change for each goal (kcal). -500 is about 0.5 kg a week.
GOALS = {
    "Maintain weight": 0,
    "Gradual loss (about 0.5 kg a week)": -500,
    "Gradual gain (about 0.25 kg a week)": 300,
}

# Never recommend less than this many calories a day.
MIN_KCAL = {"Male": 1500, "Female": 1200}

# Simple macro split: share of calories, and calories per gram.
MACRO_SPLIT = {"protein": (0.20, 4), "carbs": (0.50, 4), "fat": (0.30, 9)}

NUTRIENTS = ("grams", "kcal", "protein", "carbs", "fat")

# --------------------------------------------------------- food database
# (name, household portion, grams, kcal, protein g, carbs g, fat g)
# Values are typical estimates for one portion; home cooking varies.
_FOOD_ROWS = [
    ("Roti / chapati", "1 medium", 40, 110, 3.5, 21, 1.5),
    ("Roti with ghee", "1 medium", 45, 150, 3.5, 21, 5.5),
    ("Plain paratha", "1 medium", 80, 260, 5, 34, 11.5),
    ("Aloo paratha", "1 medium", 130, 320, 6.5, 44, 13),
    ("Naan", "1 medium", 90, 260, 8, 45, 5),
    ("Puri", "1 piece", 50, 170, 3, 20, 9),
    ("Bread slice", "1 slice", 30, 80, 2.5, 15, 1),
    ("Chawal (boiled rice)", "1 cup", 160, 200, 4.3, 45, 0.4),
    ("Chicken biryani", "1 plate", 300, 520, 22, 62, 20),
    ("Pulao", "1 plate", 250, 400, 12, 58, 13),
    ("Khichdi", "1 bowl", 250, 320, 11, 52, 7),
    ("Daal (masoor / moong)", "1 bowl", 200, 190, 10, 26, 5.5),
    ("Daal chana", "1 bowl", 200, 230, 11, 30, 7),
    ("Chana masala (chole)", "1 bowl", 200, 270, 11, 35, 10),
    ("Chicken salan", "1 bowl", 200, 330, 26, 8, 22),
    ("Chicken karahi", "1 serving", 200, 360, 28, 7, 25),
    ("Beef / mutton curry", "1 bowl", 200, 380, 24, 6, 29),
    ("Nihari", "1 bowl", 250, 450, 28, 8, 34),
    ("Haleem", "1 bowl", 250, 340, 20, 30, 15),
    ("Keema", "1 bowl", 150, 330, 20, 5, 25),
    ("Aloo gobi", "1 bowl", 150, 150, 3, 14, 9),
    ("Bhindi", "1 bowl", 150, 140, 3, 10, 10),
    ("Saag", "1 bowl", 150, 170, 6, 8, 13),
    ("Mixed vegetable sabzi", "1 bowl", 150, 130, 3, 12, 8),
    ("Seekh kabab", "1 piece", 60, 130, 9, 2, 9),
    ("Chapli kabab", "1 piece", 90, 230, 13, 6, 17),
    ("Shami kabab", "1 piece", 50, 110, 6, 7, 6),
    ("Chicken tikka", "2 pieces", 100, 170, 24, 3, 7),
    ("Fish fry", "1 piece", 120, 250, 20, 8, 15),
    ("Boiled egg", "1 egg", 50, 77, 6.3, 0.6, 5.3),
    ("Fried egg", "1 egg", 46, 90, 6, 0.4, 7),
    ("Omelette", "2 eggs", 120, 205, 13, 2, 16),
    ("Dahi (yogurt)", "1 katori", 100, 62, 3.5, 4.7, 3.3),
    ("Raita", "1 bowl", 100, 55, 3, 5, 2.5),
    ("Salad", "1 plate", 100, 26, 1, 5, 0.2),
    ("Chai (milk, with sugar)", "1 cup", 150, 66, 2, 9, 2.5),
    ("Chai (milk, no sugar)", "1 cup", 150, 38, 2, 3, 2),
    ("Sugar", "1 teaspoon", 4, 16, 0, 4, 0),
    ("Doodh (whole milk)", "1 glass", 250, 155, 8, 12, 8.5),
    ("Lassi (sweet)", "1 glass", 250, 215, 7, 35, 5),
    ("Lassi (salted)", "1 glass", 250, 110, 7, 9, 5),
    ("Soft drink", "1 can", 330, 140, 0, 35, 0),
    ("Samosa", "1 piece", 100, 260, 4.5, 28, 15),
    ("Pakora", "4 pieces", 60, 180, 4, 16, 11),
    ("Chana chaat", "1 bowl", 150, 210, 9, 30, 6),
    ("Fruit chaat", "1 bowl", 150, 135, 1.5, 32, 0.5),
    ("Banana", "1 medium", 120, 105, 1.3, 27, 0.4),
    ("Apple", "1 medium", 180, 95, 0.5, 25, 0.3),
    ("Mango", "1 medium", 200, 120, 1.6, 30, 0.8),
    ("Orange / malta", "1 medium", 130, 60, 1.2, 15, 0.2),
    ("Khajoor (dates)", "2 pieces", 20, 55, 0.4, 15, 0),
    ("Peanuts", "1 handful", 30, 175, 7.5, 5, 14),
    ("Almonds", "10 pieces", 12, 72, 2.5, 2.6, 6),
    ("Marie biscuit", "2 pieces", 16, 70, 1.2, 12, 2),
    ("Rusk", "1 piece", 12, 50, 1.5, 9, 1),
    ("Kheer", "1 bowl", 150, 230, 6, 36, 7),
    ("Suji halwa", "1 serving", 100, 280, 3, 40, 12),
    ("Gulab jamun", "1 piece", 40, 150, 2, 22, 6),
    ("Ghee", "1 teaspoon", 5, 45, 0, 0, 5),
]
_FIELDS = ("name", "portion", "grams", "kcal", "protein", "carbs", "fat")
FOODS = [dict(zip(_FIELDS, row)) for row in _FOOD_ROWS]

# Starting values for the "add custom food" form.
CF_DEFAULTS = {
    "cf_ai": "", "cf_name": "", "cf_portion": "", "cf_grams": 100.0,
    "cf_kcal": 0.0, "cf_protein": 0.0, "cf_carbs": 0.0, "cf_fat": 0.0,
    "cf_msg": "",
}


# ------------------------------------------------------------ small helpers
def today():
    """Today's date in Pakistan time (the cloud server runs on UTC)."""
    try:
        return datetime.now(ZoneInfo("Asia/Karachi")).date()
    except Exception:
        return date.today()


def get_secret(name, default=None):
    try:
        return st.secrets[name]
    except Exception:
        return os.environ.get(name, default)


# --------------------------------------------------------------- saving
def load_data():
    data = {}
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
    data.setdefault("profile", {})
    data.setdefault("custom_foods", [])
    data.setdefault("log", {})
    return data


def save_data():
    DATA_FILE.write_text(
        json.dumps(st.session_state.data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


# ------------------------------------------------------- target calculation
def safety_reason(profile):
    """Return a message if we must NOT give a calorie target, else None."""
    if profile["age"] < 18:
        return (
            "Calorie targets are not provided for people under 18, because "
            "growing bodies have different needs. Please speak with a doctor "
            "or a registered dietitian."
        )
    if profile.get("pregnant"):
        return (
            "Calorie targets are not provided during pregnancy or "
            "breastfeeding. Your needs are different right now, so please "
            "speak with your doctor or a registered dietitian."
        )
    return None


def calc_target(p):
    """Mifflin-St Jeor equation, activity factor, goal, and a safe minimum."""
    sex_term = 5 if p["sex"] == "Male" else -161
    bmr = 10 * p["weight"] + 6.25 * p["height_cm"] - 5 * p["age"] + sex_term
    factor = ACTIVITY[p["activity"]]
    maintenance = bmr * factor
    adjust = GOALS[p["goal"]]
    wanted = maintenance + adjust
    floor = MIN_KCAL[p["sex"]]
    return {
        "sex_term": sex_term, "bmr": bmr, "factor": factor,
        "maintenance": maintenance, "adjust": adjust, "wanted": wanted,
        "floor": floor, "raised": wanted < floor,
        "target": round(max(wanted, floor)),
    }


def show_calculation(p, c):
    sign = "+ 5" if p["sex"] == "Male" else "− 161"
    st.markdown(
        f"""
**Step 1 – Resting energy (BMR), Mifflin-St Jeor**  
`10 × {p['weight']:g} kg + 6.25 × {p['height_cm']:.0f} cm − 5 × {p['age']} {sign} = {c['bmr']:,.0f} kcal`

**Step 2 – Add your activity level**  
`{c['bmr']:,.0f} × {c['factor']} = {c['maintenance']:,.0f} kcal` (calories to maintain your weight)

**Step 3 – Apply your goal**  
`{c['maintenance']:,.0f} {'+' if c['adjust'] >= 0 else '−'} {abs(c['adjust'])} = {c['wanted']:,.0f} kcal`
"""
    )
    if c["raised"]:
        st.info(
            f"That is below the safe minimum of {c['floor']:,} kcal a day, "
            f"so your target is set to {c['floor']:,} kcal. A gentle pace is "
            "healthier and easier to keep up."
        )
    st.success(f"Your daily target: **{c['target']:,} kcal**")


def get_target():
    """Return the saved target dict, or None if there is none / not allowed."""
    p = st.session_state.data["profile"]
    if not p or safety_reason(p):
        return None
    return calc_target(p)


# ------------------------------------------------------------- food helpers
def all_foods():
    return st.session_state.data["custom_foods"] + FOODS  # custom foods first


def food_label(f):
    star = " ⭐" if f.get("custom") else ""
    return f"{f['name']} ({f['portion']}){star}"


def day_entries(d):
    return st.session_state.data["log"].get(d.isoformat(), [])


def nutrition(entry):
    """Nutrition of one log entry = food per portion x number of portions."""
    return {k: entry["food"][k] * entry["servings"] for k in NUTRIENTS}


def sum_entries(entries):
    total = dict.fromkeys(NUTRIENTS, 0.0)
    for e in entries:
        for k, v in nutrition(e).items():
            total[k] += v
    return total


# ---------------------------------------------------------------- Groq (AI)
def ask_groq(system, user):
    key = get_secret("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set")
    from groq import Groq

    client = Groq(api_key=key)
    reply = client.chat.completions.create(
        model=get_secret("GROQ_MODEL", DEFAULT_MODEL),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.4,
        max_completion_tokens=1500,
    )
    return reply.choices[0].message.content.strip()


MEAL_IDEAS_SYSTEM = (
    "You are a kind, practical nutrition helper for adults in Pakistan. "
    "Suggest simple home-style Pakistani meals or snacks. Use household "
    "portions (roti, katori, cup). Be warm and encouraging, never shame or "
    "scold, and never suggest eating less than the person needs. You are not "
    "a doctor."
)

ESTIMATE_SYSTEM = (
    "You estimate nutrition for Pakistani and South Asian foods. Reply with "
    "ONLY a JSON object, no other text, in this form: "
    '{"name": "...", "portion": "...", "grams": 0, "calories": 0, '
    '"protein": 0, "carbs": 0, "fat": 0} '
    "for the single portion described. Protein, carbs and fat are in grams."
)


# -------------------------------------------------------------- Dashboard tab
def dashboard_tab():
    target = get_target()
    entries = day_entries(today())
    eaten = sum_entries(entries)

    st.subheader("Today")
    if target:
        goal = target["target"]
        remaining = goal - eaten["kcal"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Eaten", f"{eaten['kcal']:,.0f}")
        c2.metric("Target", f"{goal:,}")
        c3.metric("Remaining", f"{max(remaining, 0):,.0f}")
        st.progress(min(eaten["kcal"] / goal, 1.0))
        if remaining >= 0:
            st.caption(f"You have about {remaining:,.0f} kcal left today. 🌿")
        else:
            st.caption(
                f"You are about {-remaining:,.0f} kcal above today's target. "
                "That's okay. One day does not undo your progress. 💚"
            )
    else:
        st.metric("Eaten today (kcal)", f"{eaten['kcal']:,.0f}")
        st.info(
            "Set up your profile in the **Profile** tab to see a daily "
            "target. (No target is shown for under 18s, or during pregnancy "
            "or breastfeeding.)"
        )

    st.subheader("Macros")
    for col, (key, label) in zip(
        st.columns(3),
        [("protein", "Protein"), ("carbs", "Carbs"), ("fat", "Fat")],
    ):
        col.metric(label, f"{eaten[key]:.0f} g")
        if target:
            share, per_gram = MACRO_SPLIT[key]
            goal_g = target["target"] * share / per_gram
            col.progress(min(eaten[key] / goal_g, 1.0))
            col.caption(f"Goal about {goal_g:.0f} g")
    if target:
        st.caption("Macro goals use a simple split: 20% protein, 50% carbs, 30% fat.")

    st.subheader("Last 7 days")
    days = [today() - timedelta(days=i) for i in range(6, -1, -1)]
    kcals = [sum_entries(day_entries(d))["kcal"] for d in days]
    st.bar_chart(pd.DataFrame({"Calories": kcals}, index=pd.to_datetime(days)))
    logged = [k for k in kcals if k > 0]
    if logged:
        st.caption(f"Average on days you logged: {sum(logged) / len(logged):,.0f} kcal")

    if target and goal - eaten["kcal"] > 100:
        st.subheader("Meal ideas")
        if st.button("✨ Suggest meals for what's left"):
            left = goal - eaten["kcal"]
            question = (
                f"I have about {left:.0f} kcal left today and have eaten "
                f"{eaten['protein']:.0f} g protein so far. Suggest 3 simple "
                "Pakistani meal or snack ideas with approximate calories. "
                "Keep it under 150 words."
            )
            try:
                with st.spinner("Thinking..."):
                    st.markdown(ask_groq(MEAL_IDEAS_SYSTEM, question))
            except Exception as ex:
                st.warning(f"AI ideas are not available right now ({ex}).")


# --------------------------------------------------------------- Food log tab
def entry_row(e, entries):
    n = nutrition(e)
    with st.expander(f"{e['food']['name']} × {e['servings']:g} — {n['kcal']:.0f} kcal"):
        st.caption(
            f"{e['food']['portion']} each · {n['grams']:.0f} g · "
            f"P {n['protein']:.0f} g · C {n['carbs']:.0f} g · F {n['fat']:.0f} g"
        )
        a, b = st.columns(2)
        new_meal = a.selectbox(
            "Meal", MEALS, index=MEALS.index(e["meal"]), key=f"m_{e['id']}"
        )
        new_servings = b.number_input(
            "Portions", 0.25, 20.0, float(e["servings"]), step=0.25,
            key=f"s_{e['id']}",
        )
        if st.button("Save changes", key=f"save_{e['id']}", type="primary"):
            e["meal"], e["servings"] = new_meal, new_servings
            save_data()
            st.rerun()
        if st.button("Delete", key=f"del_{e['id']}"):
            entries.remove(e)
            save_data()
            st.rerun()


def log_tab():
    st.subheader("Add food")
    day = st.date_input("Day", today(), max_value=today())

    foods = all_foods()
    index = st.selectbox(
        "Food (type to search)", range(len(foods)),
        format_func=lambda i: food_label(foods[i]),
    )
    meal = st.radio("Meal", MEALS, horizontal=True)
    servings = st.number_input("Number of portions", 0.25, 20.0, 1.0, step=0.25)

    food = foods[index]
    st.caption(
        f"{food['grams'] * servings:.0f} g · {food['kcal'] * servings:.0f} kcal · "
        f"P {food['protein'] * servings:.0f} g · C {food['carbs'] * servings:.0f} g · "
        f"F {food['fat'] * servings:.0f} g"
    )
    if st.button("➕ Add to my log", type="primary"):
        entry = {
            "id": uuid.uuid4().hex[:8],
            "meal": meal,
            "servings": servings,
            "food": {k: food[k] for k in _FIELDS},
        }
        st.session_state.data["log"].setdefault(day.isoformat(), []).append(entry)
        save_data()
        st.toast(f"Added {food['name']}")

    st.divider()
    st.subheader(day.strftime("%A, %d %B"))
    entries = day_entries(day)
    for m in MEALS:
        items = [e for e in entries if e["meal"] == m]
        total = sum(nutrition(e)["kcal"] for e in items)
        st.markdown(f"#### {m} · {total:.0f} kcal")
        if not items:
            st.caption("Nothing logged yet.")
        for e in items:
            entry_row(e, entries)


# ------------------------------------------------------------ Custom foods tab
def add_custom_food():
    s = st.session_state
    name = s.cf_name.strip()
    if not name or s.cf_kcal <= 0:
        s.cf_msg = "Please enter a name and the calories."
        return
    s.data["custom_foods"].append({
        "name": name,
        "portion": s.cf_portion.strip() or "1 portion",
        "grams": s.cf_grams, "kcal": s.cf_kcal, "protein": s.cf_protein,
        "carbs": s.cf_carbs, "fat": s.cf_fat, "custom": True,
    })
    save_data()
    for key, value in CF_DEFAULTS.items():
        s[key] = value
    s.cf_msg = f"Saved “{name}”. You can now find it in the Food log."


def ai_estimate():
    s = st.session_state
    text = s.cf_ai.strip()
    if not text:
        s.cf_msg = "Describe the food first, for example “1 plate chicken pulao”."
        return
    try:
        reply = ask_groq(ESTIMATE_SYSTEM, f"Food: {text}")
        d = json.loads(re.search(r"\{.*\}", reply, re.S).group())
        s.cf_name = s.cf_name or str(d["name"])
        s.cf_portion = str(d["portion"])
        s.cf_grams = max(float(d["grams"]), 1.0)
        s.cf_kcal = max(float(d["calories"]), 0.0)
        s.cf_protein = max(float(d["protein"]), 0.0)
        s.cf_carbs = max(float(d["carbs"]), 0.0)
        s.cf_fat = max(float(d["fat"]), 0.0)
        s.cf_msg = "AI estimate filled in below. Please check the numbers before saving."
    except Exception as ex:
        s.cf_msg = f"Could not get an AI estimate ({ex}). You can type the numbers yourself."


def custom_tab():
    st.subheader("Add your own food")
    st.text_input("Describe it and let AI estimate (optional)", key="cf_ai",
                  placeholder="e.g. 1 plate chicken pulao")
    st.button("✨ Estimate with AI", on_click=ai_estimate)

    st.text_input("Food name", key="cf_name")
    st.text_input("Portion (e.g. 1 katori, 1 piece)", key="cf_portion")
    st.number_input("Grams in one portion", min_value=1.0, step=5.0, key="cf_grams")
    st.number_input("Calories (kcal)", min_value=0.0, step=5.0, key="cf_kcal")
    a, b, c = st.columns(3)
    a.number_input("Protein (g)", min_value=0.0, step=0.5, key="cf_protein")
    b.number_input("Carbs (g)", min_value=0.0, step=0.5, key="cf_carbs")
    c.number_input("Fat (g)", min_value=0.0, step=0.5, key="cf_fat")
    st.button("💾 Save food", type="primary", on_click=add_custom_food)
    if st.session_state.cf_msg:
        st.info(st.session_state.cf_msg)

    customs = st.session_state.data["custom_foods"]
    if customs:
        st.divider()
        st.subheader("My foods")
        for i, f in enumerate(customs):
            left, right = st.columns([3, 1])
            left.write(f"**{f['name']}** ({f['portion']}) · {f['kcal']:.0f} kcal")
            if right.button("Delete", key=f"delfood_{i}"):
                customs.pop(i)
                save_data()
                st.rerun()


# ---------------------------------------------------------------- Profile tab
def profile_tab():
    p = st.session_state.data["profile"]
    st.subheader("About you")

    age = st.number_input("Age (years)", 10, 100, int(p.get("age", 30)))
    sexes = ["Female", "Male"]
    sex = st.radio("Sex (used in the equation)", sexes,
                   index=sexes.index(p.get("sex", "Female")), horizontal=True)
    pregnant = False
    if sex == "Female":
        pregnant = st.checkbox("I am pregnant or breastfeeding",
                               value=p.get("pregnant", False))

    saved_cm = float(p.get("height_cm", 165.0))
    unit = st.radio("Height unit", ["cm", "ft / in"], horizontal=True)
    if unit == "cm":
        height_cm = st.number_input("Height (cm)", 100.0, 230.0, saved_cm, step=1.0)
    else:
        total_in = saved_cm / 2.54
        a, b = st.columns(2)
        feet = a.number_input("Feet", 3, 7, int(total_in // 12))
        inches = b.number_input("Inches", 0.0, 11.9,
                                min(round(total_in % 12, 1), 11.9), step=0.5)
        height_cm = (feet * 12 + inches) * 2.54

    weight = st.number_input("Weight (kg)", 30.0, 250.0,
                             float(p.get("weight", 65.0)), step=0.5)
    activities = list(ACTIVITY)
    activity = st.selectbox(
        "Activity level", activities,
        index=activities.index(p.get("activity", activities[0])),
    )
    goals = list(GOALS)
    goal = st.selectbox(
        "Goal", goals, index=goals.index(p.get("goal", goals[0])),
    )

    now = {"age": age, "sex": sex, "pregnant": pregnant, "height_cm": height_cm,
           "weight": weight, "activity": activity, "goal": goal}

    if st.button("💾 Save profile", type="primary"):
        st.session_state.data["profile"] = now
        save_data()
        st.toast("Profile saved")

    st.divider()
    reason = safety_reason(now)
    if reason:
        st.warning(reason)
    else:
        st.subheader("How your target is calculated")
        show_calculation(now, calc_target(now))


# ---------------------------------------------------------------- Backup tab
def backup_tab():
    st.subheader("Backup and restore")
    st.caption(
        "Your data is saved in a file called data.json next to the app. On "
        "Streamlit Cloud this file can be reset when the app restarts, so "
        "please download a backup now and then."
    )
    st.download_button(
        "⬇️ Download my data",
        json.dumps(st.session_state.data, indent=2, ensure_ascii=False),
        file_name="calorie_tracker_backup.json",
        mime="application/json",
    )
    upload = st.file_uploader("Restore from a backup file", type="json")
    if upload and st.button("Restore this backup", type="primary"):
        try:
            new = json.load(upload)
            if not isinstance(new, dict):
                raise ValueError("not a backup")
            new.setdefault("profile", {})
            new.setdefault("custom_foods", [])
            new.setdefault("log", {})
            st.session_state.data = new
            save_data()
            st.success("Backup restored.")
        except Exception:
            st.error("That file does not look like a valid backup.")


# ------------------------------------------------------------------ the page
st.set_page_config(page_title="Desi Calorie Tracker", page_icon="🥘", layout="centered")

st.markdown(
    """
<style>
.block-container {max-width: 760px; padding-top: 2rem;}
.stButton > button, .stDownloadButton > button {
    width: 100%; min-height: 3.2rem; font-size: 1.1rem;
    font-weight: 600; border-radius: 14px;
}
button[kind="primary"], button[data-testid="stBaseButton-primary"] {
    background: #2E9E6B; border: 1px solid #2E9E6B; color: #fff;
}
button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {
    background: #25865A; border-color: #25865A; color: #fff;
}
[data-testid="stMetric"] {
    background: rgba(128, 128, 128, 0.12);
    border-radius: 16px; padding: 0.8rem 1rem;
}
.stTabs [data-baseweb="tab"] {font-size: 1.05rem; padding: 0.6rem 0.9rem;}
</style>
""",
    unsafe_allow_html=True,
)

if "data" not in st.session_state:
    st.session_state.data = load_data()
for _key, _value in CF_DEFAULTS.items():
    st.session_state.setdefault(_key, _value)

st.title("🥘 Desi Calorie Tracker")
st.caption("Track roti, daal, chawal and more in household portions.")

tabs = st.tabs(["📊 Dashboard", "🍽️ Food log", "➕ My foods", "👤 Profile", "💾 Backup"])
with tabs[0]:
    dashboard_tab()
with tabs[1]:
    log_tab()
with tabs[2]:
    custom_tab()
with tabs[3]:
    profile_tab()
with tabs[4]:
    backup_tab()

st.divider()
st.caption(
    "Calorie and nutrient values are estimates, not medical advice. For "
    "health conditions, pregnancy, or if you are under 18, please speak with "
    "a doctor or registered dietitian."
)
