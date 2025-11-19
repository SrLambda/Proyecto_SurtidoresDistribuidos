from flask import Flask, render_template, redirect, url_for, request
from shared.communication import SocketClient, SocketServer
import threading
import mysql.connector
import os
import time

app = Flask(__name__, template_folder='templates', static_folder='static')

# --- Database Connection ---
def get_db_connection():
    # Connection details are now fetched from environment variables each time
    for i in range(5): # Retry connection
        try:
            conn = mysql.connector.connect(
                host=os.environ['MYSQL_HOST'],
                user=os.environ['MYSQL_USER'],
                password=os.environ['MYSQL_PASSWORD'],
                database=os.environ['MYSQL_DATABASE_DISTRIBUTOR']
            )
            return conn
        except mysql.connector.Error as err:
            print(f"Error connecting to DB: {err}")
            time.sleep(5)
    return None

# --- End of DB Setup ---

# In-memory data store for prices, fetched from central
prices = {}

# Counter for assigning IDs to surtidores
surtidor_id_counter = 0

# Global variable for profit margin, loaded at startup
profit_margin = 0.0
distributor_id = 0

def register_with_central():
    """Connects to central to get a new ID and saves it."""
    global distributor_id
    print("Distributor not registered. Registering with central...")
    try:
        with SocketClient('central-app', 65432) as client:
            response = client.send_dict({'action': 'register_distributor'})
            new_id = response.get('distributor_id')
            if new_id:
                distributor_id = new_id
                # Persist the new ID to our own DB
                conn = get_db_connection()
                if not conn:
                    print("CRITICAL: Could not connect to DB to save new distributor ID.")
                    return
                cursor = conn.cursor()
                cursor.execute("UPDATE config SET config_value = %s WHERE config_key = 'distributor_id'", (str(new_id),))
                conn.commit()
                cursor.close()
                conn.close()
                print(f"Successfully registered with central. My new ID is: {distributor_id}")
    except Exception as e:
        print(f"Could not register with central: {e}")

def load_initial_config():
    global profit_margin, distributor_id
    conn = get_db_connection()
    if not conn:
        print("CRITICAL: Could not connect to DB at startup to load config.")
        return
    
    cursor = conn.cursor(dictionary=True)
    # Load profit margin
    cursor.execute("SELECT config_value FROM config WHERE config_key = 'profit_margin'")
    row = cursor.fetchone()
    profit_margin = float(row['config_value']) if row else 0.0
    
    # Load distributor ID
    cursor.execute("SELECT config_value FROM config WHERE config_key = 'distributor_id'")
    row = cursor.fetchone()
    loaded_id = int(row['config_value']) if row else 0
    cursor.close()
    conn.close()

    if loaded_id == 0:
        # Not registered yet, or value is default. Register now.
        register_with_central()
    else:
        distributor_id = loaded_id
    
    print(f"Initial config loaded. Distributor ID: {distributor_id}, Profit Margin: {profit_margin}")

def surtidor_message_handler(message):
    global surtidor_id_counter
    action = message.get('action')

    if action == 'register':
        surtidor_id_counter += 1
        new_id = surtidor_id_counter
        print(f"New surtidor registered with ID: {new_id}")
        return {'surtidor_id': new_id}
    
    elif action == 'get_prices':
        return {'prices': prices}
    elif message.get('action') == 'new_transaction':
        print(f"Transaction received from surtidor: {message}")
        transaction_id = message.get('transaction_id')
        conn = get_db_connection()
        if not conn:
            print("Error: Could not connect to DB to store transaction.")
            return {"status": "error", "message": "Database connection failed"}
        
        cursor = conn.cursor()
        # 1. Store transaction in local DB
        sql = """INSERT INTO transactions (transaction_id, pump_id, fuel_type, liters, price_per_liter) 
                 VALUES (%s, %s, %s, %s, %s)"""
        val = (
            transaction_id,
            message.get('pump_id'),
            message.get('fuel_type'),
            message.get('liters'),
            message.get('price')
        )
        cursor.execute(sql, val)
        conn.commit()

        # 2. Try to forward to central
        forward_message = message.copy()
        forward_message['distributor_id'] = distributor_id # Use dynamic ID
        try:
            with SocketClient('central-app', 65432) as client:
                client.send_dict(forward_message)
            
            # 3. If successful, mark as sent
            cursor.execute("UPDATE transactions SET sent_to_central = 1 WHERE transaction_id = %s", (transaction_id,))
            conn.commit()
            print(f"Transaction {transaction_id} forwarded and marked as sent.")

        except Exception as e:
            print(f"Error sending transaction to central: {e}. Transaction will be sent later.")
        
        cursor.close()
        conn.close()
        return {"status": "transaction received"}

