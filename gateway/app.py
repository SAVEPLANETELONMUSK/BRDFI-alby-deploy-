import sqlite3
import secrets
import hashlib
import hmac
import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from flask import Flask, request, jsonify, render_template_string, redirect, url_for

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "database" / "brdfi.sqlite3"

from database.db import initialize

app = Flask(__name__)
initialize()

def connect_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

@app.get("/api/health")
def health():
    return jsonify({"service": "BRDFI", "status": "operational"})

@app.post("/api/requests")
def create_request():
    data = request.get_json(silent=True) or {}
    purpose = data.get("purpose", "").strip()

    if not purpose or len(purpose) > 500:
        return jsonify({"error": "A valid purpose is required."}), 400

    code = "BRDFI-" + secrets.token_hex(6).upper()
    decision_token = secrets.token_urlsafe(32)
    recipient_token = secrets.token_urlsafe(32)

    with connect_db() as db:
        cursor = db.execute("""
            INSERT INTO donation_requests
            (request_code, purpose, decision_token_hash,
             recipient_token_hash)
            VALUES (?, ?, ?, ?)
        """, (
            code, purpose, token_hash(decision_token),
            token_hash(recipient_token)
        ))

        db.execute("""
            INSERT INTO request_events
            (request_id, event_type, event_details)
            VALUES (?, 'created', 'Request created')
        """, (cursor.lastrowid,))

    return jsonify({
        "request_code": code,
        "decision_token": decision_token,
        "recipient_url": (
            request.host_url.rstrip("/") +
            "/r/" + code + "?t=" + recipient_token
        ),
        "suggested_amount_usd": 3.00,
        "status": "created"
    }), 201

@app.get("/api/requests/<code>")
def get_request(code):
    with connect_db() as db:
        row = db.execute("""
            SELECT request_code, purpose,
                   suggested_amount_usd_cents,
                   selected_amount_usd_cents,
                   currency, status, created_at
            FROM donation_requests
            WHERE request_code = ?
        """, (code,)).fetchone()

    if row is None:
        return jsonify({"error": "Request not found."}), 404

    result = dict(row)
    result["suggested_amount_usd"] = (
        result.pop("suggested_amount_usd_cents") / 100
    )
    selected = result.pop("selected_amount_usd_cents")
    if selected is not None:
        result["selected_amount_usd"] = selected / 100

    return jsonify(result)

@app.post("/api/requests/<code>/decision")
def decide_request(code):
    data = request.get_json(silent=True) or {}
    token = data.get("decision_token", "")
    decision = data.get("decision", "")

    if not isinstance(token, str) or not token:
        return jsonify({"error": "Decision authorization required."}), 401

    if decision not in ("accepted", "declined"):
        return jsonify({"error": "Decision must be accepted or declined."}), 400

    amount = None

    if decision == "accepted":
        amount = data.get("amount_usd_cents", 300)

        if type(amount) is not int or not 1 <= amount <= 1000000:
            return jsonify({
                "error": "Contribution must be between $0.01 and $10,000."
            }), 400

    with connect_db() as db:
        row = db.execute("""
            SELECT id, status, decision_token_hash
            FROM donation_requests
            WHERE request_code = ?
        """, (code,)).fetchone()

        if row is None:
            return jsonify({"error": "Request not found."}), 404

        stored_hash = row["decision_token_hash"]

        if not stored_hash or not hmac.compare_digest(
            token_hash(token), stored_hash
        ):
            return jsonify({"error": "Invalid decision authorization."}), 403

        if row["status"] != "created":
            return jsonify({
                "error": "This request has already been decided.",
                "status": row["status"]
            }), 409

        db.execute("""
            UPDATE donation_requests
            SET status = ?, selected_amount_usd_cents = ?
            WHERE id = ?
        """, (decision, amount, row["id"]))

        db.execute("""
            INSERT INTO request_events
            (request_id, event_type, event_details)
            VALUES (?, ?, ?)
        """, (
            row["id"],
            decision,
            "Recipient selected " + decision
        ))

    return jsonify({
        "request_code": code,
        "status": decision,
        "selected_amount_usd": amount / 100 if amount else None,
        "payment_status": "not_paid"
    })


@app.post("/api/requests/<code>/payment-attempts")
def create_payment_attempt(code):
    data = request.get_json(silent=True) or {}
    token = data.get("decision_token", "")
    network = data.get("network", "").upper()

    if not isinstance(token, str) or not token:
        return jsonify({"error": "Authorization required."}), 401

    if network not in ("BITCOIN", "LIGHTNING"):
        return jsonify({
            "error": "Choose BITCOIN or LIGHTNING."
        }), 400

    with connect_db() as db:
        row = db.execute("""
            SELECT id, status, decision_token_hash,
                   selected_amount_usd_cents
            FROM donation_requests
            WHERE request_code = ?
        """, (code,)).fetchone()

        if row is None:
            return jsonify({"error": "Request not found."}), 404

        stored_hash = row["decision_token_hash"]

        if not stored_hash or not hmac.compare_digest(
            token_hash(token), stored_hash
        ):
            return jsonify({"error": "Invalid authorization."}), 403

        if row["status"] != "accepted":
            return jsonify({
                "error": "Only accepted requests can receive payment attempts."
            }), 409

        existing = db.execute("""
            SELECT id FROM payment_attempts
            WHERE request_id = ?
            AND payment_status IN ('pending', 'confirmed')
        """, (row["id"],)).fetchone()

        if existing:
            return jsonify({
                "error": "An active payment attempt already exists.",
                "payment_attempt_id": existing["id"]
            }), 409

        cursor = db.execute("""
            INSERT INTO payment_attempts
            (request_id, network, asset, usd_amount_cents)
            VALUES (?, ?, 'BTC', ?)
        """, (
            row["id"],
            network,
            row["selected_amount_usd_cents"]
        ))

        attempt_id = cursor.lastrowid

        db.execute("""
            INSERT INTO request_events
            (request_id, event_type, event_details)
            VALUES (?, 'payment_pending', ?)
        """, (
            row["id"],
            f"{network} payment tracking record created; payment not verified"
        ))

    return jsonify({
        "payment_attempt_id": attempt_id,
        "request_code": code,
        "network": network,
        "asset": "BTC",
        "amount_usd_cents": row["selected_amount_usd_cents"],
        "payment_status": "pending",
        "payment_verified": False,
        "message": "Payment tracking record created. No payment has been received or verified."
    }), 201


