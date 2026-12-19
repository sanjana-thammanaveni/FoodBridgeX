
from flask import Flask, render_template, request, redirect
import sqlite3
from datetime import datetime, timedelta

app = Flask(__name__)

DATABASE = "foodbridge.db"


# DATABASE CONNECTION
def get_db():
    return sqlite3.connect(DATABASE)


# CREATE DATABASE
def create_database():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS donations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_name TEXT,
            quantity INTEGER,
            location TEXT,
            deadline TEXT,
            status TEXT DEFAULT 'Pending'
        )
    """)

    columns = [
        row[1] for row in
        conn.execute("PRAGMA table_info(donations)").fetchall()
    ]

    if "status" not in columns:
        conn.execute("""
            ALTER TABLE donations
            ADD COLUMN status TEXT DEFAULT 'Pending'
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS ngos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            location TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            contact TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


create_database()


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


# DONATE FOOD
@app.route("/donate", methods=["GET", "POST"])
def donate():

    if request.method == "POST":
        food_name = request.form["food_name"]
        quantity = request.form["quantity"]
        location = request.form["location"]
        deadline = request.form["deadline"]

        conn = get_db()

        conn.execute("""
            INSERT INTO donations
            (food_name, quantity, location, deadline)
            VALUES (?, ?, ?, ?)
        """, (food_name, quantity, location, deadline))

        conn.commit()
        conn.close()

        return redirect("/dashboard")

    return render_template("donate.html")


# DASHBOARD
@app.route("/dashboard")
def dashboard():

    search = request.args.get("search", "")
    location_filter = request.args.get("location", "")
    status_filter = request.args.get("status", "")

    conn = get_db()

    total_donations = conn.execute(
        "SELECT COUNT(*) FROM donations"
    ).fetchone()[0]

    total_meals = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM donations"
    ).fetchone()[0]

    pending_donations = conn.execute(
        "SELECT COUNT(*) FROM donations WHERE status='Pending'"
    ).fetchone()[0]

    completed_donations = conn.execute(
        "SELECT COUNT(*) FROM donations WHERE status='Completed'"
    ).fetchone()[0]

    query = "SELECT * FROM donations WHERE 1=1"
    params = []

    if search:
        query += " AND food_name LIKE ?"
        params.append("%" + search + "%")

    if location_filter:
        query += " AND location LIKE ?"
        params.append("%" + location_filter + "%")

    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)

    query += " ORDER BY id DESC"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    donations = []
    now = datetime.now()

    for donation in rows:
        deadline = donation[4]
        status = donation[5]
        alert = "Active"

        if status != "Completed":
            try:
                expiry_time = datetime.fromisoformat(deadline)

                if expiry_time < now:
                    alert = "Expired"
                elif expiry_time <= now + timedelta(hours=24):
                    alert = "Expiring Soon"

            except (ValueError, TypeError):
                alert = "Check Deadline"

        donations.append((donation, alert))

    return render_template(
        "dashboard.html",
        donations=donations,
        total_donations=total_donations,
        total_meals=total_meals,
        pending_donations=pending_donations,
        completed_donations=completed_donations,
        search=search,
        location_filter=location_filter,
        status_filter=status_filter
    )


# EDIT DONATION
@app.route("/edit/<int:donation_id>", methods=["GET", "POST"])
def edit_donation(donation_id):

    conn = get_db()

    if request.method == "POST":
        food_name = request.form["food_name"]
        quantity = request.form["quantity"]
        location = request.form["location"]
        deadline = request.form["deadline"]

        conn.execute("""
            UPDATE donations
            SET food_name=?, quantity=?, location=?, deadline=?
            WHERE id=?
        """, (food_name, quantity, location, deadline, donation_id))

        conn.commit()
        conn.close()

        return redirect("/dashboard")

    donation = conn.execute(
        "SELECT * FROM donations WHERE id=?",
        (donation_id,)
    ).fetchone()

    conn.close()

    if donation is None:
        return "Donation not found", 404

    return render_template("edit.html", donation=donation)


# DELETE DONATION
@app.route("/delete/<int:donation_id>", methods=["POST"])
def delete_donation(donation_id):

    conn = get_db()

    conn.execute(
        "DELETE FROM donations WHERE id=?",
        (donation_id,)
    )

    conn.commit()
    conn.close()

    return redirect("/dashboard")


# UPDATE DONATION STATUS
@app.route("/update_status/<int:donation_id>", methods=["POST"])
def update_status(donation_id):

    status = request.form["status"]

    if status not in ["Pending", "Accepted", "Completed"]:
        return "Invalid status", 400

    conn = get_db()

    conn.execute(
        "UPDATE donations SET status=? WHERE id=?",
        (status, donation_id)
    )

    conn.commit()
    conn.close()

    return redirect("/dashboard")


# NGO REGISTRATION
@app.route("/ngo_register", methods=["GET", "POST"])
def ngo_register():

    if request.method == "POST":

        name = request.form["name"].strip()
        location = request.form["location"].strip()
        capacity = request.form["capacity"]
        contact = request.form["contact"].strip()

        if not name or not location or not capacity or not contact:
            return render_template(
                "ngo_register.html",
                message="Please fill all the fields.",
                success=False
            )

        try:
            capacity = int(capacity)

            if capacity <= 0:
                raise ValueError

        except ValueError:
            return render_template(
                "ngo_register.html",
                message="Enter a valid food capacity.",
                success=False
            )

        conn = get_db()

        conn.execute("""
            INSERT INTO ngos (name, location, capacity, contact)
            VALUES (?, ?, ?, ?)
        """, (name, location, capacity, contact))

        conn.commit()
        conn.close()

        return render_template(
            "ngo_register.html",
            message="NGO registered successfully!",
            success=True
        )

    return render_template("ngo_register.html")


# NGO DIRECTORY
@app.route("/ngos")
def ngo_directory():

    conn = get_db()

    ngos = conn.execute(
        "SELECT * FROM ngos ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template("ngos.html", ngos=ngos)


# SMART NGO MATCHING
@app.route("/match/<int:donation_id>")
def match_ngo(donation_id):

    conn = get_db()

    donation = conn.execute(
        "SELECT * FROM donations WHERE id=?",
        (donation_id,)
    ).fetchone()

    if donation is None:
        conn.close()
        return "Donation not found", 404

    registered_ngos = conn.execute(
        "SELECT * FROM ngos"
    ).fetchall()

    conn.close()

    if registered_ngos:
        ngos = [
            {
                "name": ngo[1],
                "location": ngo[2],
                "capacity": ngo[3],
                "contact": ngo[4]
            }
            for ngo in registered_ngos
        ]
    else:
        ngos = [
            {
                "name": "Helping Hands NGO",
                "location": "Hyderabad",
                "capacity": 100,
                "contact": "9876543210"
            },
            {
                "name": "Food For All",
                "location": "Secunderabad",
                "capacity": 50,
                "contact": "9876543211"
            },
            {
                "name": "Hope Foundation",
                "location": "Hyderabad",
                "capacity": 30,
                "contact": "9876543212"
            }
        ]

    food_quantity = donation[2]
    food_location = donation[3].strip().lower()

    matched_ngos = [
        ngo for ngo in ngos
        if ngo["capacity"] >= food_quantity
    ]

    matched_ngos.sort(
        key=lambda ngo:
        ngo["location"].strip().lower() != food_location
    )

    return render_template(
        "match.html",
        donation=donation,
        ngos=matched_ngos
    )


# RUN APPLICATION
if __name__ == "__main__":
    app.run(debug=True)
