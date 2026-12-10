import csv
import io
import os
import re
import math
from datetime import datetime
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    make_response
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from expense_operations import (
    add_expense as create_expense,
    get_all_expenses,
    get_expense_by_id,
    update_expense,
    delete_expense as remove_expense,
    get_monthly_expense_report,
    get_category_expense_report
)

from database import get_connection


# =====================================
# 1. FLASK APPLICATION CONFIGURATION
# =====================================

app = Flask(__name__)

secret_key = os.environ.get("SECRET_KEY")

if not secret_key:
    raise RuntimeError(
        "SECRET_KEY environment variable is missing. "
        "Set SECRET_KEY before starting the application."
    )

app.secret_key = secret_key

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get("COOKIE_SECURE", "false").lower() == "true"
    )
)


# Prevent private pages from being served from browser cache.
@app.after_request
def prevent_page_caching(response):
    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, private"
    )
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# =====================================
# 2. APPLICATION CONSTANTS
# =====================================

ALLOWED_CATEGORIES = {
    "Food",
    "Travel",
    "Shopping",
    "Bills",
    "Entertainment",
    "Other"
}


# =====================================
# 3. LOGIN REQUIRED DECORATOR
# =====================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login to access your account.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper



# =====================================
# 4. REGISTRATION
# =====================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if "user_id" in session:
        return redirect(url_for("home"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or len(name) > 100:
            flash("Please enter a valid full name.", "error")
            return redirect(url_for("register"))

        if (
            not email
            or len(email) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        ):
            flash("Please enter a valid email address.", "error")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("register"))

        password_hash = generate_password_hash(password)

        connection = get_connection()

        try:
            connection.execute(
                """
                INSERT INTO users (username, email, password_hash)
                VALUES (?, ?, ?)
                """,
                (name, email, password_hash)
            )

            connection.commit()

            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))
            

        except Exception as error:

            if "UNIQUE constraint failed" in str(error):
                flash("An account with this email already exists.", "error")
            else:
                app.logger.exception("Registration failed")
                flash("Unable to register. Please try again.", "error")

            return redirect(url_for("register"))

        finally:
            connection.close()

    return render_template("register.html")


