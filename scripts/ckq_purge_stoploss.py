"""清扫 dry-run/实盘累积的“已撤销”止损订单行（只删 canceled，保留 open 与已成交）。
用法: python ckq_purge_stoploss.py <sqlite_path> [--minutes 10]
安全: 只 DELETE ft_order_side='stoploss' AND status='canceled' AND order_date < cutoff
"""
import sqlite3, sys, datetime, os

db = sys.argv[1]
minutes = 10
if "--minutes" in sys.argv:
    minutes = int(sys.argv[sys.argv.index("--minutes") + 1])
cut = (datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
c = sqlite3.connect(db, timeout=30)
c.execute("PRAGMA busy_timeout=30000")
before = c.execute("select count(*) from orders").fetchone()[0]
n = c.execute("delete from orders where ft_order_side='stoploss' and status='canceled' and order_date < ?", (cut,)).rowcount
c.commit()
after = c.execute("select count(*) from orders").fetchone()[0]
print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] purged={n} orders {before}->{after}")
c.close()
