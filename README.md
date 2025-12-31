# 🛍️ E-Commerce Agentic AI System

> Hệ thống trợ lý mua sắm tự chủ cho sản phẩm điện tử sử dụng kiến trúc Multi-Agent AI và LangGraph

![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.121+-green.svg)
![Next.js](https://img.shields.io/badge/Next.js-16-black.svg)
![LangGraph](https://img.shields.io/badge/LangGraph-1.0+-purple.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

## 📋 Tổng quan

Dự án **Đồ án tốt nghiệp (ĐATN)** là một hệ thống AI Agent thông minh giúp người dùng tìm kiếm, so sánh và đưa ra quyết định mua sắm sản phẩm điện tử. Hệ thống sử dụng kiến trúc **Multi-Agent** với LangGraph để xử lý các tác vụ phức tạp, tích hợp nhiều nguồn dữ liệu từ cơ sở dữ liệu nội bộ (Tiki) và API bên ngoài (eBay).

### � Mục tiêu

-   Hỗ trợ người dùng tìm kiếm sản phẩm điện tử thông minh
-   So sánh và phân tích sản phẩm từ nhiều nguồn
-   Đưa ra gợi ý mua sắm dựa trên nhu cầu người dùng
-   Trả lời các câu hỏi follow-up về sản phẩm

## 🏗️ Kiến trúc hệ thống

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend (Next.js 16)                   │
│                    Chat Interface + Artifacts                   │
└─────────────────────────────────────────────────────────────────┘
                                  │ SSE Streaming
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                         Backend (FastAPI)                       │
│                                                                 │
│  ┌─────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │   Planner   │───▶│  Data Agent  │───▶│   Buyer Agent    │  │
│  │    Agent    │    │              │    │                  │  │
│  └─────────────┘    └──────────────┘    └──────────────────┘  │
│         │                  │                    │              │
│         ▼                  ▼                    ▼              │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                   LangGraph Workflow                    │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                            │                │
              ┌─────────────┴────┐     ┌─────┴─────────────┐
              ▼                  ▼     ▼                   ▼
     ┌────────────────┐  ┌────────────────┐  ┌────────────────────┐
     │  Local DB      │  │   eBay API     │  │   Google Gemini    │
     │  (PostgreSQL)  │  │                │  │       LLM          │
     └────────────────┘  └────────────────┘  └────────────────────┘
```

### Kiến trúc Multi-Agent

| Agent             | Vai trò              | Mô tả                                                                               |
| ----------------- | -------------------- | ----------------------------------------------------------------------------------- |
| **Planner Agent** | 📋 Lập kế hoạch      | Phân tích yêu cầu người dùng, tạo `ShoppingPlan` với category, giá, brand, keywords |
| **Data Agent**    | 📊 Thu thập dữ liệu  | Thực thi kế hoạch, gọi Local DB và eBay API để lấy sản phẩm                         |
| **Buyer Agent**   | 🛒 Phân tích & Gợi ý | So sánh sản phẩm, tạo báo cáo, trả lời câu hỏi follow-up                            |

## ✨ Tính năng chính

### Backend (`/app`)

-   🤖 **Multi-Agent System**: 3 agents chuyên biệt với LangGraph workflow
-   🔗 **Dual Data Sources**: Tích hợp Local Database (Tiki) + eBay Browse API
-   🧠 **Google Gemini LLM**: Sử dụng Gemini cho reasoning và generation
-   📊 **Structured Output**: Pydantic models với `with_structured_output()`
-   🔄 **State Management**: LangGraph state management với `AgentState`
-   📝 **Category Support**: Hỗ trợ các danh mục: Smartphone, Laptop, Laptop Gaming

### Frontend (`/ui`)

-   💬 **Chat Interface**: Giao diện chat AI trực quan (dựa trên Vercel AI Chatbot)
-   🎨 **Artifacts**: Hiển thị code, hình ảnh, documents, reports
-   🔐 **Authentication**: Đăng nhập, đăng ký và guest mode với NextAuth.js
-   📱 **Responsive Design**: Giao diện responsive, mobile-friendly
-   🌙 **Dark/Light Mode**: Hỗ trợ theme switching
-   ⚡ **SSE Streaming**: Real-time streaming responses

## 🛠️ Công nghệ sử dụng

### Backend

| Công nghệ              | Phiên bản | Mô tả                     |
| ---------------------- | --------- | ------------------------- |
| Python                 | ≥3.11     | Ngôn ngữ chính            |
| FastAPI                | ≥0.121    | Web framework             |
| LangChain              | ≥1.0      | AI/LLM framework          |
| LangGraph              | ≥1.0      | Multi-agent orchestration |
| LangChain Google GenAI | ≥2.0      | Google Gemini integration |
| SQLAlchemy             | ≥1.4      | ORM                       |
| PostgreSQL             | -         | Database                  |
| Alembic                | ≥1.17     | Database migrations       |
| uv                     | -         | Package manager           |

### Frontend

| Công nghệ    | Phiên bản | Mô tả                        |
| ------------ | --------- | ---------------------------- |
| Next.js      | 16.x      | React framework (App Router) |
| React        | 19.x      | UI library                   |
| TypeScript   | 5.x       | Type-safe JavaScript         |
| Tailwind CSS | 4.x       | Styling                      |
| shadcn/ui    | -         | UI components                |
| NextAuth.js  | 5.0-beta  | Authentication               |
| pnpm         | 9.12      | Package manager              |

## 🚀 Cài đặt và Chạy

### Yêu cầu hệ thống

-   Python ≥ 3.11
-   Node.js ≥ 18
-   PostgreSQL
-   pnpm (hoặc npm/yarn)

### Backend Setup

```bash
cd app

# Cài đặt dependencies với uv
uv sync

# Hoặc với pip
pip install -r requirements.txt

# Tạo file .env từ template
cp env.example .env
# Điền các biến môi trường cần thiết (xem bên dưới)

# Chạy migrations
alembic upgrade head

# Chạy server
uvicorn api.main:app --reload --port 8000

# Hoặc chạy với Streamlit UI
streamlit run streamlit_app.py
```

### Frontend Setup

```bash
cd ui

# Cài đặt dependencies
pnpm install

# Tạo file .env.local
cp .env.example .env.local
# Điền các biến môi trường cần thiết

# Chạy migrations database
pnpm db:migrate

# Chạy dev server
pnpm dev
```

## 📁 Cấu trúc thư mục

```
DATN/
├── app/                        # Backend Python
│   ├── agents/                 # AI Agents
│   │   ├── planner_agent.py    # Lập kế hoạch tìm kiếm
│   │   ├── data_agent.py       # Thu thập dữ liệu
│   │   └── buyer_agent.py      # Phân tích & gợi ý
│   ├── api/                    # FastAPI routes
│   ├── graph/                  # LangGraph
│   │   ├── state.py            # AgentState definition
│   │   └── workflow.py         # Graph workflow
│   ├── tools/                  # Agent tools
│   │   └── product_tools.py    # Local DB & eBay tools
│   ├── services/               # Business logic
│   │   └── ebay_service.py     # eBay API integration
│   ├── models/                 # SQLAlchemy models
│   ├── schemas/                # Pydantic schemas
│   ├── config/                 # Configuration
│   ├── migration/              # Alembic migrations
│   ├── data/                   # CSV data files
│   └── tests/                  # Unit tests
│
├── ui/                         # Frontend Next.js
│   ├── app/                    # Next.js app directory
│   ├── components/             # React components
│   ├── lib/                    # Utilities & helpers
│   ├── hooks/                  # Custom React hooks
│   └── tests/                  # E2E tests (Playwright)
│
└── web_scapper/                # Data scraping tools
```

## 🔧 Biến môi trường

### Backend (`app/.env`)

```env
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/dbname

# LLM
GOOGLE_API_KEY=your_google_api_key

# eBay API (Production)
EBAY_APP_ID=your_ebay_app_id
EBAY_CERT_ID=your_ebay_cert_id
EBAY_ACCESS_TOKEN=your_ebay_access_token
```

### Frontend (`ui/.env.local`)

```env
# Database
POSTGRES_URL=postgresql://user:password@localhost:5432/dbname

# Authentication
AUTH_SECRET=your_auth_secret

# Backend API
BACKEND_API_URL=http://localhost:8000
```

## 📚 API Documentation

### Backend API

-   **Swagger UI**: `http://localhost:8000/docs`
-   **ReDoc**: `http://localhost:8000/redoc`

### Frontend

-   **Development**: `http://localhost:3000`

## 🧪 Testing

### Backend

```bash
cd app
pytest
```

### Frontend

```bash
cd ui
pnpm test
```

## � Hướng dẫn thêm

-   [Migration Guide](app/MIGRATION_GUIDE.md) - Hướng dẫn database migrations

## 🤝 Đóng góp

1. Fork dự án
2. Tạo feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Mở Pull Request

## 📄 License

MIT License - xem [LICENSE](ui/LICENSE) để biết thêm chi tiết.

## 👤 Tác giả

**Nguyễn Tiến Đức**

-   📧 Email: tienducnguyen174@gmail.com
-   🎓 Đồ án tốt nghiệp - 2025

---

⭐ **Nếu dự án này hữu ích, hãy star repo này!**
