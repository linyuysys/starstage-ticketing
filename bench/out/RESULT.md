# 秒杀压测实测结果（2026-12-25，1000 用户 / 库存 200 / 3 轮 + 峰值轮）

## 一、测试环境（本轮）

| 项 | 值 |
|---|---|
| 机器 | 单台 Windows 笔记本（16 GB 内存；MySQL / Redis / Kafka / 应用 / JMeter **全部同机**） |
| 应用 | `starstage-core-service` fat jar，JDK 17，`-Xms256m -Xmx384m`，`--server.port=8085 --spring.profiles.active=bench --server.tomcat.threads.max=200 --server.tomcat.accept-count=2000 --server.tomcat.max-connections=4000` |
| 压测工具 | Apache JMeter 5.6.3（`HEAP="-Xms256m -Xmx512m"`，命令行 `-n`） |
| MySQL | 本机 MySQL 5.7.37（3306），`starstage_0`、`starstage_1` |
| Redis | Redis 5.0.14.1（6379，无密码） |
| Kafka | Kafka 3.9.0 KRaft 单节点（`-Xmx256m`，9092/9093） |
| 测试数据 | **1000 个不同测试用户**（`bench/out/users.csv`，每人只抢一次）；每轮**新建独立券**：库存 **200**、无会员门槛、已开始、2 天后结束 |
| 压测方式 | 每个线程：领令牌 → 凭 accessToken 抢购；**1000 线程、5 秒匀速进入（ramp=5）**、loops=1；先跑 1 轮预热（券 14，不计入），再跑 3 轮正式（券 15 / 16 / 17）取中位数；另跑 1 轮峰值（券 18，1000 用户 1 秒内进入） |
| 说明 | 为适应本机剩余内存很小的限制，降低了各 JVM 堆并把 Tomcat 线程上限设为 200；因此延迟随进入速率变化明显，下面数据如实呈现 |

## 二、3 轮正式压测（券 15 / 16 / 17，已验证）

| 轮次 | 券号 | 领令牌 avg / P95 | 抢购 avg / P95 / P99 | 全部请求耗时 / 注入吞吐 | HTTP 错误 | 核对 |
|---|---|---|---|---|---|---|
| Round 1 | 15 | 16.2 / 132 ms | 43.7 / 214 / 344 ms | 2000 请求 / 4.61 s ≈ 434 req/s | 0 | PASS 8 / FAIL 0 |
| Round 2 | 16 | 6.4 / 17 ms | 16.0 / 54 / 111 ms | 2000 请求 / 4.65 s ≈ 430 req/s | 0 | PASS 8 / FAIL 0 |
| Round 3 | 17 | 7.3 / 36 ms | 20.1 / 94 / 133 ms | 2000 请求 / 4.61 s ≈ 434 req/s | 0 | PASS 8 / FAIL 0 |
| **中位数** | — | **7.3 / 36 ms** | **20.1 / 94 / 133 ms** | **≈ 434 req/s** | **0** | — |

**每轮正确性核对（`bench/verify.py`，三轮完全一致）**：

- 订单 200 笔（正常 200 / 取消 0），去重下单用户 **200**（一人一单，无重复）
- 秒杀券 `stock=0` / `init_stock=200`（不超卖、售罄），库存守恒 `200-0==200`
- 订单路由表 200 条、对账日志 200 条（扣减/创建成功=200）、对账状态**一致(4)=200**
- 回滚失败记录 0；Redis `starstage-seckill:stock:{券}=0`、`SCARD=200`、`HLEN=200`，与 DB 一致

## 三、峰值轮（券 18：1000 用户 1 秒内进入，库存 200）

| 接口 | 请求数 | avg | P95 | P99 | 最大 | HTTP 错误 |
|---|---|---|---|---|---|---|
| 领令牌 | 1000 | 199.4 ms | 384 ms | 423 ms | 484 ms | 0 |
| 抢购 | 1000 | 1790.1 ms | 2878 ms | 2923 ms | 2931 ms | 0 |

- 2000 请求 / 3.57 s ≈ **560 req/s**；核对同样 **PASS 8 / FAIL 0**（200 订单、200 去重用户、对账一致、回滚失败 0）
- 延迟显著升高的原因：瞬间 1000 个用户进入把单机 Tomcat 的 200 个工作线程打满并排队，且所有组件同机竞争 CPU/内存；**结果仍全部正确、无报错**

## 四、预热轮（券 14，不计入统计）

- 领令牌 avg 182.6 / P95 813 ms；抢购 avg 720.7 / P95 1538 ms；0 错误；200 订单、PASS 8 / FAIL 0
- 直观展示 **JIT 预热的影响**：同一脚本冷启动时延迟明显偏高，所以正式结果取预热后的 3 轮

## 五、可直接写进简历的句子