def start_socket_server():
    server = SocketServer('0.0.0.0', 65433, handler=surtidor_message_handler)
    server.start()

@app.route('/')
def index():
    conn = get_db_connection()
    if not conn:
        return "Error: Database connection failed", 500
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM transactions ORDER BY timestamp DESC")
    transactions = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('index.html', prices=prices, transactions=transactions, profit_margin=profit_margin, distributor_id=distributor_id)

@app.route('/set_margin', methods=['POST'])
def set_margin():
    global profit_margin
    new_margin = float(request.form.get('margin', 0.0))
    profit_margin = new_margin
    
    # Persist to DB
    conn = get_db_connection()
    if not conn:
        return "Error: Database connection failed", 500
    cursor = conn.cursor()
    cursor.execute("UPDATE config SET config_value = %s WHERE config_key = 'profit_margin'", (str(new_margin),))
    conn.commit()
    cursor.close()
    conn.close()

    return redirect(url_for('get_prices'))

@app.route('/get_prices')
def get_prices():
    global prices
    request_data = {'action': 'get_prices'}
    with SocketClient('central-app', 65432) as client:
        try:
            base_prices = client.send_dict(request_data)
            prices = {fuel: price + profit_margin for fuel, price in base_prices.items()}
        except Exception as e:
            print(f"Error getting prices: {e}")
    return redirect(url_for('index'))

def sync_pending_transactions():
    print("Checking for pending transactions to sync...", flush=True)
    conn = get_db_connection()
    if not conn:
        print("Sync failed: Could not connect to DB.", flush=True)
        return

    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM transactions WHERE sent_to_central = 0")
    pending_transactions = cursor.fetchall()
    cursor.close() # Close this cursor before starting new operations

    if not pending_transactions:
        print("No pending transactions.", flush=True)
        conn.close()
        return

    print(f"Found {len(pending_transactions)} pending transactions. Attempting to sync...", flush=True)
    for trx in pending_transactions:
        try:
            message = {
                'action': 'new_transaction',
                'transaction_id': trx['transaction_id'],
                'distributor_id': 1, # Add distributor ID
                'pump_id': trx['pump_id'],
                'fuel_type': trx['fuel_type'],
                'liters': float(trx['liters']),
                'price': float(trx['price_per_liter'])
            }
            with SocketClient('central-app', 65432) as client:
                client.send_dict(message)
            
            # If successful, mark as sent
            update_cursor = conn.cursor()
            update_cursor.execute("UPDATE transactions SET sent_to_central = 1 WHERE transaction_id = %s", (trx['transaction_id'],))
            conn.commit()
            update_cursor.close()
            print(f"Successfully synced transaction {trx['transaction_id']}", flush=True)
        except Exception as e:
            print(f"Failed to sync transaction {trx['transaction_id']}. Error: {e}. Will retry later.", flush=True)
    conn.close()

def sync_loop():
    while True:
        sync_pending_transactions()
        time.sleep(60)

if __name__ == '__main__':
    load_initial_config()
    # Start the socket server in a background thread
    socket_thread = threading.Thread(target=start_socket_server)
    socket_thread.daemon = True
    socket_thread.start()

    # Start the synchronization thread
    sync_thread = threading.Thread(target=sync_loop)
    sync_thread.daemon = True
    sync_thread.start()

    # Run the Flask app
    app.run(host='0.0.0.0', port=5001)