#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星幕票务 Plus 秒杀压测 - 数据准备脚本（只用 Python 标准库，无需 pip 安装）

做三件事：
  1. 体检：检查应用 /actuator/health、Redis、Kafka 端口是否可达
  2. 通过接口新建一张"压测专用秒杀券"（已开始、2 天后结束、无会员门槛、库存可指定）
  3. 通过 /user/code + /user/login 批量注册/登录 N 个用户，生成 users.csv

产物（默认在 bench/out/）：
  users.csv          给 JMeter 的 CSV Data Set Config 用（两列：token,phone，带表头）
  bench_config.json  券号、库存、用户数、路径等，供 verify.py 使用

用法示例：
  python bench/prepare.py --users 300 --stock 100
  python bench/prepare.py --users 300 --stock 100 --voucher-id 12   # 复用已有券，不新建
"""
import argparse
import csv
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------
class MiniRedis:
    """极简 RESP 客户端，只用于 PING / GET / SCARD / HLEN，避免依赖 redis-py。"""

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
            raise RuntimeError("Redis 返回错误: " + rest.decode("utf-8", "replace"))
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


def http_json(base_url, method, path, body=None, headers=None, timeout=20):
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
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        raise RuntimeError(
            "HTTP %s %s %s -> HTTP %s: %s" % (method, url, "", e.code, raw[:300])
        )
    except urllib.error.URLError as e:
        raise RuntimeError("无法连接 %s: %s" % (url, e.reason))
    try:
        return json.loads(raw)
    except Exception:
        raise RuntimeError("响应不是 JSON（%s %s）：%s" % (method, url, raw[:200]))


def expect_ok(res, what):
    if not isinstance(res, dict):
        raise RuntimeError("%s 返回格式异常: %r" % (what, res))
    if not res.get("success"):
        raise RuntimeError("%s 失败：%s" % (what, res.get("errorMsg")))
    return res.get("data")


def port_open(host, port, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


# ----------------------------------------------------------------------------
# 步骤 1：体检
# ----------------------------------------------------------------------------
def preflight(base_url, redis_host, redis_port, kafka_host, kafka_port):
    print("== 1/3 环境体检 ==")
    # 1) 应用健康检查
    try:
        health = http_json(base_url, "GET", "/actuator/health", timeout=5)
        status = health.get("status") if isinstance(health, dict) else health
        ok = str(status).upper() == "UP"
        print("  应用 %s /actuator/health -> %s" % (base_url, status))
        if not ok:
            raise RuntimeError("应用健康检查不是 UP: %r" % (health,))
    except Exception as e:
        raise RuntimeError(
            "应用不可用（%s）。请先启动 starstage-core-service（建议带 --spring.profiles.active=bench）：\n  %s"
            % (e, e)
        )

    # 2) Redis
    redis_ok = port_open(redis_host, redis_port)
    print("  Redis %s:%s -> %s" % (redis_host, redis_port, "可达" if redis_ok else "不可达"))
    if not redis_ok:
        raise RuntimeError("Redis 连不上，请先启动 Redis（127.0.0.1:6379）")

    # 3) Kafka（只检查端口，不强制失败）
    kafka_ok = port_open(kafka_host, kafka_port)
    print("  Kafka %s:%s -> %s" % (kafka_host, kafka_port, "可达" if kafka_ok else "不可达"))
    if not kafka_ok:
        print("  [警告] Kafka 端口不可达：秒杀消息将无法消费落库，压测结果会全部回滚/超时。")
    return redis_ok, kafka_ok


# ----------------------------------------------------------------------------
# 步骤 2：新建测试券
# ----------------------------------------------------------------------------
def create_test_voucher(base_url, shop_id, stock, redis_host, redis_port, key_prefix):
    print("== 2/3 新建压测专用秒杀券 ==")
    now = datetime.now()
    begin = (now - timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M:%S")
    end = (now + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    body = {
        "shopId": shop_id,
        "title": "压测秒杀券-%s" % now.strftime("%H%M%S"),
        "subTitle": "JMeter 压测专用（自动创建）",
        "rules": "仅供压测，请勿手工购买",
        "payValue": 1,
        "actualValue": 10,
        "type": 1,
        "status": 1,
        "stock": int(stock),
        "beginTime": begin,
        "endTime": end,
        # allowedLevels / minLevel 留空 => 不限制会员等级
    }
    res = http_json(base_url, "POST", "/voucher/seckill", body=body)
    voucher_id = expect_ok(res, "创建秒杀券")
    voucher_id = int(voucher_id)
    print("  已创建秒杀券 voucherId=%s，库存=%s，活动时间 %s ~ %s" % (voucher_id, stock, begin, end))

    # 校验 Redis 预热是否到位（key 带前缀：默认 starstage-seckill:stock:{id}）
    try:
        r = MiniRedis(redis_host, redis_port)
        try:
            stock_key = "%s-seckill:stock:{%s}" % (key_prefix, voucher_id)
            val = r.cmd("GET", stock_key)
            ttl = r.cmd("TTL", stock_key)
            if val is None:
                print("  [警告] Redis 未找到库存 key %s，请确认应用日志与缓存预热逻辑" % stock_key)
            else:
                print("  Redis %s = %s (TTL=%s 秒)" % (stock_key, val, ttl))
        finally:
            r.close()
    except Exception as e:
        print("  [警告] 检查 Redis 库存 key 失败：%s" % e)

    return voucher_id


# ----------------------------------------------------------------------------
# 步骤 3：批量创建/登录用户
# ----------------------------------------------------------------------------
def seed_users(base_url, count, phone_prefix, start_index, out_csv, progress_every=25):
    print("== 3/3 批量登录用户（%d 个）==" % count)
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    failures = []
    for i in range(start_index, start_index + count):
        phone = "%s%08d" % (phone_prefix, i)
        if len(phone) != 11:
            raise RuntimeError("手机号长度不对：%s（phone_prefix 应为 3 位数字）" % phone)
        token = None
        last_err = None
        for attempt in range(3):
            try:
                # 1) 获取验证码：本项目 /user/code 的 data 就是验证码（不真发短信）
                code = expect_ok(
                    http_json(base_url, "POST", "/user/code?phone=%s" % phone), "获取验证码"
                )
                # 2) 登录：新手机号会自动注册
                token = expect_ok(
                    http_json(
                        base_url,
                        "POST",
                        "/user/login",
                        body={"phone": phone, "code": str(code)},
                    ),
                    "登录",
                )
                break
            except Exception as e:
                last_err = e
                time.sleep(0.3)
        if not token:
            failures.append((phone, str(last_err)))
            continue
        rows.append((token, phone))
        if len(rows) % progress_every == 0 or len(rows) == count:
            print("  已准备 %d / %d 个用户" % (len(rows), count))

    # 写 CSV（带表头，JMeter 配置 ignoreFirstLine=true）
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["token", "phone"])
        w.writerows(rows)
    print("  已写入 %s（%d 行数据）" % (out_csv, len(rows)))
    if failures:
        print("  [警告] 有 %d 个用户准备失败，示例：%s" % (len(failures), failures[:3]))
        if not rows:
            raise RuntimeError("没有成功准备任何用户，请检查登录接口与数据库")
    return rows


# ----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="星幕票务 Plus 秒杀压测数据准备")
    parser.add_argument("--base-url", default="http://localhost:8085", help="应用地址，默认 http://localhost:8085")
    parser.add_argument("--users", type=int, default=300, help="准备的测试用户数量（不同用户），默认 300")
    parser.add_argument("--stock", type=int, default=100, help="新建测试券的库存，默认 100")
    parser.add_argument("--shop-id", type=int, default=1, help="券所属店铺 id，默认 1")
    parser.add_argument("--voucher-id", type=int, default=0, help="复用已存在的券号（>0 时不再新建券）")
    parser.add_argument("--phone-prefix", default="139", help="测试手机号前缀（3 位，默认 139）")
    parser.add_argument("--start-index", type=int, default=1, help="手机号序号起始，默认 1")
    parser.add_argument("--skip-users", action="store_true", help="跳过用户准备，复用已有 users.csv")
    parser.add_argument("--redis-host", default="127.0.0.1")
    parser.add_argument("--redis-port", type=int, default=6379)
    parser.add_argument("--kafka-host", default="127.0.0.1")
    parser.add_argument("--kafka-port", type=int, default=9092)
    parser.add_argument("--redis-key-prefix", default="starstage", help="Redis key 前缀（prefix.distinction.name），默认 starstage")
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parent / "out"), help="输出目录，默认 bench/out")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    users_csv = out_dir / "users.csv"
    config_path = out_dir / "bench_config.json"

    print("压测准备开始：base=%s users=%d stock=%d" % (args.base_url, args.users, args.stock))

    preflight(args.base_url, args.redis_host, args.redis_port, args.kafka_host, args.kafka_port)

    if args.voucher_id > 0:
        voucher_id = args.voucher_id
        print("== 2/3 复用已有券 voucherId=%s ==" % voucher_id)
    else:
        voucher_id = create_test_voucher(
            args.base_url, args.shop_id, args.stock,
            args.redis_host, args.redis_port, args.redis_key_prefix,
        )

    if args.skip_users and users_csv.exists():
        print("== 3/3 跳过用户准备，复用 %s ==" % users_csv)
        with users_csv.open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            row_count = sum(1 for _ in reader)
    else:
        rows = seed_users(args.base_url, args.users, args.phone_prefix, args.start_index, users_csv)
        row_count = len(rows)

    cfg = {
        "baseUrl": args.base_url,
        "voucherId": voucher_id,
        "stock": args.stock,
        "userCount": row_count,
        "createdAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "usersCsv": str(users_csv.resolve()),
        "redisPrefix": args.redis_key_prefix,
        "redis": "%s:%s" % (args.redis_host, args.redis_port),
    }
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    bench_dir = Path(__file__).resolve().parent
    jmx = (bench_dir / "jmeter" / "seckill_bench.jmx").resolve()
    print("\n================ 准备完成 ================")
    print("券号 voucherId = %s   测试用户 = %d   用户 CSV = %s" % (voucher_id, row_count, users_csv))
    print("配置已写入 %s" % config_path)
    print("\n下一步（在项目根目录执行；JMeter 已装到 E:\\Tools\\apache-jmeter-5.6.3）：")
    print("  \"E:\\Tools\\apache-jmeter-5.6.3\\bin\\jmeter.bat\" -n -t \"%s\" -l \"%s\" -e -o \"%s\" -JvoucherId=%s -Jthreads=%d -Jramp=0 -Jloops=1 -JusersCsv=\"%s\"" % (
        jmx, out_dir / "result.jtl", out_dir / "report", voucher_id, row_count, users_csv.resolve()))
    print("（Git Bash 下把上面的 jmeter.bat 路径写成 /e/Tools/apache-jmeter-5.6.3/bin/jmeter.bat 即可）")
    print("压测跑完后，等约 15 秒再执行：")
    print("  python \"%s\"" % (bench_dir / "verify.py").resolve())
    print("==========================================")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("\n[失败] %s" % exc)
        sys.exit(1)
