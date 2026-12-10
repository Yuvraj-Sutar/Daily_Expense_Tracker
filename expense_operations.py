
from database import get_connection


# 1. CREATE - Add expense for a specific user
def add_expense(
    amount, category, description, expense_date, user_id, place=""
):

    connection = get_connection()

    try:
        query = """
            INSERT INTO expenses
            (amount, category, description, place, expense_date, user_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """

        connection.execute(
            query,
            (amount, category, description, place, expense_date, user_id)
        )

        connection.commit()
        return True

    finally:
        connection.close()


# 2. READ - Get expenses belonging to one user
def get_all_expenses(user_id):

    connection = get_connection()

    try:
        query = """
            SELECT *
            FROM expenses
            WHERE user_id = ?
            ORDER BY id DESC
        """

        return connection.execute(query, (user_id,)).fetchall()

    finally:
        connection.close()


# 3. READ - Get one expense belonging to one user
def get_expense_by_id(expense_id, user_id):

    connection = get_connection()

    try:
        query = """
            SELECT *
            FROM expenses
            WHERE id = ? AND user_id = ?
        """

        return connection.execute(
            query, (expense_id, user_id)
        ).fetchone()

    finally:
        connection.close()


# 4. UPDATE - Update only the owner's expense
def update_expense(
    expense_id,
    user_id,
    amount,
    category,
    description,
    expense_date,
    place=""
):

    connection = get_connection()

    try:
        query = """
            UPDATE expenses
            SET amount = ?,
                category = ?,
                description = ?,
                place = ?,
                expense_date = ?
            WHERE id = ? AND user_id = ?
        """

        cursor = connection.execute(
            query,
            (
                amount,
                category,
                description,
                place,
                expense_date,
                expense_id,
                user_id
            )
        )

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


# 5. DELETE - Delete only the owner's expense
def delete_expense(expense_id, user_id):

    connection = get_connection()

    try:
        query = """
            DELETE FROM expenses
            WHERE id = ? AND user_id = ?
        """

        cursor = connection.execute(
            query, (expense_id, user_id)
        )

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


# 6. MONTHLY EXPENSE REPORT - Specific user
def get_monthly_expense_report(user_id):

    connection = get_connection()

    try:
        query = """
            SELECT
                strftime('%Y-%m', expense_date) AS month,
                COUNT(*) AS total_transactions,
                SUM(amount) AS total_spending
            FROM expenses
            WHERE user_id = ?
            GROUP BY strftime('%Y-%m', expense_date)
            ORDER BY month ASC
        """

        return connection.execute(
            query, (user_id,)
        ).fetchall()

    finally:
        connection.close()


# 7. CATEGORY-WISE REPORT - Specific user
def get_category_expense_report(user_id):

    connection = get_connection()

    try:
        query = """
            SELECT
                category,
                COUNT(*) AS total_transactions,
                SUM(amount) AS total_spending
            FROM expenses
            WHERE user_id = ?
            GROUP BY category
            ORDER BY total_spending DESC
        """

        return connection.execute(
            query, (user_id,)
        ).fetchall()

    finally:
        connection.close()
