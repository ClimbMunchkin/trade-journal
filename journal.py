"""Бизнес-логика: работа со сделками, тэгами и статистикой."""
import os
from datetime import datetime

from psycopg2.extras import RealDictCursor

from config import UPLOAD_DIR
from db import get_conn, wait_for_db, init_db

TAG_CATEGORIES = (
    "Strategy",
    "Setup",
    "Mistake",
    "Exit Reason",
    "Entry Model",
    "Misc",
)


class TradeJournal:
    def __init__(self) -> None:
        wait_for_db()
        init_db()

    # ---------- сделки: запись ----------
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

    def update_trade(self, tid, symbol, direction, entry, exit_, qty,
                     fees=0.0, notes="", entry_date=None, exit_date=None):
        entry_date = entry_date or datetime.now()
        exit_date = exit_date or datetime.now()
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE trades
                    SET symbol=%s, direction=%s, entry_price=%s, exit_price=%s,
                        quantity=%s, entry_date=%s, exit_date=%s, fees=%s, notes=%s
                    WHERE id=%s
                """, (symbol.upper(), direction, entry, exit_, qty,
                      entry_date, exit_date, fees, notes, tid))
                return cur.rowcount

    def delete_trade(self, tid):
        trade = self.get_trade(tid)
        if not trade:
            return 0
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM trades WHERE id = %s", (tid,))
                rc = cur.rowcount
        if trade.get("screenshot"):
            self._delete_file(trade["screenshot"])
        return rc

    # ---------- скриншоты ----------
    def set_screenshot(self, tid, filename):
        """filename=None — очистить скриншот. Старый файл удаляется."""
        trade = self.get_trade(tid)
        old = trade.get("screenshot") if trade else None
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE trades SET screenshot = %s WHERE id = %s",
                            (filename, tid))
                rc = cur.rowcount
        if old and old != filename:
            self._delete_file(old)
        return rc

    @staticmethod
    def _delete_file(filename):
        path = os.path.join(UPLOAD_DIR, filename)
        try:
            os.remove(path)
        except OSError:
            pass

    # ---------- тэги ----------
    def list_tags(self):
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT * FROM tags
                    ORDER BY
                        CASE category
                            WHEN 'Strategy'    THEN 1
                            WHEN 'Setup'       THEN 2
                            WHEN 'Mistake'     THEN 3
                            WHEN 'Exit Reason' THEN 4
                            WHEN 'Entry Model' THEN 5
                            ELSE 6
                        END,
                        name
                """)
                return cur.fetchall()

    def add_tag(self, name, category, description=""):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO tags (name, category, description)
                    VALUES (%s, %s, %s)
                    RETURNING id
                """, (name.strip(), category, description.strip()))
                return cur.fetchone()[0]

    def update_tag(self, tid, name, category, description=""):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE tags
                    SET name=%s, category=%s, description=%s
                    WHERE id=%s
                """, (name.strip(), category, description.strip(), tid))
                return cur.rowcount

    def delete_tag(self, tid):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM tags WHERE id = %s", (tid,))
                return cur.rowcount

    def set_trade_tags(self, trade_id, tag_ids):
        """Полностью заменяет набор тэгов сделки."""
        tag_ids = [int(x) for x in tag_ids]
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM trade_tags WHERE trade_id = %s", (trade_id,))
                for tag_id in tag_ids:
                    cur.execute("""
                        INSERT INTO trade_tags (trade_id, tag_id)
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                    """, (trade_id, tag_id))

    def _load_tags_for_trades(self, trades):
        """Добавляет в каждый trade поля tags и tag_ids."""
        if not trades:
            return
        ids = [t["id"] for t in trades]
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT tt.trade_id, tg.id, tg.name, tg.category, tg.description
                    FROM trade_tags tt
                    JOIN tags tg ON tg.id = tt.tag_id
                    WHERE tt.trade_id = ANY(%s)
                    ORDER BY
                        CASE tg.category
                            WHEN 'Strategy'    THEN 1
                            WHEN 'Setup'       THEN 2
                            WHEN 'Mistake'     THEN 3
                            WHEN 'Exit Reason' THEN 4
                            WHEN 'Entry Model' THEN 5
                            ELSE 6
                        END,
                        tg.name
                """, (ids,))
                rows = cur.fetchall()
        by_trade = {i: [] for i in ids}
        for r in rows:
            by_trade[r["trade_id"]].append({
                "id": r["id"],
                "name": r["name"],
                "category": r["category"],
                "description": r["description"],
            })
        for t in trades:
            t["tags"] = by_trade[t["id"]]
            t["tag_ids"] = [tg["id"] for tg in t["tags"]]

    # ---------- сделки: чтение ----------
    def get_trade(self, tid):
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM trades WHERE id = %s", (tid,))
                trade = cur.fetchone()
        if trade:
            self._load_tags_for_trades([trade])
        return trade

    def list_trades(self):
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM trades ORDER BY id")
                rows = cur.fetchall()
        for r in rows:
            r["pnl"] = self._pnl(r["direction"], r["entry_price"],
                                 r["exit_price"], r["quantity"], r["fees"])
            if r.get("screenshot"):
                path = os.path.join(UPLOAD_DIR, r["screenshot"])
                try:
                    r["screenshot_ver"] = int(os.path.getmtime(path))
                except OSError:
                    r["screenshot_ver"] = 0
                    r["screenshot"] = None
            else:
                r["screenshot_ver"] = 0
        self._load_tags_for_trades(rows)
        return rows

    # ---------- расчёты ----------
    @staticmethod
    def _pnl(direction, entry, exit_, qty, fees):
        return ((exit_ - entry) if direction == "LONG" else (entry - exit_)) * qty - fees

    @staticmethod
    def _max_drawdown(trades):
        cum = peak = dd = 0.0
        for t in sorted(trades, key=lambda x: x["exit_date"]):
            cum += t["pnl"]
            peak = max(peak, cum)
            dd = max(dd, peak - cum)
        return dd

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


# Один общий экземпляр на процесс (инициализируется при импорте).
journal = TradeJournal()