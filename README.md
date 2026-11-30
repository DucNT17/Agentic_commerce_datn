<div align="center">

# 🛒 Agentic Commerce

### Hệ thống trợ lý mua sắm tự chủ thông minh sử dụng Multi-Agent AI

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.121+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)](https://nextjs.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.4+-7C3AED?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/)
[![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4o--mini-412991?style=for-the-badge&logo=openai&logoColor=white)](https://platform.openai.com/)
[![License](https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge)](LICENSE)

<p align="center">
  <b>Đồ án tốt nghiệp Kỹ sư chuyên sâu AI</b> • Đại học Bách khoa Hà Nội • 2025
</p>

---

[Tính năng](#-tính-năng-nổi-bật) •
[Kiến trúc](#-kiến-trúc-hệ-thống) •
[Cài đặt](#-cài-đặt) •
[Hướng dẫn sử dụng](#-hướng-dẫn-sử-dụng) •
[API Docs](#-api-documentation)

</div>

---

## 📖 Giới thiệu

**Agentic Commerce** là hệ thống AI Agent thông minh giúp người dùng tìm kiếm, so sánh và đưa ra quyết định mua sắm sản phẩm điện tử. Khác với các chatbot truyền thống, hệ thống sử dụng kiến trúc **Agentic AI** với khả năng tự chủ lập kế hoạch, thu thập dữ liệu từ nhiều nguồn và phân tích để đưa ra gợi ý phù hợp nhất.

### 🎯 Mục tiêu

| Mục tiêu                   | Mô tả                                                        |
| -------------------------- | ------------------------------------------------------------ |
| 🔍 **Tìm kiếm thông minh** | Hiểu ngữ cảnh yêu cầu mua sắm bằng ngôn ngữ tự nhiên         |
| ⚖️ **So sánh đa nguồn**    | Tổng hợp và phân tích sản phẩm từ nhiều nguồn dữ liệu        |
| 💡 **Gợi ý cá nhân hóa**   | Đưa ra khuyến nghị dựa trên nhu cầu thực tế của người dùng   |
| 💬 **Hội thoại ngữ cảnh**  | Hỗ trợ câu hỏi follow-up và duy trì ngữ cảnh cuộc trò chuyện |

---

## ✨ Tính năng nổi bật

<table>
<tr>
<td width="50%">

### 🤖 Backend - AI Engine

- **Multi-Agent System** với 3 agents chuyên biệt
- **LangGraph Workflow** điều phối agents thông minh
- **Dual Data Sources**: Local DB (Tiki) + eBay API
- **OpenAI GPT-4o-mini** (cấu hình qua `OPENAI_MODEL`) cho reasoning & generation
- **Structured Output** với Pydantic validation
- **SSE Streaming** response real-time
- **Intent Classification** 3 cấp độ (greeting, comparison, report)

</td>
<td width="50%">

### 💻 Frontend - Chat Interface

- **Modern Chat UI** dựa trên Vercel AI Chatbot
- **Artifacts System** hiển thị reports, tables, code
- **Authentication** đầy đủ với NextAuth.js
- **Responsive Design** tối ưu cho mọi thiết bị
- **Dark/Light Mode** chuyển đổi theme linh hoạt
- **Real-time Streaming** hiển thị response từng phần
- **Markdown Rendering** với syntax highlighting

</td>
</tr>
</table>

---

## 🏗 Kiến trúc hệ thống


### 🤖 Multi-Agent Architecture

| Agent                | Vai trò           | Chi tiết                                                                                                     |
| -------------------- | ----------------- | ------------------------------------------------------------------------------------------------------------ |
| **📋 Planner Agent** | Lập kế hoạch      | Phân loại intent, trích xuất thông tin sản phẩm (category, price range, brand, keywords), tạo `ShoppingPlan` |
| **📊 Data Agent**    | Thu thập dữ liệu  | Thực thi kế hoạch tìm kiếm, truy vấn Local DB và gọi eBay Browse API, tổng hợp kết quả                       |
| **🛒 Buyer Agent**   | Phân tích & Gợi ý | So sánh chi tiết sản phẩm, tạo báo cáo tư vấn, xử lý câu hỏi follow-up theo ngữ cảnh                         |

---

## 🛠 Công nghệ sử dụng

<table>
<tr>
<th>Backend Stack</th>
<th>Frontend Stack</th>
<th>AI/ML Stack</th>
</tr>
<tr>
<td>

| Tech       | Version |
| ---------- | ------- |
| Python     | ≥3.11   |
| FastAPI    | ≥0.121  |
| SQLAlchemy | ≥2.0    |
| PostgreSQL | 15+     |
| Alembic    | ≥1.17   |
| uv         | latest  |

</td>
<td>

| Tech         | Version  |
| ------------ | -------- |
| Next.js      | 16.x     |
| React        | 19.x     |
| TypeScript   | 5.x      |
| Tailwind CSS | 4.x      |
| shadcn/ui    | latest   |
| NextAuth.js  | 5.0-beta |

</td>
<td>

| Tech      | Version   |
| --------- | --------- |
| LangChain | ≥0.3      |
| LangGraph | ≥0.4      |
| LLM       | OpenAI GPT-4o-mini (configurable) |
| Pydantic  | ≥2.0      |
| eBay API  | Browse v1 |

</td>
</tr>
</table>

---

## 🚀 Cài đặt

### 📋 Yêu cầu hệ thống

- **Python** ≥ 3.11
- **Node.js** ≥ 18
- **PostgreSQL** ≥ 15
- **pnpm** ≥ 9.0 (hoặc npm/yarn)

### 🔧 Backend Setup

```bash
# 1. Cài đặt dependencies (chạy từ thư mục gốc repo)
uv sync --project app

# Hoặc với pip
pip install -r app/requirements.txt

# 2. Cấu hình biến môi trường
cp app/.env.example app/.env
# Chỉnh sửa file app/.env với thông tin của bạn

# 3. Chạy database migrations (alembic.ini nằm trong app/)
cd app
alembic upgrade head
cd ..

# 4. Khởi động server từ thư mục gốc để import được package `app`
uv run --project app uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8000
```

### 🎨 Frontend Setup

```bash
# 1. Di chuyển vào thư mục frontend
cd ui

# 2. Cài đặt dependencies
pnpm install

# 3. Cấu hình biến môi trường
cp .env.example .env.local
# Chỉnh sửa file .env.local

# 4. Khởi động dev server
pnpm dev
```

### 🐳 Docker Deployment

```bash
# 1. Tạo file env và điền secret
cp .env.docker.example .env
# Sửa: POSTGRES_PASSWORD, OPENAI_API_KEY, JWT_SECRET_KEY, AUTH_SECRET

# 2. Build + chạy toàn bộ stack (db -> backend -> frontend)
docker compose up -d --build

# 3. Xem trạng thái / logs
docker compose ps
docker compose logs -f backend frontend

# 4. Mở ứng dụng
# Frontend: http://localhost:3000
# API docs: http://localhost:8000/docs
# Health:   http://localhost:8000/health
```

Backend container tự chạy `alembic upgrade head` trước khi start uvicorn.
Dừng hệ thống: `docker compose stop`. Xoá cả dữ liệu DB: `docker compose down -v`.

> 📖 Xem chi tiết tại [DOCKER_DEPLOY.md](DOCKER_DEPLOY.md)

---

## ⚙️ Cấu hình

### Backend (`app/.env`)

```env
# Database
DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/agentic_commerce

# LLM (OpenAI-compatible)
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4o-mini

# Auth
JWT_SECRET_KEY=your_random_secret_at_least_32_chars

# eBay Browse API
EBAY_APP_ID=your_ebay_app_id
EBAY_CERT_ID=your_ebay_cert_id
EBAY_ACCESS_TOKEN=your_ebay_access_token

# Currency
USD_TO_VND_RATE=26000
```

### Frontend (`ui/.env.local`)

```env
# NextAuth
AUTH_SECRET=your_auth_secret_key

# FastAPI backend used by the Next.js proxy
FASTAPI_URL=http://localhost:8000

# Only needed if you use the legacy Drizzle schema/scripts
POSTGRES_URL=postgresql://user:password@localhost:5432/agentic_commerce
```

---

## � Cấu trúc dự án

```
agentic-commerce/
├── 📁 app/                          # Backend Python
│   ├── 📁 agents/                   # AI Agents
│   │   ├── planner_agent.py         # Phân tích intent & lập kế hoạch
│   │   ├── data_agent.py            # Thu thập dữ liệu
│   │   └── buyer_agent.py           # Phân tích & tạo báo cáo
│   ├── 📁 api/                      # FastAPI routes
│   │   ├── main.py                  # Entry point
│   │   └── chat.py                  # Chat endpoint với SSE
│   ├── 📁 graph/                    # LangGraph
│   │   ├── state.py                 # AgentState definition
│   │   └── workflow.py              # Graph workflow
│   ├── 📁 tools/                    # Agent tools
│   │   └── product_tools.py         # Local DB & eBay API tools
│   ├── 📁 services/                 # Business logic
│   │   └── ebay_service.py          # eBay API integration
│   ├── 📁 models/                   # SQLAlchemy models
│   ├── 📁 schemas/                  # Pydantic schemas
│   └── 📁 migration/                # Alembic migrations
│
├── 📁 ui/                           # Frontend Next.js
│   ├── 📁 app/                      # Next.js App Router
│   ├── 📁 components/               # React components
│   │   ├── chat.tsx                 # Main chat component
│   │   └── artifacts/               # Artifact renderers
│   ├── 📁 lib/                      # Utilities & helpers
│   └── 📁 hooks/                    # Custom React hooks
│
├── 📁 web_scraper/                  # Data collection tools
│   ├── tiki_scraper.py              # Tiki product scraper
│   └── lazada_scraper.py            # Lazada product scraper
│
├── docker-compose.yml               # Docker orchestration
└── README.md                        # Tài liệu này
```

---

## Hướng dẫn sử dụng

### 💬 Các loại truy vấn hỗ trợ

| Loại                 | Ví dụ                              | Mô tả                                     |
| -------------------- | ---------------------------------- | ----------------------------------------- |
| **Greeting**         | "Xin chào", "Bạn có thể giúp gì?"  | Chào hỏi và giới thiệu khả năng           |
| **So sánh nhanh**    | "So sánh iPhone 15 và Samsung S24" | So sánh trực tiếp 2 sản phẩm cụ thể       |
| **Báo cáo chi tiết** | "Tìm laptop gaming dưới 25 triệu"  | Tìm kiếm, phân tích và tạo báo cáo đầy đủ |
| **Follow-up**        | "Còn về pin thì sao?"              | Câu hỏi bổ sung dựa trên ngữ cảnh trước   |

### 🎯 Danh mục sản phẩm hỗ trợ

- 📱 **Smartphone** - Điện thoại di động
- 💻 **Laptop** - Máy tính xách tay
- 🎮 **Laptop Gaming** - Laptop chuyên game

---

## 📚 API Documentation

| Endpoint       | Mô tả                                                        |
| -------------- | ------------------------------------------------------------ |
| **Swagger UI** | [`http://localhost:8000/docs`](http://localhost:8000/docs)   |
| **ReDoc**      | [`http://localhost:8000/redoc`](http://localhost:8000/redoc) |
| **Frontend**   | [`http://localhost:3000`](http://localhost:3000)             |

---

## 🧪 Testing

```bash
# Backend tests
cd app && pytest

# Frontend tests
cd ui && pnpm test

# E2E tests với Playwright
cd ui && pnpm test:e2e
```

---

<!-- ## 📄 License

Dự án được phát hành dưới giấy phép [MIT License](LICENSE).

--- -->

<div align="center">

## 👤 Tác giả

**Nguyễn Tiến Đức**

[![Email](https://img.shields.io/badge/Email-tienducnguyen174@gmail.com-EA4335?style=for-the-badge&logo=gmail&logoColor=white)](mailto:tienducnguyen174@gmail.com)
[![GitHub](https://img.shields.io/badge/GitHub-DucNT17-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/DucNT17)

---

<sub>🎓 Đồ án tốt nghiệp Kỹ sư chuyên sâu AI • Đại học Bách khoa Hà Nội • 2025</sub>

⭐ **Nếu dự án này hữu ích, hãy star repo!** ⭐

</div>
