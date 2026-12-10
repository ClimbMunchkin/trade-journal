import os
import io
import csv
import time
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor
from flask import (
    Flask, request, redirect, url_for, flash,
    render_template_string, Response, get_flashed_messages,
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


# ================= HTML ШАБЛОН =================
TEMPLATE = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>📓 Журнал сделок</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, "Segoe UI", Roboto, sans-serif;
    background: #f4f6f8; color: #222; margin: 0; padding: 24px;
  }
  h1 { margin: 0 0 16px; font-size: 22px; }
  .wrap { max-width: 1280px; margin: 0 auto; }
  .card {
    background: #fff; border-radius: 10px; padding: 20px;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06); margin-bottom: 20px;
  }
  .card h2 { margin: 0 0 14px; font-size: 16px; }
  .flash { padding: 10px 14px; border-radius: 8px; margin-bottom: 12px; font-size: 14px; }
  .flash.success { background: #e6f6ea; color: #1a7f37; }
  .flash.error   { background: #fdecea; color: #c62828; }

  form.add-trade {
    display: grid;
    grid-template-columns: repeat(6, 1fr) auto;
    gap: 10px;
    align-items: end;
  }
  form.add-trade label { font-size: 12px; color: #555; display: block; margin-bottom: 4px; }
  form.add-trade input, form.add-trade select {
    width: 100%; padding: 8px; border: 1px solid #ccc;
    border-radius: 6px; font-size: 14px;
  }
  .btn {
    padding: 9px 16px; border-radius: 6px; border: none;
    cursor: pointer; font-size: 14px; font-weight: 500;
  }
  .btn-primary { background: #1a7f37; color: white; }
  .btn-primary:hover { background: #156029; }
  .btn-danger  { background: #fdecea; color: #c62828; padding: 4px 10px; font-size: 12px; }
  .btn-danger:hover { background: #f9d7d3; }
  .btn-secondary { background: #eef1f4; color: #333; }
  .btn-secondary:hover { background: #dfe4e9; }

  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid #eee; }
  th { background: #fafbfc; font-weight: 600; color: #444; font-size: 12px; }
  tr:hover { background: #fafbfc; }
  .win  { color: #1a7f37; font-weight: 600; }
  .loss { color: #c62828; font-weight: 600; }

  .stats-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 12px;
  }
  .stat {
    background: #f8fafb; border-radius: 8px; padding: 14px 16px;
    border-left: 4px solid #1a7f37;
  }
  .stat.neg { border-left-color: #c62828; }
  .stat .label { font-size: 12px; color: #666; }
  .stat .value { font-size: 18px; font-weight: 700; margin-top: 4px; }
  .actions { display: flex; gap: 8px; margin-bottom: 12px; }
  .empty { color: #888; padding: 30px; text-align: center; }
</style>
</head>
<body>
<div class="wrap">

  <h1>📓 Журнал сделок</h1>

  {% for cat, msg in get_flashed_messages(with_categories=true) %}
    <div class="flash {{ cat }}">{{ msg }}</div>
  {% endfor %}

  <!-- ==== Форма ==== -->
  <div class="card">
    <h2>➕ Добавить сделку</h2>
    <form class="add-trade" method="post" action="{{ url_for('add') }}">
      <div><label>Тикер</label><input name="symbol" required></div>
      <div>
        <label>Направление</label>
        <select name="direction">
          <option value="LONG">LONG</option>
          <option value="SHORT">SHORT</option>
        </select>
      </div>
      <div><label>Цена входа</label><input name="entry_price" required inputmode="decimal"></div>
      <div><label>Цена выхода</label><input name="exit_price" required inputmode="decimal"></div>
      <div><label>Количество</label><input name="quantity" required inputmode="decimal"></div>
      <div><label>Комиссия</label><input name="fees" value="0" inputmode="decimal"></div>
      <button class="btn btn-primary" type="submit">Добавить</button>
      <div><label>Дата входа</label><input name="entry_date" type="datetime-local"></div>
      <div><label>Дата выхода</label><input name="exit_date" type="datetime-local"></div>
      <div style="grid-column: span 4"><label>Заметка</label><input name="notes"></div>
    </form>
  </div>

  <!-- ==== Таблица ==== -->
  <div class="card">
    <div class="actions">
      <a class="btn btn-secondary" href="{{ url_for('export') }}">📤 Экспорт в CSV</a>
      <a class="btn btn-secondary" href="{{ url_for('demo') }}">🧪 Демо-данные</a>
    </div>
    {% if trades %}
    <table>
      <thead>
        <tr>
          <th>ID</th><th>Тикер</th><th>Напр.</th>
          <th>Вход</th><th>Выход</th><th>Кол-во</th>
          <th>Дата</th><th>Комис.</th><th>P&L</th>
          <th>Заметка</th><th></th>
        </tr>
      </thead>
      <tbody>
      {% for t in trades %}
        <tr>
          <td>{{ t.id }}</td>
          <td><b>{{ t.symbol }}</b></td>
          <td>{{ t.direction }}</td>
          <td>{{ '%.2f'|format(t.entry_price) }}</td>
          <td>{{ '%.2f'|format(t.exit_price) }}</td>
          <td>{{ '%.4g'|format(t.quantity) }}</td>
          <td>{{ t.entry_date.strftime('%Y-%m-%d') }}</td>
          <td>{{ '%.2f'|format(t.fees) }}</td>
          <td class="{{ 'win' if t.pnl > 0 else ('loss' if t.pnl < 0 else '') }}">
            {{ '%+.2f'|format(t.pnl) }}
          </td>
          <td style="font-size:12px;color:#666">{{ t.notes }}</td>
          <td>
            <form method="post" action="{{ url_for('delete', tid=t.id) }}"
                  onsubmit="return confirm('Удалить сделку #{{ t.id }}?')">
              <button class="btn btn-danger" type="submit">Удалить</button>
            </form>
          </td>
        </tr>
      {% endfor %}
      </tbody>
    </table>
    {% else %}
      <div class="empty">Сделок пока нет — добавь первую или нажми «Демо-данные».</div>
    {% endif %}
  </div>

  <!-- ==== Статистика ==== -->
  {% if stats.count > 0 %}
  <div class="card">
    <h2>📊 Статистика</h2>
    <div class="stats-grid">
      <div class="stat"><div class="label">Всего сделок</div><div class="value">{{ stats.count }}</div></div>
      <div class="stat"><div class="label">Прибыльных</div><div class="value">{{ stats.wins }}</div></div>
      <div class="stat neg"><div class="label">Убыточных</div><div class="value">{{ stats.losses }}</div></div>
      <div class="stat"><div class="label">Win rate</div><div class="value">{{ '%.2f'|format(stats.win_rate) }}%</div></div>
      <div class="stat {{ 'neg' if stats.total_pnl < 0 else '' }}">
        <div class="label">Общий P&L</div>
        <div class="value">{{ '%+.2f'|format(stats.total_pnl) }}</div>
      </div>
      <div class="stat"><div class="label">Средний P&L</div><div class="value">{{ '%+.2f'|format(stats.avg_pnl) }}</div></div>
      <div class="stat"><div class="label">Средняя прибыль</div><div class="value">{{ '%+.2f'|format(stats.avg_win) }}</div></div>
      <div class="stat neg"><div class="label">Средний убыток</div><div class="value">{{ '%+.2f'|format(stats.avg_loss) }}</div></div>
      <div class="stat">
        <div class="label">Profit factor</div>
        <div class="value">{{ stats.profit_factor_display }}</div>
      </div>
      <div class="stat"><div class="label">Лучшая сделка</div><div class="value">{{ '%+.2f'|format(stats.best) }}</div></div>
      <div class="stat neg"><div class="label">Худшая сделка</div><div class="value">{{ '%+.2f'|format(stats.worst) }}</div></div>
      <div class="stat neg"><div class="label">Макс. просадка</div><div class="value">{{ '%.2f'|format(stats.max_drawdown) }}</div></div>
    </div>
  </div>

  <!-- ==== График ==== -->
  <div class="card">
    <h2>📈 Equity curve</h2>
    <canvas id="equityChart" height="90"></canvas>
  </div>
  <script>
    const equity = {{ equity|tojson }};
    new Chart(document.getElementById('equityChart'), {
      type: 'line',
      data: {
        labels: equity.map((_, i) => i),
        datasets: [{
          label: 'Кумулятивный P&L',
          data: equity,
          borderColor: '#1a7f37',
          backgroundColor: 'rgba(26,127,55,0.12)',
          fill: true,
          tension: 0.2,
          pointRadius: 3,
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } }
      }
    });
  </script>
  {% endif %}

</div>
</body>
</html>
"""


# ================= МАРШРУТЫ =================
@app.route("/")
def index():
    trades = journal.list_trades()
    stats = journal.stats()

    cum = [0.0]
    for t in sorted(trades, key=lambda x: x["exit_date"]):
        cum.append(cum[-1] + t["pnl"])

    # profit_factor = ∞ → готовим строку для отображения (inf нельзя в Jinja)
    if stats["count"] > 0:
        pf = stats["profit_factor"]
        stats["profit_factor_display"] = "∞" if pf == float("inf") else f"{pf:.2f}"
    else:
        stats["profit_factor_display"] = "—"

    return render_template_string(
        TEMPLATE, trades=trades, stats=stats, equity=cum,
        get_flashed_messages=get_flashed_messages,
    )

@app.route("/add", methods=["POST"])
def add():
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
        flash("✅ Сделка добавлена", "success")
    except Exception as e:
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