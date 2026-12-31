# 星幕票务 StarStage · 演出票务与观演社区平台

> Spring Boot 3 多模块单体 · 高并发限时开票（抢票）· 多级缓存 · 分库分表 · 最终一致性

星幕票务是一个演出票务与观演社区平台：用户可以浏览演出与观演攻略，参与热门场次的**限时开票（抢票）**，完成购票与退票，并享受**会员优先购**、**开票提醒订阅**以及攻略点赞、关注、每日打卡等社区能力。

项目的核心在“抢票”这条链路上：**高并发下不超卖、一人一票、Redis 与 MySQL 最终一致**。

---

## 技术栈

| 层次 | 技术 |
|---|---|
| 语言 / 框架 | Java 17、Spring Boot 3.5、MyBatis-Plus |
| 数据层 | MySQL、ShardingSphere-JDBC 5.3（2 库 × 2 表）、Snowflake 主键 |
| 缓存 | Redis（Lua 脚本）、Redisson（可重入锁 / 读写锁 / 公平锁 / RBloomFilter / 延迟队列）、Caffeine（本地缓存） |
| 消息 | Kafka（异步落库、缓存失效广播、DLQ） |
| 观测 / 测试 | Micrometer + Actuator（Prometheus 指标）、JMeter 压测 + Python 核对脚本 |

---

## 核心特性

### 1. 全链路入口流控
- **一次性 accessToken**（默认 30 秒）：先领票、再抢票，校验即作废，防接口被脚本直接刷与重放；
- **Redis Lua 双维限流**：默认令牌桶，可切换滑动窗口；按 IP（默认 5s/3 次）与用户（默认 60s/5 次）限流；
- 支持 IP / 用户白名单、超限临时封禁、按「领令牌 / 抢票」两个场景分别配置阈值。

### 2. 抢票一致性闭环
- **Redis Lua 原子扣减**：一次脚本内完成开票时间窗、票档状态、余票、限购校验，并原子扣减余票、写已购集合与票务流水；
- **Kafka 异步落库**：请求线程立刻返回订单号，消费端幂等落库（消息 uuid 幂等锁 + 同一用户同票档查重 + 订单沿用雪花 ID + DB `stock > 0` 条件扣减）；
- **失败补偿**：消息携带扣前 / 扣量 / 扣后数量与 traceId；发送失败即时回滚 Redis；消费延迟超过 10 秒丢弃并回滚；消费异常回滚且不 ack 由 Kafka 重投；回滚本身重试 3 次（退避 200→400→800ms）仍失败则落失败记录并告警；
- **对账任务**：清理孤儿流水、回填缺失流水、把订单与对账日志标记为 CONSISTENT / ABNORMAL / INCONSISTENT。

### 3. 多级缓存与缓存防护
- **两级缓存**：Caffeine 本地缓存（最多 1 万条、过期时间取距演出结束时间、读不续期）→ Redis；仅票档详情使用本地缓存，库存 / 已购 / 令牌绝不进本地；
- **防穿透**：布隆过滤器（店铺 5 万 / 票档 10 万容量、1% 误判；启动全量装载 + 新建补入）+ 独立 `_null` 空值 key（2 分钟 TTL）；
- **防击穿**：Redis 未命中后按 id 抢 Redisson 可重入锁 + 锁内双检（DCL）再查缓存与数据库；
- **集群一致性**：改票 / 放票时“改库 → 删本机 Caffeine → 删 Redis 三个 key → Kafka 广播（**每实例独立随机消费组**）→ 各实例持同一把分布式写锁删缓存”，读路径持读锁，同一票档的「读 / 改 / 删」串行化。

### 4. 分库分表与全局主键
- ShardingSphere-JDBC **2 库 × 2 表**：库按 `分片值 % 2`、表按 `intdiv(分片值, 2) % 2` 互补取模；
- 购票订单**库按用户 id、表按票档 id** 分片；另建按 `order_id` 分片的**订单路由表**解决“只有订单号查单”的定位问题；演出、演出类型、攻略、评论、关注、打卡、回滚失败等 7 张小表设为**广播表**；
- 全链路 **Snowflake** 主键（Redis Lua 分配 workerId / datacenterId，处理时钟回拨）。

### 5. 其他能力
- 手机号验证码登录（Redis Token + 登录拦截器 + ThreadLocal 上下文清理）；
- 会员优先购（票档上的等级白名单 / 最低等级门槛）；
- 开票提醒订阅（Redis 集合 + ZSET 排序 + 延迟队列）；
- 攻略点赞（ZSET）、关注（SET）、每日打卡（Bitmap）。

---

## 系统架构

