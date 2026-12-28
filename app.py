"""Flask-приложение: только маршруты. Вся логика — в journal.py."""
import io
import csv
from datetime import datetime

from flask import (
    Flask, request, redirect, url_for, flash,
    render_template, Response, jsonify,
)

from config import SECRET_KEY
from journal import journal

app = Flask(__name__)
app.secret_key = SECRET_KEY


def _parse_trade_form():
    """Достаём и валидируем поля формы. При ошибке бросает ValueError."""
    symbol = request.form["symbol"].strip().upper()
    if not symbol:
        raise ValueError("Укажите тикер")

    direction = request.form["direction"].upper()
    if direction not in ("LONG", "SHORT"):
        raise ValueError("Направление должно быть LONG или SHORT")

    entry = float(request.form["entry_price"].replace(",", "."))
    exit_ = float(request.form["exit_price"].replace(",", "."))
    qty = float(request.form["quantity"].replace(",", "."))
    fees = float((request.form.get("fees") or "0").replace(",", "."))

    entry_d = request.form.get("entry_date", "").strip()
    exit_d = request.form.get("exit_date", "").strip()
    notes = request.form.get("notes", "").strip()

    entry_dt = datetime.fromisoformat(entry_d) if entry_d else None
    exit_dt = datetime.fromisoformat(exit_d) if exit_d else None

    return symbol, direction, entry, exit_, qty, fees, notes, entry_dt, exit_dt


@app.route("/")
def index():
    trades = journal.list_trades()
    stats = journal.stats()

    cum = [0.0]
    for t in sorted(trades, key=lambda x: x["exit_date"]):
        cum.append(cum[-1] + t["pnl"])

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
        symbol, direction, entry, exit_, qty, fees, notes, entry_dt, exit_dt = _parse_trade_form()
        journal.add_trade(symbol, direction, entry, exit_, qty,
                          fees, notes, entry_dt, exit_dt)
        flash("✅ Сделка добавлена", "success")
        if is_ajax:
            return jsonify(ok=True)
        return redirect(url_for("index"))
    except Exception as e:
        if is_ajax:
            return jsonify(ok=False, error=str(e)), 400
        flash(f"❌ Ошибка: {e}", "error")
        return redirect(url_for("index"))


@app.route("/edit/<int:tid>", methods=["POST"])
def edit(tid):
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    try:
        symbol, direction, entry, exit_, qty, fees, notes, entry_dt, exit_dt = _parse_trade_form()
        updated = journal.update_trade(tid, symbol, direction, entry, exit_, qty,
                                       fees, notes, entry_dt, exit_dt)
        if not updated:
            raise ValueError(f"Сделка #{tid} не найдена")
        flash(f"✏️ Сделка #{tid} обновлена", "success")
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