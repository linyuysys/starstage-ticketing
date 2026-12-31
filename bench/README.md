# 秒杀压测工具包（bench）

给自己项目测出能写进简历的数字：**超卖 0 / 重复订单 0 / 库存守恒 / 对账一致 / P95 / QPS**。

## 已经帮你准备好的东西

| 文件 | 作用 |
|---|---|
| `bench/prepare.py` | 体检（应用/Redis/Kafka）→ 新建测试秒杀券 → 批量注册登录 300 个用户 → 生成 `out/users.csv` 与 `out/bench_config.json` |
| `bench/jmeter/seckill_bench.jmx` | JMeter 测试计划：每个线程=1 个用户，先领令牌再抢购，含 token 提取 |
| `bench/verify.py` | 压测后核对：触发对账 → 查 MySQL 分片 + Redis → 输出 PASS/FAIL 报告 `out/verify_report.txt` |
| `starstage-core-service/src/main/resources/application-bench.yml` | 压测 profile：限流白名单、关 SQL 打印、降日志级别、开 HTTP 直方图 |
| `shardingsphere.yaml` | `sql-show` 已改为 `false`（压测时不打印每条 SQL；要调试改回 `true`） |
| JMeter 5.6.3 | 已下载并解压到 `E:\Tools\apache-jmeter-5.6.3`（`bin\jmeter.bat`） |

> ⚠️ 所有配置变更只影响本机；压测完想恢复：`shardingsphere.yaml` 的 `sql-show` 改回 `true`，启动时不要带 `bench` profile 即可。

---

## 第一步：启动依赖与应用

1. MySQL（两个库 `starstage_0`、`starstage_1`）、Redis（6379）、Kafka（9092）都已启动。
2. 用 **bench profile** 启动 `starstage-core-service`：
   - IDEA：Run Configuration → Active profiles 填 `bench`；
   - 或命令行加 `--spring.profiles.active=bench`；
   - 启动后访问 `http://localhost:8085/actuator/health` 应返回 `UP`。
3. 不激活 bench profile 的话，默认限流（IP 5 秒 3 次）会把 300 并发全部拦掉。

## 第二步：准备测试数据

在项目根目录执行（用你机器上能跑 Python 3 的解释器即可，比如 `python` 或
`C:\Users\lin\.workbuddy\binaries\python\versions\3.13.12\python.exe`）：

```bash
python bench/prepare.py --users 300 --stock 100
```

它会依次输出：

1. 应用健康检查、Redis/Kafka 端口；
2. 新建一张券（已开始、2 天后结束、无会员门槛、库存 100）并打印 `voucherId`，同时确认 Redis 库存 key 已预热；
3. 批量走 `/user/code` → `/user/login` 注册登录 300 个用户（手机号 `13900000001` 起，重复执行没关系），生成 `bench/out/users.csv`；
4. 打印下一步的 JMeter 命令（含你本次的 `voucherId` 和 CSV 绝对路径）。

> 每次压测建议重新跑一次 `prepare.py`（会新建一张干净券，避免上次数据干扰）。手机号会复用，已存在就当作老用户登录，不影响。

## 第三步：用 JMeter 跑压测

命令行跑（把 `prepare.py` 打印出来的命令复制过来，路径替换即可）：

```bat
"E:\Tools\apache-jmeter-5.6.3\bin\jmeter.bat" -n -t "E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\jmeter\seckill_bench.jmx" -l "E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\out\result.jtl" -e -o "E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\out\report" -JvoucherId=<券号> -Jthreads=300 -Jramp=0 -Jloops=1 -JusersCsv="E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\out\users.csv"
```

（Git Bash 里把 `jmeter.bat` 路径换成 `/e/Tools/apache-jmeter-5.6.3/bin/jmeter.bat`，路径用 `/e/...` 或引号包起来都可以。）

参数说明（都可以用 `-J` 覆盖，括号里是默认值）：

| 参数 | 含义 |
|---|---|
| `voucherId` (1) | 测试券号，用 prepare 打印的那个 |
| `threads` (300) | 并发线程数 = 并发用户数；≤ users.csv 行数（否则会复用 token） |
| `ramp` (0) | 启动爬坡秒数；0=同一瞬间一起发 |
| `loops` (1) | 每个线程跑几轮；1=每个用户只抢一次（最贴近秒杀） |
| `usersCsv` (users.csv) | 用户 CSV 绝对路径 |
| `host` / `port` (localhost / 8085) | 应用地址 |

跑完打开 `bench/out/report/index.html` 看 Dashboard：