@app.after_request
def protect_recipient_pages(response):
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/r/<code>")
def recipient_page(code):
    token = request.args.get("t", "")

    with connect_db() as db:
        row = db.execute("""
            SELECT purpose, status, suggested_amount_usd_cents,
                   selected_amount_usd_cents, recipient_token_hash
            FROM donation_requests
            WHERE request_code = ?
        """, (code,)).fetchone()

    if row is None:
        return "Request not found.", 404

    stored = row["recipient_token_hash"] or ""
    if not token or not hmac.compare_digest(
        token_hash(token), stored
    ):
        return "Invalid or missing recipient authorization.", 403

    return render_template_string("""
    <!doctype html>
    <html lang="en">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="referrer" content="no-referrer">
      <title>BRDFI Contribution Request</title>
      <style>
        body {font-family:Arial,sans-serif;background:#f3f5f7;
          margin:0;padding:24px;color:#202833}
        main {max-width:480px;margin:35px auto;background:white;
          padding:25px;border-radius:12px}
        h1 {color:#174b70;font-size:24px}
        input,button {box-sizing:border-box;width:100%;padding:13px;
          margin:9px 0;border-radius:7px;font-size:16px}
        input {border:1px solid #bbb}
        button {border:0;background:#174b70;color:white}
        button.decline {background:#68727c}
        .purpose {background:#f3f5f7;padding:14px;border-radius:8px}
        .notice {font-size:13px;color:#59636e}
      </style>
    </head>
    <body>
    <main>
      <h1>BRDFI Contribution Request</h1>
      <p><strong>Request:</strong> {{ code }}</p>
      <h3>Purpose</h3>
      <div class="purpose">{{ purpose }}</div>
      {% if result %}
        <p>Your decision: <strong>{{ result }}</strong></p>
      {% endif %}
      {% if status == "created" %}
        <p>Suggested contribution: ${{ "%.2f"|format(suggested / 100) }}</p>
        <form method="post" action="{{ url_for('recipient_decision', code=code) }}">
          <input type="hidden" name="token" value="{{ token }}">
          <label for="amount">Your voluntary contribution (USD)</label>
          <input id="amount" name="amount" type="number"
            min="0.01" max="10000" step="0.01" value="3.00" required>
          <button name="decision" value="accepted" type="submit">
            Accept Request
          </button>
          <button class="decline" name="decision" value="declined"
            type="submit" formnovalidate>
            Decline Request
          </button>
        </form>
      {% elif status == "accepted" %}
        <p>You accepted this request. No payment has been made or verified.</p>
      {% elif status == "declined" %}
        <p>This request was declined.</p>
      {% else %}
        <p>This request is no longer awaiting a decision.</p>
      {% endif %}
      <p class="notice">
        Contributions are voluntary. No payment is taken automatically.
        Never share your wallet recovery phrase or private key.
      </p>
    </main>
    </body>
    </html>
    """,
    code=code,
    token=token,
    purpose=row["purpose"],
    status=row["status"],
    suggested=row["suggested_amount_usd_cents"],
    result=request.args.get("result"))


@app.post("/r/<code>/decision")
def recipient_decision(code):
    token = request.form.get("token", "")
    decision = request.form.get("decision", "")

    if not token or decision not in ("accepted", "declined"):
        return "Invalid request.", 400

    amount = None
    if decision == "accepted":
        try:
            value = Decimal(request.form.get("amount", ""))
            amount = int(
                (value * 100).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
            )
        except (InvalidOperation, ValueError):
            return "Enter a valid contribution amount.", 400

        if not 1 <= amount <= 1000000:
            return "Contribution must be between $0.01 and $10,000.", 400

    with connect_db() as db:
        row = db.execute("""
            SELECT id, status, recipient_token_hash
            FROM donation_requests
            WHERE request_code = ?
        """, (code,)).fetchone()

        if row is None:
            return "Request not found.", 404

        stored = row["recipient_token_hash"] or ""
        if not stored or not hmac.compare_digest(
            token_hash(token), stored
        ):
            return "Invalid recipient authorization.", 403

        if row["status"] != "created":
            return "This request has already been decided.", 409

        db.execute("""
            UPDATE donation_requests
            SET status = ?, selected_amount_usd_cents = ?
            WHERE id = ?
        """, (decision, amount, row["id"]))

        db.execute("""
            INSERT INTO request_events
            (request_id, event_type, event_details)
            VALUES (?, ?, ?)
        """, (
            row["id"], decision,
            "Recipient selected " + decision
        ))

    return redirect(url_for(
        "recipient_page", code=code, t=token, result=decision
    ))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