```mermaid
flowchart LR
    U[用户 / 前端] --> RL["入口限流 + 一次性 accessToken"]
    RL --> Q["查票档详情<br/>Caffeine L1 → Redis L2 → 布隆 → 空值 key → 锁"]
    Q --> LUA["Redis Lua 原子扣减<br/>时间窗 / 状态 / 余票 / 限购"]
    LUA -->|"成功"| MQ["Kafka<br/>seckill_voucher_topic"]
    LUA -.->|"失败"| ERR[返回失败码]
    MQ --> C["消费端<br/>幂等 + 条件扣减 + 事务"]
    C --> DB[("MySQL · 2 库 × 2 表<br/>订单 / 路由表 / 对账日志 / 票档")]
    C --> OC["订单缓存 60s"]
    OC --> P["前端轮询订单"]
    C --> LOG["对账流水 tb_voucher_reconcile_log"]
    R["对账任务（手动触发）"] --> DB
    R --> LOG
    UPD["改票 / 放票"] --> INV["删本机 + 删 Redis + Kafka 广播失效"]
    INV --> Q
```

### 一次抢票请求的流程

1. 领一次性 accessToken（30s，校验即作废）；
2. 入口限流（IP / 用户）；
3. 查票档详情（多级缓存 + 布隆 + 空值 + 重入锁双检）；
4. 加载余票（缺失时从 DB 回填）、校验会员等级；
5. 执行扣减 Lua，返回 `code + beforeQty + deductQty + afterQty`；
6. 组装消息（含三个数量 + traceId + orderId）发 Kafka，立刻返回 orderId；
7. 消费端幂等落库：条件扣减 DB 余票 → 插订单 → 插路由表 → 写对账日志 → 写订单缓存 60s；
8. 前端轮询订单（Redis 缓存 → 路由表 → 订单表），最长约 11 秒。

---

## 模块结构

| 模块 | 说明 |
|---|---|
| `starstage-core-service` | 业务主体：controller / service / kafka producer & consumer / delay / init / config |
| `starstage-common` | 常量、统一返回、异常、枚举（`StarStageException`） |
| `starstage-parameter` | 入参 DTO |
| `starstage-redis-tool-framework` | Redis 封装（`RedisCache` / `RedisKeyBuild` / `RedisKeyManage`）+ 入口限流 / 令牌框架 |
| `starstage-redisson-framework` | 分布式锁（`@ServiceLock`、`ServiceLockTool`、读写锁/公平锁）、`@RepeatExecuteLimit` 幂等、布隆过滤器、延迟队列 |
| `starstage-id-generator-framework` | Snowflake 主键 + Redis Lua 分配机器号 |
| `starstage-mq-framework` | Kafka 统一封装（消息信封、生产 / 消费基类、DLQ） |
| `starstage-sharding` | ShardingSphere-JDBC 依赖与分片补丁 |
| `starstage-web` | Vue 3 + Vite 前端 |

### 目录结构

```
starstage-ticketing/
├── starstage-core-service/            # 业务服务（端口 8085）
│   └── src/main/resources/
│       ├── application.yml            # 端口 / Redis / Kafka / 布隆 / 指标
│       ├── application-bench.yml      # 压测 profile（限流白名单等）
│       └── shardingsphere.yaml        # 分库分表规则
├── starstage-redisson-framework/      # 锁 / 幂等 / 布隆 / 延迟队列
├── starstage-redis-tool-framework/    # Redis 封装 / 限流 / 令牌
├── starstage-mq-framework/            # Kafka 封装
├── starstage-id-generator-framework/  # Snowflake
├── starstage-sharding/                # 分片
├── starstage-common/ starstage-parameter/
├── starstage-web/                     # 前端
├── sql/
│   ├── 1_create_database.sql          # 创建 starstage_0 / starstage_1
│   ├── starstage_0.sql / starstage_1.sql
├── bench/                             # 压测工具链（prepare / JMeter / verify）
└── docs/                              # 秒杀流程图、缓存专题页面
```

---

## 快速开始

### 环境要求

- JDK 17、Maven 3.9+
- MySQL 5.7+ / 8.0
- Redis 5.0+（需支持 Lua 内写命令；建议 6+）
- Kafka 3.x（支持单机 KRaft 模式）
- Node 18+ / pnpm（前端，可选）

### 1. 初始化数据库

```bash
mysql -uroot -p < sql/1_create_database.sql
mysql -uroot -p --default-character-set=utf8mb4 starstage_0 < sql/starstage_0.sql
mysql -uroot -p --default-character-set=utf8mb4 starstage_1 < sql/starstage_1.sql
```

### 2. 修改配置

- `starstage-core-service/src/main/resources/shardingsphere.yaml`：`ds_0` / `ds_1` 的连接地址、账号、密码；
- `starstage-core-service/src/main/resources/application.yml`：Redis（`spring.data.redis`）、Kafka（`spring.kafka.bootstrap-servers`）。

### 3. 启动并运行

```bash
# 启动 Redis、Kafka 后，在项目根目录打包并启动
mvn -DskipTests clean package
java -jar starstage-core-service/target/starstage-core-service-0.0.1-SNAPSHOT.jar --server.port=8085
```

