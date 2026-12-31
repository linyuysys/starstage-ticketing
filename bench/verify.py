#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星幕票务 Plus 秒杀压测 - 结果核对脚本（只用 Python 标准库 + 本机 mysql 客户端）

做了什么：
  1. 等消息消费完（默认 15 秒）
  2. 用第一个用户的 token 调一次对账接口 /voucher-order/reconciliation/task/all
  3. 直连物理分片库核对：订单数、去重用户数、库存、路由表、对账日志、对账状态、回滚失败表
  4. 直连 Redis（极简 RESP 客户端）核对：库存副本、已购人数、流水条数
  5. 输出 PASS / WARN / FAIL 结论，并把报告写到 bench/out/verify_report.txt

用法：
  python bench/verify.py
  python bench/verify.py --settle-seconds 20 --skip-reconcile
  python bench/verify.py --mysql-bin "E:/Mysql8.0/mysql-8.0.34-winx64/bin/mysql.exe"
"""
import argparse
import csv
import json
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

STATUS_MAP = {1: "待处理", 2: "异常", 3: "不一致", 4: "一致"}
LOG_TYPE_MAP = {-1: "扣减", 1: "恢复"}
BIZ_TYPE_MAP = {1: "创建订单成功", 2: "创建订单超时", 3: "创建订单失败"}


# ----------------------------------------------------------------------------
# 极简 RESP（读 Redis 状态）
# ----------------------------------------------------------------------------
class MiniRedis:
    def __init__(self, host, port, timeout=3.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.f = self.sock.makefile("rwb")

    def close(self):
        try:
            self.f.close()
            self.sock.close()
        except Exception:
            pass

    def _encode(self, *args):
        parts = [b"*%d\r\n" % len(args)]
        for a in args:
            b = a.encode("utf-8") if isinstance(a, str) else str(a).encode("utf-8")
            parts.append(b"$%d\r\n" % len(b))
            parts.append(b + b"\r\n")
        return b"".join(parts)

    def _read(self):
        line = self.f.readline()
        if not line:
            raise ConnectionError("Redis 连接已关闭")
        prefix, rest = line[:1], line[1:-2]
        if prefix == b"+":
            return rest.decode("utf-8", "replace")
        if prefix == b"-":
            raise RuntimeError("Redis 错误: " + rest.decode("utf-8", "replace"))
        if prefix == b":":
            return int(rest)
        if prefix == b"$":
            n = int(rest)
            if n == -1:
                return None
            data = self.f.read(n + 2)
            return data[:-2].decode("utf-8", "replace")
        if prefix == b"*":
            n = int(rest)
            if n == -1:
                return None
            return [self._read() for _ in range(n)]
        raise RuntimeError("无法解析 Redis 响应: %r" % line)

    def cmd(self, *args):
        self.f.write(self._encode(*args))
        self.f.flush()
        return self._read()


# ----------------------------------------------------------------------------
# HTTP（调用对账接口）
# ----------------------------------------------------------------------------
def http_json(base_url, method, path, body=None, headers=None, timeout=120):
    import urllib.error
    import urllib.request
    url = base_url.rstrip("/") + path
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        raise RuntimeError("HTTP %s %s -> %s: %s" % (method, path, e.code, raw[:200]))
    except urllib.error.URLError as e:
        raise RuntimeError("无法连接 %s: %s" % (url, e.reason))


# ----------------------------------------------------------------------------
# MySQL（走本机 mysql 命令行，直连物理分片）
# ----------------------------------------------------------------------------
class MysqlCli:
    def __init__(self, binary, host, port, user, password):
        self.binary = binary
        self.host = host
        self.port = str(port)
        self.user = user
        self.password = password

    def available(self):
        return shutil.which(self.binary) is not None or Path(self.binary).exists()

    def query(self, sql):
        cmd = [
            self.binary, "-h", self.host, "-P", self.port, "-u", self.user,
            "-p%s" % self.password, "-N", "-B", "--default-character-set=utf8mb4",
            "-e", sql,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError("mysql 执行失败：%s\nSQL: %s" % ((proc.stderr or "").strip()[:400], sql))
        rows = []
        for line in (proc.stdout or "").splitlines():
            if not line.strip():
                continue
            rows.append(line.split("\t"))
        return rows

    def scalar(self, sql):
        rows = self.query(sql)
        if not rows or not rows[0]:
            return None
        return rows[0][0]


# ----------------------------------------------------------------------------
def table_exists(cli, db, table):
    rows = cli.query(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='%s' AND table_name='%s'" % (db, table)
    )
    return rows and rows[0][0] == "1"


def main():
    parser = argparse.ArgumentParser(description="星幕票务 Plus 秒杀压测结果核对")
    parser.add_argument("--config", default=str(Path(__file__).resolve().parent / "out" / "bench_config.json"))
    parser.add_argument("--settle-seconds", type=int, default=15, help="等待消费落库的秒数，默认 15")
    parser.add_argument("--skip-reconcile", action="store_true", help="跳过调用对账接口")
    parser.add_argument("--mysql-bin", default="mysql", help="mysql 可执行文件，默认走 PATH")
    parser.add_argument("--mysql-host", default="127.0.0.1")
    parser.add_argument("--mysql-port", type=int, default=3306)
    parser.add_argument("--mysql-user", default="root")
    parser.add_argument("--mysql-password", default="root")
    parser.add_argument("--redis-host", default="127.0.0.1")
    parser.add_argument("--redis-port", type=int, default=6379)
    parser.add_argument("--no-redis", action="store_true")
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--out-file", default=str(Path(__file__).resolve().parent / "out" / "verify_report.txt"))
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        print("[失败] 找不到 %s，请先运行 bench/prepare.py" % cfg_path)
        sys.exit(1)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    voucher_id = int(cfg["voucherId"])
    stock_expected = int(cfg.get("stock", 0))
    base_url = cfg.get("baseUrl", "http://localhost:8085")
    users_csv = Path(cfg["usersCsv"])
    prefix = cfg.get("redisPrefix", "starstage")
    lines = []

    def log(s=""):
        print(s)
        lines.append(s)

    log("================ 秒杀压测核对报告 ================")
    log("核对时间: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log("应用地址: %s" % base_url)
    log("券号: %s    期望库存: %s    用户 CSV: %s" % (voucher_id, stock_expected, users_csv))

    # 读取第一个用户 token（对账接口需要登录态）
    first_token = None
    if users_csv.exists():
        with users_csv.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                first_token = (row.get("token") or "").strip()
                if first_token:
                    break

    # 1) 等消费、调对账
    if args.settle_seconds > 0:
        log("等待 %d 秒让 Kafka 消费落库..." % args.settle_seconds)
        time.sleep(args.settle_seconds)

    if not args.skip_reconcile and first_token:
        try:
            res = http_json(
                base_url, "POST", "/voucher-order/reconciliation/task/all",
                headers={"authorization": first_token}, timeout=180,
            )
            log("已触发对账接口 /voucher-order/reconciliation/task/all -> success=%s errorMsg=%s"
                % (res.get("success"), res.get("errorMsg")))
        except Exception as e:
            log("[警告] 调用对账接口失败：%s" % e)
        time.sleep(1)
    elif not args.skip_reconcile:
        log("[警告] users.csv 没有可用 token，跳过对账接口调用")

    # 2) 数据库核对
    db = {}
    db_ok = not args.no_db
    cli = MysqlCli(args.mysql_bin, args.mysql_host, args.mysql_port, args.mysql_user, args.mysql_password)
    if db_ok and not cli.available():
        log("[警告] 找不到 mysql 客户端（%s），跳过数据库核对；可加 --mysql-bin 指定完整路径" % args.mysql_bin)
        db_ok = False

    if db_ok:
        try:
            dbname = voucher_id % 2
            tbl1 = (voucher_id // 2) % 2
            log("")
            log("[数据库核对]（直连物理分片，券号 %s -> 库 starstage_%s 表 tb_seckill_voucher_%s）" % (voucher_id, dbname, tbl1))
            rows = cli.query(
                "SELECT stock, init_stock FROM starstage_%s.tb_seckill_voucher_%s WHERE voucher_id=%s"
                % (dbname, tbl1, voucher_id)
            )
            if not rows:
                log("[警告] 在物理分片里没查到券记录：starstage_%s.tb_seckill_voucher_%s voucher_id=%s"
                    % (dbname, tbl1, voucher_id))
            else:
                db["stock"] = int(rows[0][0])
                db["init_stock"] = int(rows[0][1])
                log("秒杀券库存: stock=%s, init_stock=%s" % (db["stock"], db["init_stock"]))

            tables = []
            for d in (0, 1):
                for t in (0, 1):
                    tables.append("starstage_%s.tb_voucher_order_%s" % (d, t))
            union_orders = " UNION ALL ".join(
                "SELECT user_id, status, reconciliation_status FROM %s WHERE voucher_id=%s" % (tb, voucher_id)
                for tb in tables
            )
            r = cli.query(
                "SELECT COUNT(*), SUM(status=1), SUM(status=2), COUNT(DISTINCT CASE WHEN status=1 THEN user_id END) FROM (%s) x"
                % union_orders
            )[0]
            db["orders"] = int(r[0] or 0)
            db["normal_orders"] = int(r[1] or 0)
            db["cancelled_orders"] = int(r[2] or 0)
            db["normal_users"] = int(r[3] or 0)
            log("订单总数: %s（正常=%s，已取消=%s），正常订单去重用户数: %s"
                % (db["orders"], db["normal_orders"], db["cancelled_orders"], db["normal_users"]))

            router_tables = ["starstage_%s.tb_voucher_order_router_%s" % (d, t) for d in (0, 1) for t in (0, 1)]
            union_router = " UNION ALL ".join(
                "SELECT 1 FROM %s WHERE voucher_id=%s" % (tb, voucher_id) for tb in router_tables
            )
            db["router"] = int(cli.scalar("SELECT COUNT(*) FROM (%s) x" % union_router) or 0)
            log("订单路由表记录数: %s" % db["router"])

            logtbls = ["starstage_%s.tb_voucher_reconcile_log_%s" % (d, t) for d in (0, 1) for t in (0, 1)]
            union_logs = " UNION ALL ".join(
                "SELECT log_type, business_type FROM %s WHERE voucher_id=%s" % (tb, voucher_id) for tb in logtbls
            )
            log_rows = cli.query("SELECT log_type, business_type, COUNT(*) FROM (%s) x GROUP BY log_type, business_type" % union_logs)
            db["reconcile_logs"] = sum(int(x[2]) for x in log_rows)
            detail = []
            for x in log_rows:
                ltype = int(x[0]) if x[0] not in (None, "NULL") else -1
                btype = int(x[1]) if x[1] not in (None, "NULL") else -1
                detail.append("%s/%s=%s" % (LOG_TYPE_MAP.get(ltype, ltype), BIZ_TYPE_MAP.get(btype, btype), x[2]))
            log("对账日志记录数: %s（%s）" % (db["reconcile_logs"], "；".join(detail) if detail else "无"))

            status_rows = cli.query(
                "SELECT reconciliation_status, COUNT(*) FROM (%s) x GROUP BY reconciliation_status"
                % " UNION ALL ".join(
                    "SELECT reconciliation_status FROM %s WHERE voucher_id=%s AND status=1" % (tb, voucher_id)
                    for tb in tables
                )
            )
            db["status"] = {}
            for x in status_rows:
                code = int(x[0]) if x[0] not in (None, "NULL") else -1
                db["status"][code] = int(x[1])
            log("正常订单对账状态: %s" % ", ".join(
                "%s(%s)=%s" % (STATUS_MAP.get(k, "未知"), k, v) for k, v in sorted(db["status"].items())
            ))

            rf = 0
            if table_exists(cli, "starstage_0", "tb_rollback_failure_log"):
                rfv = cli.scalar(
                    "SELECT COUNT(*) FROM starstage_0.tb_rollback_failure_log WHERE voucher_id=%s" % voucher_id
                )
                rf = int(rfv or 0)
            db["rollback_failures"] = rf
            log("回滚失败记录（本券）: %s" % rf)
        except Exception as e:
            log("[警告] 数据库核对出错：%s" % e)
            db_ok = False

    # 3) Redis 核对
    rd = {}
    redis_ok = not args.no_redis
    if redis_ok:
        try:
            r = MiniRedis(args.redis_host, args.redis_port)
            try:
                stock_key = "%s-seckill:stock:{%s}" % (prefix, voucher_id)
                user_key = "%s-seckill:user:{%s}" % (prefix, voucher_id)
                trace_key = "%s-seckill:trace:log:{%s}" % (prefix, voucher_id)
                rd["stock"] = r.cmd("GET", stock_key)
                rd["bought"] = r.cmd("SCARD", user_key)
                rd["traces"] = r.cmd("HLEN", trace_key)
                rd["stock_key"] = stock_key
                log("")
                log("[Redis 核对]")
                if rd["stock"] is None:
                    log("%s 不存在（可能被回滚/对账删过，下次请求会从 DB 重载，属预期行为）" % stock_key)
                else:
                    log("%s = %s" % (stock_key, rd["stock"]))
                log("%s 已购人数 SCARD = %s" % (user_key, rd["bought"]))
                log("%s 流水条数 HLEN = %s" % (trace_key, rd["traces"]))
            finally:
                r.close()
        except Exception as e:
            log("[警告] Redis 核对失败：%s" % e)
            redis_ok = False

    # 4) 结论
    log("")
    log("[结论]")
    pass_count = 0
    fail_count = 0

    def verdict(cond, msg_pass, msg_fail, level="FAIL"):
        nonlocal pass_count, fail_count
        if cond:
            pass_count += 1
            log("PASS  " + msg_pass)
        elif level == "WARN":
            log("WARN  " + msg_fail)
        else:
            fail_count += 1
            log("FAIL  " + msg_fail)

    if db_ok and "stock" in db and "orders" in db:
        verdict(db["stock"] >= 0 and db["normal_orders"] <= db["init_stock"],
                "不超卖：订单 %s <= 初始库存 %s，DB 库存 %s >= 0" % (db["normal_orders"], db["init_stock"], db["stock"]),
                "疑似超卖：订单 %s / 初始库存 %s / DB 库存 %s" % (db["normal_orders"], db["init_stock"], db["stock"]))
        verdict(db["normal_orders"] == db["normal_users"],
                "一人一单：正常订单 %s == 去重用户 %s" % (db["normal_orders"], db["normal_users"]),
                "一人多单/重复：正常订单 %s != 去重用户 %s" % (db["normal_orders"], db["normal_users"]))
        verdict(db["init_stock"] - db["stock"] == db["normal_orders"],
                "库存守恒：init_stock(%s) - stock(%s) == 订单数(%s)" % (db["init_stock"], db["stock"], db["normal_orders"]),
                "库存不守恒：init_stock(%s) - stock(%s) != 订单数(%s)" % (db["init_stock"], db["stock"], db["normal_orders"]))
        verdict(db.get("router") == db["normal_orders"],
                "路由表完整：路由记录 %s == 订单数 %s" % (db.get("router"), db["normal_orders"]),
                "路由表不一致：记录 %s != 订单数 %s" % (db.get("router"), db["normal_orders"]))
        abnormal = sum(v for k, v in db.get("status", {}).items() if k in (1, 2, 3))
        consistent = db.get("status", {}).get(4, 0)
        verdict(abnormal == 0 and consistent == db["normal_orders"],
                "对账状态全部一致：一致(4)=%s" % consistent,
                "对账状态异常：一致(4)=%s，待处理/异常/不一致=%s" % (consistent, abnormal),
                level="FAIL")
        verdict(db.get("rollback_failures", 0) == 0,
                "无回滚失败记录",
                "有 %s 条回滚失败记录，请查看 tb_rollback_failure_log" % db.get("rollback_failures", 0),
                level="WARN")
        if db.get("stock") == 0 and db["normal_orders"] == db["init_stock"]:
            log("INFO  券已售罄：订单数 == 初始库存，符合‘N 人抢 M 张券’预期")
        elif db["normal_orders"] < db["init_stock"]:
            log("INFO  订单数 %s < 初始库存 %s：可能有部分用户未抢（并发/限流/失败回滚），请结合 JMeter 结果判断"
                % (db["normal_orders"], db["init_stock"]))
    else:
        log("SKIP  数据库核对未完成（可加 --mysql-bin 指定 mysql 路径后重跑）")

    if redis_ok:
        if rd.get("stock") is not None and db_ok and "stock" in db:
            verdict(int(rd["stock"]) == db["stock"],
                    "Redis 库存 == DB 库存（%s）" % rd["stock"],
                    "Redis 库存 %s != DB 库存 %s（若无在途消息，说明存在不一致，可再跑一次对账）" % (rd["stock"], db["stock"]),
                    level="WARN")
        if db_ok and "normal_orders" in db:
            verdict(rd.get("bought") == db["normal_orders"],
                    "Redis 已购人数 %s == 正常订单数 %s" % (rd.get("bought"), db["normal_orders"]),
                    "Redis 已购人数 %s != 正常订单数 %s" % (rd.get("bought"), db["normal_orders"]),
                    level="WARN")
        log("INFO  Redis 流水条数 %s（含扣减与回滚流水，一般 >= 正常订单数）" % rd.get("traces"))

    log("")
    log("汇总: PASS=%d, FAIL=%d" % (pass_count, fail_count))

    out_file = Path(args.out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n报告已写入: %s" % out_file)
    sys.exit(1 if fail_count else 0)


if __name__ == "__main__":
    main()