> 压测（JMeter，单机部署；单券库存 200、**1000 个测试用户**、5 秒匀速进入、每用户只抢一次；预热后 3 轮取中位数）：领令牌接口平均 **7.3 ms / P95 36 ms**，秒杀抢购接口平均 **20.1 ms / P95 94 ms / P99 133 ms**，每轮 2000 请求约 4.6 秒完成（约 **434 req/s**），3 轮均 **0 HTTP 错误**；每轮产生订单 200 笔、去重用户 200、超卖 0、一人多单 0、对账全部一致、回滚失败 0。峰值轮（1000 用户 1 秒内进入）仍 0 错误、约 560 req/s、结果一致，抢购 P95 约 2.9 s。

## 六、备注（答辩/面试时主动说明，更显得可信）

1. **“1000 并发”的真实口径**：受这台笔记本内存限制（物理空闲常只有几百 MB），正式轮采用“1000 用户、5 秒内进入”（瞬时在途并发没有把 Tomcat 打满），峰值轮才是“1000 用户、1 秒内进入”，此时 P95 拉高到约 2.9 s。简历写“1000 个测试用户、5 秒匀速进入”最准确，不要写成“1000 并发 QPS 上万”。
2. **注入吞吐 ≠ 系统极限**：434 / 560 req/s 是压测注入的速率，系统在这两档下都没报错、还在轻松承接（正式轮延迟只有 20ms 级），没测出拐点。要找容量上限需要继续加并发/持续时间，并换内存更充裕的机器或分机部署压测端。
3. **环境降配**：本机 16 GB 内存同时跑 WorkBuddy/微信/ChatGPT 等，第一次用 JMeter 2G 堆 + 应用 1G 堆时系统内存耗尽，应用与 Kafka JVM 出现 native OOM 崩溃。最终稳定配置：应用 `-Xmx384m`（Tomcat 线程上限 200）、Kafka `-Xmx256m`、JMeter `-Xmx512m`。若换到正常空闲机器，可把条件放宽重测出更好的数字。
4. **Redis 登录态**：Redis 5 重启会丢登录 token（未做持久化），压测前需要重新跑 `prepare.py --users 1000` 重新登录；或给 Redis 开 AOF/RDB。
5. **之前 300 用户那轮**（2026-12-24，券 9，库存 100，1 秒爬坡）：领令牌 avg 44 / P95 83 ms，抢购 avg 266 / P95 450 / P99 573 ms，整体 647 req/s，同样 8 PASS / 0 FAIL；该组为 300 用户规模，**简历建议使用本轮 3 轮中位数**。

## 七、复跑步骤（当前三件套已关闭，按需重新启动）

```bat
:: Redis 5（6379，无密码）
E:\Tools\redis-5.0.14.1\redis-server.exe E:\Tools\redis-bench\redis.conf

:: Kafka 3.9（KRaft 单节点；Win11 缺 wmic，用这个脚本）
E:\Tools\kafka_2.13-3.9.0\start-kafka.bat

:: 应用（8085，bench profile；本机低内存配置）
cd /d E:\Projects\java\starstage-ticketing\starstage-ticketing
E:\JDK\jdk17\bin\java.exe -Xms256m -Xmx384m -XX:MaxMetaspaceSize=160m -jar starstage-core-service\target\starstage-core-service-0.0.1-SNAPSHOT.jar --server.port=8085 --spring.profiles.active=bench --server.tomcat.threads.max=200 --server.tomcat.accept-count=2000 --server.tomcat.max-connections=4000
```

```bash
# 1) 准备：1000 用户 + 新券（必须 Redis 启动且应用启动后再跑，否则 token 无效）
python bench/prepare.py --users 1000 --stock 200
# 2) 用 bench_config.json 里的 voucherId 跑 JMeter（1000 用户 / 5 秒爬坡）
HEAP="-Xms256m -Xmx512m" "E:\Tools\apache-jmeter-5.6.3\bin\jmeter.bat" -n ^
  -t "E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\jmeter\seckill_bench.jmx" ^
  -l "E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\out\result.jtl" ^
  -e -o "E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\out\report" ^
  -JvoucherId=<券号> -Jthreads=1000 -Jramp=5 -Jloops=1 ^
  -JusersCsv="E:\Projects\java\starstage-ticketing\starstage-ticketing\bench\out\users.csv"
# 3) 下一轮/再测一轮：新建券并复用已登录用户
python bench/prepare.py --skip-users --stock 200
# 4) 等约 15 秒后核对（verify.py 内含 15 秒等待）
python bench/verify.py
```

## 八、产物位置

| 文件 | 内容 |
|---|---|
| `bench/out/rounds/round1..3/` | 三轮正式的 JTL、HTML 报告、核对报告 |
| `bench/out/rounds/peak/` | 峰值轮（券 18）JTL、HTML 报告、核对报告 |
| `bench/out/rounds/warmup/` | 预热轮（券 14）结果 |
| `bench/out/report/index.html`、`bench/out/result.jtl`、`bench/out/verify_report.txt` | 当前主目录 = Round 3（中位数轮）的副本 |
| `bench/out/users.csv` | 1000 个测试用户的 token |