启动后：`GET http://127.0.0.1:8085/actuator/health` 应返回 `UP`。

### 4. 启动前端（可选）

```bash
cd starstage-web
pnpm install
pnpm dev
```

### 5. 快速体验（curl）

```bash
# 1) 创建票档（已开始、2 天后结束、库存 200、无会员门槛）
curl -s -X POST http://127.0.0.1:8085/voucher/seckill -H "Content-Type: application/json" -d '{
  "shopId": 1, "title": "周末音乐节", "subTitle": "限时开票", "rules": "每人限购 1 张",
  "payValue": 100, "actualValue": 200, "type": 1, "status": 1, "stock": 200,
  "beginTime": "2026-01-01 00:00:00", "endTime": "2026-12-31 23:59:59"
}'

# 2) 获取验证码并登录（测试环境验证码直接放在返回 data 中）
curl -s "http://127.0.0.1:8085/user/code?phone=13900000001"
curl -s -X POST http://127.0.0.1:8085/user/login -H "Content-Type: application/json" -d '{"phone":"13900000001","code":"<验证码>"}'

# 3) 领令牌 → 抢票（请求头带登录返回的 token）
curl -s http://127.0.0.1:8085/voucher-order/seckill/token/{voucherId} -H "authorization: <token>"
curl -s -X POST "http://127.0.0.1:8085/voucher-order/seckill/{voucherId}?accessToken=<accessToken>" -H "authorization: <token>"

# 4) 轮询订单（返回 orderId 后用它查询）
```

---

## 压测与验证

工具链在 `bench/`（详细用法见 [bench/README.md](bench/README.md)）：

- `bench/prepare.py`：健康检查 → 新建票档 → 批量注册登录测试用户 → 输出 `users.csv` 与配置；
- `bench/jmeter/seckill_bench.jmx`：每个线程先领令牌再抢票；
- `bench/verify.py`：等待消费回落后触发对账，直连 4 张物理分片做 Union 核对，输出 PASS/FAIL。

**实测结果**（单机：MySQL / Redis / Kafka / 应用 / JMeter 同机；1000 个测试用户、票档库存 200、5 秒匀速进入、预热后 3 轮取中位数）：

| 指标 | 结果 |
|---|---|
| 领令牌接口 | avg 7.3 ms / P95 36 ms |
| 抢票接口 | avg 20.1 ms / P95 94 ms / P99 133 ms |
| 注入吞吐 | 每轮 2000 请求约 4.6 s ≈ 434 req/s |
| HTTP 错误 | 0 |
| 结果正确性 | 200 笔订单、200 个不重复用户、0 超卖、0 一人多单、对账一致 200、回滚失败 0（PASS 8 / FAIL 0） |
| 峰值轮（1000 用户 1 秒内进入） | ≈ 560 req/s、0 错误、抢票 P95 ≈ 2.9 s |

> 说明：434 / 560 req/s 是注入速率而非系统容量上限（未测出拐点）；压测环境为单机 16GB 笔记本，应用 JVM `-Xmx384m`。

---

## 配置速览

| 配置 | 位置 | 默认 |
|---|---|---|
| 服务端口 | `application.yml` | `8085` |
| 一次性令牌 | `seckill.access.token.*` | 开启、TTL 30s |
| 入口限流 | `rate-limit.*` | IP 5000ms/3 次、用户 60000ms/5 次；默认令牌桶、可切滑动窗口；白名单 / 惩罚默认关闭 |
| 布隆过滤器 | `bloom-filter.filters.*` | 店铺 50000 / 1%；票档 100000 / 1% |
| 本地缓存 | `SeckillVoucherLocalCache` | 最多 10000 条；TTL 至票档结束时间 |
| 空值缓存 | `CACHE_NULL_TTL` | 2 分钟 |
| 订单缓存 | RedisKeyManage | 60 秒 |
| 压测 profile | `application-bench.yml` | 本机限流白名单、关闭 SQL 日志 |

---

## 已知边界与后续规划

- 对账任务为**手动触发**接口（`POST /voucher-order/reconciliation/task/all`），未接定时调度；
- 缓存失效广播发送失败 3 次后进入 `.DLQ`，目前 DLQ 消费者只记录日志与指标，未做自动重放；
- 未引入分布式事务（XA / Seata）与本地消息表（Outbox），跨库一致性依赖对账补偿；
- 本地缓存未开启命中率统计（Caffeine `recordStats`），热点读收益可通过 Redis `INFO commandstats` 间接验证；
- 同批活动票档的过期时间若完全一致，存在集中失效（雪崩）风险，尚未做 TTL 随机化；
- 演出附近的 GEO 检索代码保留但未启用（按坐标查询被置空，目前按类型分页查询）。

---

## 文档

- `docs/seckill-flow-map.html`：抢票全链路与技术地图
- `docs/cache-guide.html`：缓存穿透 / 击穿 / 多级缓存 / 一致性专题

## License

[Apache License 2.0](LICENSE)