- 选 `02_seckill` 看：`Samples`（请求数）、`Average`、`95th pct`（P95）、`99th pct`、`Throughput`（吞吐）；
- `01_issue_token` 是领令牌接口的耗时；
- **注意 Error% 的口径**：业务失败（库存不足/已领取）也是 HTTP 200，不算 JMeter 的 Error；所以 Error% 正常应接近 0（除非网络/应用异常）。成功/失败分布以 `verify.py` 查库为准。

> 用 GUI 调试：双击 `jmeter.bat` → File → Open 选 `seckill_bench.jmx`。可在「User Defined Variables / -J 参数」里改，但**正式压测一定用命令行**（`-n`），不要开着界面压。
> 想临时看响应内容：GUI 里在线程组下加 `View Results Tree`，调通后再删掉。

## 第四步：跑结果核对

压测结束后等约 15 秒（让 Kafka 消费完），再执行：

```bash
python bench/verify.py
```

它会：等 15 秒 → 用第一个用户 token 调对账接口 → 直连 MySQL 4 个物理分片和 Redis，输出并保存 `bench/out/verify_report.txt`，包含：

- 订单总数 / 正常 / 取消、去重用户数、秒杀券库存（init_stock、stock）；
- 路由表记录数、对账日志（按类型）、对账状态分布（待处理/异常/不一致/一致）、回滚失败数；
- Redis 库存、已购人数、流水条数；
- 每条结论 `PASS/FAIL`：**不超卖、一人一单、库存守恒、路由表完整、对账全一致、无回滚失败、Redis 与 DB 一致**。

常用参数：`--settle-seconds 20`、`--skip-reconcile`、`--mysql-bin "E:/Mysql8.0/mysql-8.0.34-winx64/bin/mysql.exe"`（mysql 不在 PATH 时）、`--mysql-password root`（按你实际改）。

> 如果某条 WARN/FAIL，先看报告里对应的数字：
> - 订单数 < 库存：可能不是所有人都抢到（线程数小于库存？或部分请求被限流/失败），看 JMeter 报告；
> - 对账有“异常”：看 `tb_rollback_failure_log` 与 `bench/out/results` 日志；
> - 全 0 订单：检查 Kafka 是否在跑、消费者日志、是否全部超过 10 秒被丢弃（看 `tb_voucher_reconcile_log` 的 TIMEOUT 记录）。

## 第五步：把数字写进简历

从 `report/index.html` 和 `verify_report.txt` 抄这几项：

- 线程数 / 库存 / 用户数
- `02_seckill` 的 Average、95th pct、Throughput
- `verify_report.txt` 的：订单数、去重用户数、超卖 0、重复 0、对账一致 N、回滚失败 0

模板：

> 压测（JMeter，单机部署，100 库存 / 300 个测试用户）：秒杀抢购接口平均耗时 **A ms**、P95 **B ms**、吞吐 **C req/s**；订单 **100** 笔、去重用户 **100**、超卖 **0**、一人多单 **0**、对账异常 **0**、回滚失败 **0**。

（把数字换成你实测的。若想把“缓存命中率 / 布隆拦截次数”也写上，需要给 `queryByVoucherId` 加几个计数器，见之前讨论；当前只有令牌、回滚、缓存广播与默认 HTTP/JVM 指标可从 `/actuator/prometheus` 取。）

> 本次实测结果、环境说明与可直接抄进简历的句子见 `bench/out/RESULT.md`。

## 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 请求全失败、提示“请求过于频繁” | 没启用 bench profile（白名单没加载），或 IP 不是 `127.0.0.1`/`::1`（把实际 IP 加进 `application-bench.yml`） |
| 全部 401 | users.csv 没生成好 / JMeter 没带 `authorization` 头 |
| 大量“令牌校验失败或令牌已失效” | `01_issue_token` 没成功（看响应 `errorMsg`，多为限流或用户不存在），或 `accessToken` 提取失败 |
| 全部“秒杀优惠券未开始/已结束” | 测试券时间不对；重新跑 `prepare.py` 新建券 |
| 接口返回 orderId 但 verify 查不到订单 | Kafka 未启动 / 消费异常 / 消息超过 10s 被丢弃（检查 `tb_voucher_reconcile_log`、控制台日志、`starstage-seckill:trace:log:{id}` 流水） |
| 想看每个请求的响应 | GUI 加 `View Results Tree`（调试用），或看 `report/` 里的统计 |
| sql-show 想恢复 | 改回 `shardingsphere.yaml` 里的 `sql-show: true` |