# =====================================
# 5. LOGIN
# =====================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if "user_id" in session:
        return redirect(url_for("home"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter your email and password.", "error")
            return redirect(url_for("login"))

        connection = get_connection()

        try:
            user = connection.execute(
                """
                SELECT id, username, email, password_hash
                FROM users
                WHERE email = ?
                """,
                (email,)
            ).fetchone()

        finally:
            connection.close()

        if user and check_password_hash(
            user["password_hash"], password
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["user_name"] = user["username"]

            flash(
                f"Welcome back, {user['username']}!",
                "success"
            )

            return redirect(url_for("home"))

        flash("Invalid email address or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


# =====================================
# 6. LOGOUT
# =====================================

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    session.clear()

    flash("You have been logged out successfully.", "success")

    return redirect(url_for("login"))

# =====================================
# 7. HOME / DASHBOARD
# =====================================

@app.route("/")
@login_required
def home():

    user_id = session["user_id"]

    # Get only the logged-in user's expenses.
    expenses = get_all_expenses(user_id)

    # Calculate total expenses.
    total_expenses = sum(
        float(expense["amount"])
        for expense in expenses
    )

    # Calculate current month expenses.
    current_month = datetime.now().strftime("%Y-%m")

    monthly_expenses = [
        expense for expense in expenses
        if str(expense["expense_date"]).startswith(current_month)
    ]

    this_month_expenses = sum(
        float(expense["amount"])
        for expense in monthly_expenses
    )

    # Calculate total transactions.
    total_transactions = len(expenses)

    # Calculate category-wise expenses.
    category_totals = {}

    for expense in expenses:
        category = expense["category"]
        amount = float(expense["amount"])

        category_totals[category] = (
            category_totals.get(category, 0) + amount
        )

    # Find highest spending category.
    if category_totals:
        top_category = max(
            category_totals,
            key=category_totals.get
        )
    else:
        top_category = "N/A"

    return render_template(
        "dashboard.html",
        expenses=expenses,
        total_expenses=total_expenses,
        this_month_expenses=this_month_expenses,
        total_transactions=total_transactions,
        top_category=top_category
    )
# =====================================
# 8. ADD EXPENSE
# =====================================

@app.route("/add-expense", methods=["GET", "POST"])
@login_required
def add_expense():

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        place = request.form.get("place", "").strip()
        amount_text = request.form.get("amount", "").strip()
        category = request.form.get("category", "").strip()
        expense_date = request.form.get("date", "").strip()

        if not title:
            flash("Expense title cannot be empty.", "error")
            return redirect(url_for("add_expense"))

        if len(title) > 100:
            flash(
                "Expense title cannot exceed 100 characters.",
                "error"
            )
            return redirect(url_for("add_expense"))

        if len(place) > 100:
            flash("Place cannot exceed 100 characters.", "error")
            return redirect(url_for("add_expense"))

        try:
            amount = float(amount_text)

            if not math.isfinite(amount) or amount < 0.01:
                raise ValueError

        except (ValueError, TypeError):
            flash(
                "Please enter a valid amount of at least 0.01.",
                "error"
            )
            return redirect(url_for("add_expense"))

        if category not in ALLOWED_CATEGORIES:
            flash(
                "Please select a valid expense category.",
                "error"
            )
            return redirect(url_for("add_expense"))

        try:
            datetime.strptime(expense_date, "%Y-%m-%d")

        except ValueError:
            flash("Please enter a valid expense date.", "error")
            return redirect(url_for("add_expense"))

        try:
            create_expense(
                amount,
                category,
                title,
                expense_date,
                session["user_id"],
                place
            )

            flash("Expense added successfully!", "success")
            return redirect(url_for("home"))

        except Exception:
            app.logger.exception("Failed to save expense")
            flash(
                "Unable to save expense. Please try again.",
                "error"
            )
            return redirect(url_for("add_expense"))

    return render_template("add_expense.html")


# =====================================
# 9. EDIT / UPDATE EXPENSE
# =====================================

@app.route(
    "/edit-expense/<int:expense_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_expense(expense_id):

    user_id = session["user_id"]

    expense = get_expense_by_id(expense_id, user_id)

    if expense is None:
        flash("Expense not found.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        place = request.form.get("place", "").strip()
        amount_text = request.form.get("amount", "").strip()
        category = request.form.get("category", "").strip()
        expense_date = request.form.get("date", "").strip()

        if not title or len(title) > 100:
            flash(
                "Please enter a valid expense title.",
                "error"
            )
            return redirect(url_for(
                "edit_expense",
                expense_id=expense_id
            ))

        if len(place) > 100:
            flash("Place cannot exceed 100 characters.", "error")
            return redirect(url_for(
                "edit_expense",
                expense_id=expense_id
            ))

        try:
            amount = float(amount_text)

            if not math.isfinite(amount) or amount < 0.01:
                raise ValueError

        except (ValueError, TypeError):
            flash(
                "Please enter a valid amount of at least 0.01.",
                "error"
            )
            return redirect(url_for(
                "edit_expense",
                expense_id=expense_id
            ))

        if category not in ALLOWED_CATEGORIES:
            flash("Please select a valid category.", "error")
            return redirect(url_for(
                "edit_expense",
                expense_id=expense_id
            ))

        try:
            datetime.strptime(expense_date, "%Y-%m-%d")

        except ValueError:
            flash("Please enter a valid date.", "error")
            return redirect(url_for(
                "edit_expense",
                expense_id=expense_id
            ))

        try:
            updated = update_expense(
                expense_id,
                user_id,
                amount,
                category,
                title,
                expense_date,
                place
            )

            if updated:
                flash(
                    "Expense updated successfully!",
                    "success"
                )
            else:
                flash("No expense was updated.", "error")

            return redirect(url_for("home"))

        except Exception:
            app.logger.exception("Failed to update expense")
            flash("Unable to update expense.", "error")

            return redirect(url_for(
                "edit_expense",
                expense_id=expense_id
            ))

    return render_template(
        "edit_expense.html",
        expense=expense
    )


# =====================================
# 10. DELETE EXPENSE
# =====================================

@app.route("/delete-expense/<int:expense_id>", methods=["POST"])
@login_required
def delete_expense(expense_id):

    try:
        deleted = remove_expense(
            expense_id,
            session["user_id"]
        )

        if deleted:
            flash("Expense deleted successfully!", "success")
        else:
            flash("Expense not found.", "error")

    except Exception:
        app.logger.exception("Failed to delete expense")
        flash("Unable to delete expense.", "error")

    return redirect(url_for("home"))


# =====================================
# 11. MONTHLY EXPENSE REPORTS
# =====================================

@app.route("/reports")
@login_required
def reports():

    user_id = session["user_id"]

    monthly_reports = get_monthly_expense_report(user_id)

    category_reports = get_category_expense_report(user_id)

    total_expenses = sum(
        float(row["total_spending"])
        for row in monthly_reports
    )

    highest_month = (
        max(
            monthly_reports,
            key=lambda row: float(row["total_spending"])
        )
        if monthly_reports else None
    )

    month_labels = [
        datetime.strptime(row["month"], "%Y-%m").strftime("%b %Y")
        for row in monthly_reports
    ]

    monthly_totals = [
        float(row["total_spending"])
        for row in monthly_reports
    ]

    category_labels = [
        row["category"] for row in category_reports
    ]

    category_totals = [
        float(row["total_spending"])
        for row in category_reports
    ]

    return render_template(
        "reports.html",
        monthly_reports=monthly_reports,
        category_reports=category_reports,
        total_expenses=total_expenses,
        highest_month=highest_month,
        month_labels=month_labels,
        monthly_totals=monthly_totals,
        category_labels=category_labels,
        category_totals=category_totals
    )


# =====================================
# 12. EXPORT EXPENSES TO CSV
# =====================================

@app.route("/export-expenses")
@login_required
def export_expenses():

    try:
        expenses = get_all_expenses(session["user_id"])

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            "Expense ID",
            "Title",
            "Amount",
            "Category",
            "Place",
            "Expense Date"
        ])

        for expense in expenses:
            writer.writerow([
                expense["id"],
                expense["description"],
                expense["amount"],
                expense["category"],
                expense["place"] or "",
                expense["expense_date"]
            ])

        response = make_response(output.getvalue())

        response.headers["Content-Disposition"] = (
            "attachment; filename=expenses.csv"
        )

        response.headers["Content-Type"] = (
            "text/csv; charset=utf-8"
        )

        return response

    except Exception:
        app.logger.exception("Failed to export expenses")
        flash(
            "Unable to export expenses. Please try again.",
            "error"
        )
        return redirect(url_for("home"))


# =====================================
# 13. RUN APPLICATION
# =====================================


if __name__ == "__main__":
    from database import init_db

    init_db()

    app.run(debug=True)