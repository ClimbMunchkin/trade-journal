"""Flask-приложение: только маршруты. Вся логика — в journal.py."""
import io
import csv
import os
import secrets
from datetime import datetime

from flask import (
    Flask, request, redirect, url_for, flash,
    render_template, Response, jsonify, send_file, abort,
)

from config import SECRET_KEY, UPLOAD_DIR, MAX_CONTENT_LENGTH, ALLOWED_EXTENSIONS
from journal import journal, TAG_CATEGORIES

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

os.makedirs(UPLOAD_DIR, exist_ok=True)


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
    tag_ids = [int(x) for x in request.form.getlist("tag_ids") if x.isdigit()]

    entry_dt = datetime.fromisoformat(entry_d) if entry_d else None
    exit_dt = datetime.fromisoformat(exit_d) if exit_d else None

    return (symbol, direction, entry, exit_, qty, fees,
            notes, entry_dt, exit_dt, tag_ids)


def _save_screenshot(file_obj):
    """Сохраняет загруженный файл в UPLOAD_DIR под случайным именем."""
    ext = os.path.splitext(file_obj.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        mime_ext = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/jpg": ".jpg",
            "image/gif": ".gif",
            "image/webp": ".webp",
        }.get(file_obj.mimetype or "")
        if not mime_ext:
            raise ValueError("Недопустимый формат файла (png/jpg/gif/webp)")
        ext = mime_ext

    filename = f"{secrets.token_hex(8)}{ext}"
    path = os.path.join(UPLOAD_DIR, filename)
    file_obj.save(path)
    return filename


@app.errorhandler(413)
def too_large(e):
    msg = f"Файл слишком большой (макс. {MAX_CONTENT_LENGTH // (1024 * 1024)} МБ)"
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify(ok=False, error=msg), 413
    flash(f"❌ {msg}", "error")
    return redirect(url_for("index"))


@app.route("/")
def index():
    trades = journal.list_trades()
    stats = journal.stats()
    tags = journal.list_tags()

    tab = request.args.get("tab", "journal")
    manage_tags = request.args.get("manage_tags", "0") == "1"

    cum = [0.0]
    for t in sorted(trades, key=lambda x: x["exit_date"]):
        cum.append(cum[-1] + t["pnl"])

    if stats["count"] > 0:
        pf = stats["profit_factor"]
        stats["profit_factor_display"] = "∞" if pf == float("inf") else f"{pf:.2f}"
    else:
        stats["profit_factor_display"] = "—"

    return render_template(
        "index.html",
        trades=trades,
        stats=stats,
        equity=cum,
        tags=tags,
        tag_categories=TAG_CATEGORIES,
        active_tab=tab,
        manage_tags=manage_tags,
    )


@app.route("/add", methods=["POST"])
def add():
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    try:
        (symbol, direction, entry, exit_, qty, fees,
         notes, entry_dt, exit_dt, tag_ids) = _parse_trade_form()
        tid = journal.add_trade(symbol, direction, entry, exit_, qty,
                                fees, notes, entry_dt, exit_dt)
        journal.set_trade_tags(tid, tag_ids)

        screenshot = request.files.get("screenshot")
        if screenshot and screenshot.filename:
            filename = _save_screenshot(screenshot)
            journal.set_screenshot(tid, filename)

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
        (symbol, direction, entry, exit_, qty, fees,
         notes, entry_dt, exit_dt, tag_ids) = _parse_trade_form()
        updated = journal.update_trade(tid, symbol, direction, entry, exit_, qty,
                                       fees, notes, entry_dt, exit_dt)
        if not updated:
            raise ValueError(f"Сделка #{tid} не найдена")

        journal.set_trade_tags(tid, tag_ids)

        if request.form.get("remove_screenshot") == "1":
            journal.set_screenshot(tid, None)

        screenshot = request.files.get("screenshot")
        if screenshot and screenshot.filename:
            filename = _save_screenshot(screenshot)
            journal.set_screenshot(tid, filename)

        flash(f"✏️ Сделка #{tid} обновлена", "success")
        if is_ajax:
            return jsonify(ok=True)
        return redirect(url_for("index"))
    except Exception as e:
        if is_ajax:
            return jsonify(ok=False, error=str(e)), 400
        flash(f"❌ Ошибка: {e}", "error")
        return redirect(url_for("index"))


@app.route("/screenshot/<int:tid>")
def screenshot(tid):
    trade = journal.get_trade(tid)
    if not trade or not trade.get("screenshot"):
        abort(404)
    path = os.path.join(UPLOAD_DIR, trade["screenshot"])
    if not os.path.exists(path):
        abort(404)
    return send_file(path, max_age=0)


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
                "quantity", "entry_date", "exit_date", "fees", "pnl",
                "tags", "notes"])
    for t in trades:
        tags_str = ", ".join(f"{tg['category']}:{tg['name']}" for tg in t.get("tags", []))
        w.writerow([t["id"], t["symbol"], t["direction"],
                    t["entry_price"], t["exit_price"], t["quantity"],
                    t["entry_date"], t["exit_date"], t["fees"],
                    round(t["pnl"], 2), tags_str, t["notes"]])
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


# ================= ТЭГИ =================
@app.route("/tags/add", methods=["POST"])
def tag_add():
    try:
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        if not name:
            raise ValueError("Укажите название тэга")
        if category not in TAG_CATEGORIES:
            raise ValueError("Недопустимая категория")
        journal.add_tag(name, category, description)
        flash(f"✅ Тэг «{name}» добавлен", "success")
    except Exception as e:
        flash(f"❌ Ошибка добавления тэга: {e}", "error")
    return redirect(url_for("index", tab="settings", manage_tags=1))


@app.route("/tags/edit/<int:tid>", methods=["POST"])
def tag_edit(tid):
    try:
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        if not name:
            raise ValueError("Укажите название тэга")
        if category not in TAG_CATEGORIES:
            raise ValueError("Недопустимая категория")
        updated = journal.update_tag(tid, name, category, description)
        if not updated:
            raise ValueError("Тэг не найден")
        flash(f"✏️ Тэг «{name}» обновлён", "success")
    except Exception as e:
        flash(f"❌ Ошибка изменения тэга: {e}", "error")
    return redirect(url_for("index", tab="settings", manage_tags=1))


@app.route("/tags/delete/<int:tid>", methods=["POST"])
def tag_delete(tid):
    try:
        if journal.delete_tag(tid):
            flash("🗑 Тэг удалён", "success")
        else:
            flash("❌ Тэг не найден", "error")
    except Exception as e:
        flash(f"❌ Ошибка удаления тэга: {e}", "error")
    return redirect(url_for("index", tab="settings", manage_tags=1))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)