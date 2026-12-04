# 🏠 AI-Dorm-Management — 寝室智能自治系统

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Expo](https://img.shields.io/badge/Expo-54-000020?logo=expo&logoColor=white)](https://expo.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

> 基于 **IoT 数据感知 + 博弈论最优解协商 + LLM 非暴力沟通（NVC）** 的多端寝室智能自治平台。

本项目将传统静态、难以落地的寝室公约升级为数据驱动的动态微型治理系统，提供 **FastAPI 后端服务**、**React + TypeScript Web 端** 与 **Expo (React Native) 移动端** 的完整全栈实现。

---

## ✨ 核心功能模块

| 模块 | 后端路由前缀 | 说明 |
|------|--------------|------|
| 🔐 双端认证体系 | `/api/v1/auth` | 支持邮箱/手机号 OTP 验证码注册登录、JWT Access/Refresh 双 Token、学校选择与资料管理 |
| 🎛️ 作息偏好管理 | `/api/v1/preferences` | 显式与完整作息偏好采集、寝室偏好对比报告与冲突风险预测 |
| 📡 IoT 数据接入 | `/api/v1/data-sources` | 物联网传感器 Webhook 数据上报（温湿度、噪音、光照等环境指标） |
| 📊 行为洞察分析 | `/api/v1/insights` | 室友作息对比报告、冲突预测、行为趋势、寝室横向对比与自我报告 |
| ⚖️ 博弈论协商 | `/api/v1/negotiation` | 帕累托前沿（Pareto Frontier）计算、多目标最优解生成、公约方案提交与民主投票 |
| 🤝 治理与非暴力沟通 | `/api/v1/governance` | 违规举证上传、IoT 规则联动、申诉闭环、公约修订历史与 NVC 非暴力沟通调解文案生成 |
| 🏘️ 寝室协同 | `/api/v1/room` | 创建/加入寝室、成员管理、动态记录与自治排行榜 |
| 🛡️ 管理后台 | `/api/v1/admin` | 学校维护、违规复核、申诉仲裁、扣分确认、用户封禁与寝室管理 |

---

## 🏗️ 技术架构

```text
Web 端 (React 18 + TS + Vite + Tailwind + Zustand + Recharts)
Mobile 端 (Expo 54 + React Native 0.81 + TS + Zustand)
                        │ RESTful API (JWT Bearer)
                        ▼
      后端服务 (FastAPI + SQLAlchemy 2.0 + Pydantic v2 + NumPy/SciPy)
               ├── MySQL 8.0 / MariaDB (业务持久化)
               ├── Redis 7 (OTP 缓存，未配置时可自动降级为内存模式)
               └── SMTP (邮件 OTP 验证码发送)
```

---

## 📁 项目结构

```text
AI-Dorm-Management/
├── app/                        # FastAPI 后端核心
│   ├── main.py                 # 应用入口、CORS、静态资源与路由挂载
│   ├── config.py               # Pydantic Settings 环境配置
│   ├── database.py             # SQLAlchemy 数据库连接管理
│   ├── deps.py                 # 依赖注入与鉴权
│   ├── models/                 # ORM 数据模型（school, shared）
│   ├── schemas/                # 请求/响应 Pydantic 模型
│   ├── routes/v1/              # v1 REST API（auth/preferences/data_sources/insights/negotiation/governance/room/admin）
│   ├── services/               # 业务逻辑（auth/email/otp/school/user）
│   └── utils/                  # 常量与统一响应包装
├── web/                        # React 18 + TypeScript + Vite Web 前端
│   └── src/
│       ├── pages/              # Dashboard / Governance / Negotiation / Insights / Preferences / HabitCollection / Admin / Login / Register / Gate
│       ├── components/         # ConflictGauge / StatCard / Layout / ProtectedRoute
│       ├── services/           # Axios API 客户端封装
│       └── stores/             # Zustand 状态管理
├── mobile/                     # Expo (React Native) 移动端应用
│   └── src/
│       ├── screens/            # Dashboard / HabitCollection / Login / Register
│       ├── services/           # 移动端 API 与认证封装
│       └── stores/             # Zustand 认证状态
├── scripts/                    # 辅助运维脚本
├── init_db.py / migrate_db.py  # 数据库初始化与迁移脚本
├── Dockerfile                  # 后端容器镜像定义
├── docker-compose.yml          # 本地开发编排（MySQL + Redis + FastAPI）
├── docker-compose.prod.yml     # 生产环境编排
├── AUTH_GUIDE.md               # 认证系统详细接入文档
└── DEPLOY.md                   # 服务器部署与运维指南
```

---

## 🚀 快速开始

### 方式一：Docker Compose 一键启动（推荐）

```bash
# 1. 复制环境变量模板并按需修改
cp .env.example .env

# 2. 启动 MySQL、Redis 与 FastAPI 服务
docker compose up -d --build
```

后端启动后可访问交互式 API 文档：
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### 方式二：本地分端开发

#### 1. 启动后端（Python 3.11+）

```bash
pip install -r requirements.txt
cp .env.example .env  # 配置 DATABASE_URL、JWT_SECRET_KEY 等

python init_db.py     # 初始化数据库表
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

#### 2. 启动 Web 前端（Node.js 18+）

```bash
cd web
npm install
npm run dev
# 默认访问 http://localhost:5173
```

#### 3. 启动移动端（Expo）

```bash
cd mobile
npm install
npm run start
```

---

## 📚 相关文档

- [🔐 认证系统使用指南（AUTH_GUIDE.md）](AUTH_GUIDE.md) — 邮箱/手机 OTP 注册登录、双 Token 刷新与前后端集成说明
- [🚀 部署指南（DEPLOY.md）](DEPLOY.md) — Docker Compose 生产部署与常用运维命令

---

## 💡 设计理念

```text
传统寝室管理：静态公约 → 缺乏反馈 → 矛盾积累
        ↓
智能自治闭环：
  IoT 感知 & 偏好采集 → 行为洞察与冲突预测 → 博弈论帕累托协商 → LLM 非暴力沟通调解 → 动态公约修订
```

---

## 📄 License

MIT License

---
> 🏫 衡阳师范学院 · 软件工程 · 创新创业项目
