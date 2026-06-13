# 🏠 AI-Dorm-Management — 寝室智能自治系统

> 基于IoT + 博弈论 + LLM的动态寝室治理平台

一个将传统静态寝室公约转化为动态微型社会治理系统的后端平台。通过物联网数据联动、博弈论算法决策、大语言模型驱动的非暴力沟通机制，实现寝室成员间的智能自治。

## ✨ 核心功能

| 模块 | 说明 |
|------|------|
| 🏘️ 寝室管理 | 学校/寝室/成员层级管理 |
| 📜 公约系统 | 动态公约生成、投票表决、修订历史 |
| 🗳️ 投票治理 | 投票权重机制、表决记录、民主决策 |
| ⚠️ 违规处理 | 违规记录、申诉流程、信用分体系 |
| 🤝 非暴力沟通 | LLM驱动的冲突调解、协商建议 |
| 🏆 英雄系统 | 用户角色/英雄选择、个性化展示 |
| 🌡️ IoT数据 | 传感器数据采集（温度/湿度/噪音/光照） |
| 📋 习惯追踪 | 用户作息习惯记录与分析 |
| 📊 信用体系 | 信用分动态调整、权重修正 |

## 🛠️ 技术栈

```
后端框架: Spring Boot + MyBatis-Plus
数据库:   MariaDB (MySQL兼容)
缓存:     Redis
AI模型:   LLM集成（沟通调解）
通信:     RESTful API
构建:     Maven
```

## 📁 项目结构

```
src/main/java/
├── controller/       # REST API
│   ├── AuthController        # 认证（登录/注册）
│   ├── RoomController        # 寝室管理
│   ├── CovenantController    # 公约管理
│   ├── VoteController        # 投票系统
│   ├── ViolationController   # 违规处理
│   ├── AppealController      # 申诉流程
│   ├── HeroController        # 英雄系统
│   ├── IoTController         # IoT数据
│   └── UserController        # 用户管理
├── service/          # 业务逻辑
├── mapper/           # MyBatis接口
├── entity/           # 实体类
└── config/           # 配置类
```

## 📊 数据库设计

| 表名 | 说明 |
|------|------|
| `users` | 用户（学校/寝室/信用分/角色） |
| `schools` | 学校信息 |
| `rooms` | 寝室信息 |
| `login` | 登录账号 |
| `covenant_plans` | 公约计划 |
| `governance_revisions` | 公约修订历史 |
| `votes` / `vote_records` | 投票 + 投票记录 |
| `violations` | 违规记录 |
| `hero` / `user_signature_hero` | 英雄 + 用户英雄 |
| `iot_data` | IoT传感器数据 |
| `user_habits` | 用户习惯 |
| `preferences` | 用户偏好 |

## 🚀 快速开始

```bash
# 1. 创建数据库
mysql -e "CREATE DATABASE dormitory_autonomy_db CHARACTER SET utf8mb4;"

# 2. 配置 application.yml 数据库连接

# 3. 构建运行
mvn clean package -DskipTests
java -jar target/dormitory-autonomy.jar
```

## 🔌 核心API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/auth/login` | 登录 |
| POST | `/auth/register` | 注册 |
| GET | `/room/list` | 寝室列表 |
| POST | `/covenant/create` | 创建公约 |
| POST | `/vote/cast` | 投票 |
| GET | `/violation/list` | 违规记录 |
| POST | `/appeal/submit` | 提交申诉 |
| GET | `/hero/list` | 英雄列表 |
| POST | `/iot/report` | 上报IoT数据 |

## 💡 设计理念

```
传统寝室管理：静态公约 → 无人遵守 → 矛盾积累
        ↓
智能自治系统：
  IoT感知 → 数据驱动 → 博弈决策 → LLM调解 → 动态公约
  └── 温湿度/噪音 └── 量化评估 └── 投票表决 └── 非暴力沟通 └── 自动调整
```

## 📄 License

MIT License

---
> 🏫 衡阳师范学院 · 软件工程 · 海峡两岸港澳创新创业大赛
