import os
import io
import csv
import time
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor
from flask import (
    Flask, request, redirect, url_for, flash,
    render_template, Response, jsonify,
)

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret")

DB_CONFIG = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    dbname=os.getenv("DB_NAME", "trades"),
    user=os.getenv("DB_USER", "trader"),
    password=os.getenv("DB_PASSWORD", "trader"),
)


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


# ================= ЛОГИКА =================
class TradeJournal:
    def __init__(self):
        self._wait_for_db()
        self._init_db()

    def _wait_for_db(self, retries=30, delay=2):
        """Ждём, пока Postgres поднимется (важно при docker-compose up)."""
        for i in range(retries):
            try:
                with get_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1")
                return
            except psycopg2.OperationalError:
                if i == retries - 1:
                    raise
                time.sleep(delay)

    def _init_db(self):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS trades (
                        id           SERIAL PRIMARY KEY,
                        symbol       TEXT             NOT NULL,
                        direction    TEXT             NOT NULL
                                     CHECK (direction IN ('LONG','SHORT')),
                        entry_price  DOUBLE PRECISION NOT NULL,
                        exit_price   DOUBLE PRECISION NOT NULL,
                        quantity     DOUBLE PRECISION NOT NULL,
                        entry_date   TIMESTAMP        NOT NULL,
                        exit_date    TIMESTAMP        NOT NULL,
                        fees         DOUBLE PRECISION DEFAULT 0,
                        notes        TEXT             DEFAULT ''
                    )
                """)

    @staticmethod
    def _pnl(direction, entry, exit_, qty, fees):
        return ((exit_ - entry) if direction == "LONG" else (entry - exit_)) * qty - fees

    def add_trade(self, symbol, direction, entry, exit_, qty,
                  fees=0.0, notes="", entry_date=None, exit_date=None):
        entry_date = entry_date or datetime.now()
        exit_date = exit_date or datetime.now()
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO trades (symbol, direction, entry_price, exit_price,
                                        quantity, entry_date, exit_date, fees, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                """, (symbol.upper(), direction, entry, exit_, qty,
                      entry_date, exit_date, fees, notes))
                return cur.fetchone()[0]

    def list_trades(self):
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM trades ORDER BY id")
                rows = cur.fetchall()
        for r in rows:
            r["pnl"] = self._pnl(r["direction"], r["entry_price"],
                                 r["exit_price"], r["quantity"], r["fees"])
        return rows

    def delete_trade(self, tid):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM trades WHERE id = %s", (tid,))
                return cur.rowcount

    def stats(self):
        trades = self.list_trades()
        if not trades:
            return {"count": 0}
        pnls = [t["pnl"] for t in trades]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p < 0]
        total = sum(pnls)
        return {
            "count": len(trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": len(wins) / len(trades) * 100,
            "total_pnl": total,
            "avg_pnl": total / len(trades),
            "avg_win": sum(wins) / len(wins) if wins else 0,
            "avg_loss": sum(losses) / len(losses) if losses else 0,
            "profit_factor": sum(wins) / abs(sum(losses)) if losses else float("inf"),
            "best": max(pnls),
            "worst": min(pnls),
            "max_drawdown": self._max_drawdown(trades),
        }

    @staticmethod
    def _max_drawdown(trades):
        cum = peak = dd = 0.0
        for t in sorted(trades, key=lambda x: x["exit_date"]):
            cum += t["pnl"]
            peak = max(peak, cum)
            dd = max(dd, peak - cum)
        return dd


journal = TradeJournal()


# ================= МАРШРУТЫ =================
@app.route("/")
def index():
    trades = journal.list_trades()
    stats = journal.stats()

    cum = [0.0]
    for t in sorted(trades, key=lambda x: x["exit_date"]):
        cum.append(cum[-1] + t["pnl"])

    # profit_factor = ∞ → готовим строку для отображения
    if stats["count"] > 0:
        pf = stats["profit_factor"]
        stats["profit_factor_display"] = "∞" if pf == float("inf") else f"{pf:.2f}"
    else:
        stats["profit_factor_display"] = "—"

    return render_template("index.html", trades=trades, stats=stats, equity=cum)

@app.route("/add", methods=["POST"])
def add():
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    try:
        symbol = request.form["symbol"].strip().upper()
        if not symbol:
            raise ValueError("Укажите тикер")
        direction = request.form["direction"].upper()
        entry = float(request.form["entry_price"].replace(",", "."))
        exit_ = float(request.form["exit_price"].replace(",", "."))
        qty = float(request.form["quantity"].replace(",", "."))
        fees = float((request.form.get("fees") or "0").replace(",", "."))
        entry_d = request.form.get("entry_date", "").strip()
        exit_d = request.form.get("exit_date", "").strip()
        notes = request.form.get("notes", "").strip()

        entry_dt = datetime.fromisoformat(entry_d) if entry_d else None
        exit_dt = datetime.fromisoformat(exit_d) if exit_d else None

        journal.add_trade(symbol, direction, entry, exit_, qty,
                          fees, notes, entry_dt, exit_dt)

        # flash сохраняем в сессии — покажется после reload
        flash("✅ Сделка добавлена", "success")
        if is_ajax:
            return jsonify(ok=True)
        return redirect(url_for("index"))

    except Exception as e:
        if is_ajax:
            return jsonify(ok=False, error=str(e)), 400
        flash(f"❌ Ошибка: {e}", "error")
        return redirect(url_for("index"))


@app.route("/delete/<int:tid>", methods=["POST"])
def delete(tid):
    if journal.delete_trade(tid):
        flash(f"🗑 Сделка #{tid} удалена", "success")
    else:
        flash(f"❌ Сделка #{tid} не найдена", "error")
    return redirect(url_for("index"))


@app.route("/export")
def export():
    trades = journal.list_trades()
    si = io.StringIO()
    w = csv.writer(si)
    w.writerow(["id", "symbol", "direction", "entry_price", "exit_price",
                "quantity", "entry_date", "exit_date", "fees", "pnl", "notes"])
    for t in trades:
        w.writerow([t["id"], t["symbol"], t["direction"],
                    t["entry_price"], t["exit_price"], t["quantity"],
                    t["entry_date"], t["exit_date"], t["fees"],
                    round(t["pnl"], 2), t["notes"]])
    return Response(
        si.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=trades.csv"},
    )


@app.route("/demo")
def demo():
    demo_data = [
        ("AAPL", "LONG",  180,   186,   10,   2,  "Пробой уровня"),
        ("TSLA", "SHORT", 250,   240,   5,    3,  "Отбой от сопротивления"),
        ("BTC",  "LONG",  42000, 43500, 0.1,  15, "Тренд"),
        ("ETH",  "SHORT", 2300,  2350,  2,    5,  "Ошибка входа"),
        ("SBER", "LONG",  280,   295,   100,  10, ""),
    ]
    for s, d, e, x, q, f, n in demo_data:
        journal.add_trade(s, d, e, x, q, f, n)
    flash(f"✅ Добавлено {len(demo_data)} демо-сделок", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)