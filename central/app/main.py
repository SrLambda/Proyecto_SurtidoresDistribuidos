from flask import Flask, render_template, request, redirect, url_for
from shared.communication import SocketServer
import threading
import json
import mysql.connector
import os
import time

app = Flask(__name__, template_folder='templates', static_folder='static')

# --- Database Connection ---
def get_db_connection():
    for i in range(5): # Retry connection
        try:
            conn = mysql.connector.connect(
                host=os.environ['MYSQL_HOST'],
                user=os.environ['MYSQL_USER'],
                password=os.environ['MYSQL_PASSWORD'],
                database=os.environ['MYSQL_DATABASE_CENTRAL']
            )
            return conn
        except mysql.connector.Error as err:
            print(f"Error connecting to DB: {err}")
            time.sleep(5)
    return None

db_connection = get_db_connection()
if not db_connection:
    exit("Could not connect to the database.")

distributor_id_counter = 0

def init_db():
    pass # This function is now handled by init.sql

# --- End of DB Setup ---

@app.route('/')
def index():
    cursor = db_connection.cursor(dictionary=True)
    cursor.execute("SELECT * FROM prices")
    prices = {row['fuel_type']: float(row['price']) for row in cursor.fetchall()}
    cursor.execute("SELECT * FROM transactions ORDER BY timestamp DESC")
    transactions = cursor.fetchall()
    cursor.close()

    # --- Report Calculations ---
    total_revenue = 0
    total_liters = 0
    sales_by_fuel = {}
    sales_by_distributor = {}

    for trx in transactions:
        revenue = trx['liters'] * trx['price_per_liter']
        total_revenue += revenue
        total_liters += trx['liters']

        # Sales by fuel type
        fuel_type = trx['fuel_type']
        if fuel_type not in sales_by_fuel:
            sales_by_fuel[fuel_type] = {'liters': 0, 'revenue': 0}
        sales_by_fuel[fuel_type]['liters'] += trx['liters']
        sales_by_fuel[fuel_type]['revenue'] += revenue

        # Sales by distributor
        dist_id = trx['distributor_id']
        if dist_id not in sales_by_distributor:
            sales_by_distributor[dist_id] = {'transactions': 0, 'liters': 0}
        sales_by_distributor[dist_id]['transactions'] += 1
        sales_by_distributor[dist_id]['liters'] += trx['liters']

    report_data = {
        'total_revenue': total_revenue,
        'total_liters': total_liters,
        'sales_by_fuel': sales_by_fuel,
        'sales_by_distributor': sales_by_distributor
    }

    return render_template('index.html', prices=prices, transactions=transactions, reports=report_data)

@app.route('/update_prices', methods=['POST'])
def update_prices():
    cursor = db_connection.cursor()
    prices_to_update = [
        (float(request.form['93']), '93'),
        (float(request.form['95']), '95'),
        (float(request.form['97']), '97'),
        (float(request.form['diesel']), 'diesel')
    ]
    cursor.executemany("UPDATE prices SET price = %s WHERE fuel_type = %s", prices_to_update)
    db_connection.commit()
    cursor.close()
    return redirect(url_for('index'))

def message_handler(message):
    global distributor_id_counter
    action = message.get('action')

    if action == 'register_distributor':
        distributor_id_counter += 1
        new_id = distributor_id_counter
        print(f"New distributor registered with ID: {new_id}")
        return {'distributor_id': new_id}

    if action == 'get_prices':
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM prices")
        prices = {row['fuel_type']: float(row['price']) for row in cursor.fetchall()}
        cursor.close()
        return prices
    else:
        # Assuming any other message is a transaction
        transaction_id = message.get('transaction_id')
        cursor = db_connection.cursor()
        cursor.execute("SELECT transaction_id FROM transactions WHERE transaction_id = %s", (transaction_id,))
        if cursor.fetchone():
            print(f"Duplicate transaction received, ignoring: {transaction_id}")
            cursor.close()
            return {"status": "duplicate transaction"}
        
        sql = """INSERT INTO transactions (transaction_id, distributor_id, pump_id, fuel_type, liters, price_per_liter) 
                 VALUES (%s, %s, %s, %s, %s, %s)"""
        val = (
            transaction_id,
            message.get('distributor_id'),
            message.get('pump_id'),
            message.get('fuel_type'),
            message.get('liters'),
            message.get('price')
        )
        cursor.execute(sql, val)
        db_connection.commit()
        print(f"Transaction received and stored: {transaction_id}")
        cursor.close()
        return {"status": "transaction received"}


def start_socket_server():
    server = SocketServer('0.0.0.0', 65432, handler=message_handler)
    server.start()

if __name__ == '__main__':
    socket_thread = threading.Thread(target=start_socket_server)
    socket_thread.daemon = True
    socket_thread.start()
    app.run(host='0.0.0.0', port=5000)
