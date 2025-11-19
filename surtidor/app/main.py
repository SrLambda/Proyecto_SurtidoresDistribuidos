from flask import Flask, render_template, request, redirect, url_for, flash
from shared.communication import SocketClient
import os
import time

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = "supersecretkey"  # Needed for flashing messages

# In-memory data store
prices = {}
host = "distributor-app"
port = 65433
is_in_operation = False
surtidor_id = None


@app.route("/")
def index():
    return render_template(
        "index.html",
        prices=prices,
        host=host,
        port=port,
        is_in_operation=is_in_operation,
        surtidor_id=surtidor_id,
    )


@app.route("/register", methods=["POST"])
def register():
    global host, port, surtidor_id

    if surtidor_id:
        flash("Este surtidor ya está registrado.", "info")
        return redirect(url_for("index"))

    host = request.form["host"]
    port = int(request.form["port"])

    req = {"action": "register"}
    with SocketClient(host, port) as client:
        try:
            response = client.send_dict(req)
            surtidor_id = response.get("surtidor_id")
            flash(f"Registrado exitosamente con ID: {surtidor_id}", "success")
        except Exception as e:
            print(f"Error registering: {e}")
            flash("Error al registrar con el distribuidor.", "error")
    return redirect(url_for("index"))


@app.route("/get_prices", methods=["POST"])
def get_prices():
    global prices

    if not surtidor_id:
        flash("Debe registrar el surtidor antes de pedir precios.", "warning")
        return redirect(url_for("index"))

    if is_in_operation:
        flash(
            "No se pueden actualizar los precios mientras el surtidor está en operación.",
            "warning",
        )
        return redirect(url_for("index"))

    req = {"action": "get_prices"}
    with SocketClient(host, port) as client:
        try:
            response = client.send_dict(req)
            prices = response.get("prices", {})
            flash("Precios actualizados correctamente.", "info")
        except Exception as e:
            print(f"Error getting prices: {e}")
            flash("Error al obtener precios del distribuidor.", "error")
    return redirect(url_for("index"))


@app.route("/send_transaction", methods=["POST"])
def send_transaction():
    print(
        f"Attempting to send transaction. Current state is_in_operation: {is_in_operation}",
        flush=True,
    )

    if not is_in_operation:
        flash(
            "No se pueden enviar transacciones mientras el surtidor está en operación.",
            "warning",
        )
        return redirect(url_for("index"))

    if not surtidor_id:
        flash(
            "El surtidor no está registrado. Por favor, conecte con el distribuidor primero.",
            "warning",
        )
        return redirect(url_for("index"))

    host = request.form["host"]
    port = int(request.form["port"])
    fuel_type = request.form["fuel_type"]
    liters_str = request.form.get("liters", "").replace(",", ".")

    if not prices:
        flash(
            "No hay precios disponibles. Por favor, conecte con el distribuidor primero.",
            "warning",
        )
        return redirect(url_for("index"))

    if not liters_str:
        flash("Debe ingresar una cantidad de litros.", "warning")
        return redirect(url_for("index"))

    try:
        liters = float(liters_str)
        if liters <= 0:
            raise ValueError()
    except ValueError:
        flash("La cantidad de litros debe ser un número positivo.", "warning")
        return redirect(url_for("index"))

    price = prices.get(fuel_type)
    if not price or price == "No disponible":
        flash(
            f"El precio para el combustible {fuel_type} no está disponible.", "warning"
        )
        return redirect(url_for("index"))

    transaction = {
        "action": "new_transaction",
        "transaction_id": f"{surtidor_id}-{time.time()}",
        "pump_id": surtidor_id,
        "fuel_type": fuel_type,
        "liters": liters,
        "price": price,
    }

    with SocketClient(host, port) as client:
        try:
            client.send_dict(transaction)
        except Exception as e:
            print(f"Error sending transaction: {e}")
            flash("Error al enviar la transacción al distribuidor.", "error")

    return redirect(url_for("index"))


@app.route('/start_operation', methods=['POST'])
def start_operation():
    global is_in_operation

    if not prices:
        flash('Debe obtener los precios antes de iniciar la operación.', 'warning')
        return redirect(url_for('index'))

    is_in_operation = True
    print("Surtidor state changed to: En Operación", flush=True)
    return redirect(url_for("index"))


@app.route("/end_operation", methods=["POST"])
def end_operation():
    global is_in_operation
    is_in_operation = False
    print("Surtidor state changed to: Inactivo", flush=True)
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002)

