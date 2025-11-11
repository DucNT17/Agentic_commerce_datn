# E-Commerce Agentic AI System

Hệ thống trợ lý mua sắm tự chủ cho sản phẩm điện tử sử dụng AI Agent và LangGraph.

## 📋 Tổng quan

Dự án này là một hệ thống AI Agent thông minh giúp người dùng tìm kiếm, so sánh và đưa ra quyết định mua sắm sản phẩm điện tử. Hệ thống sử dụng kiến trúc multi-agent với LangGraph để xử lý các tác vụ phức tạp.

## 🏗️ Kiến trúc

Dự án được chia thành 2 phần chính:

### Backend (`/app`)
- **Framework**: FastAPI
- **AI Framework**: LangChain, LangGraph
- **Database**: PostgreSQL với SQLAlchemy
- **Migration**: Alembic
- **Package Manager**: uv

### Frontend (`/ui`)
- **Framework**: Next.js 15 (App Router)
- **AI SDK**: Vercel AI SDK
- **UI**: shadcn/ui + Tailwind CSS
- **Database**: PostgreSQL với Drizzle ORM
- **Authentication**: NextAuth.js (Auth.js)
- **Package Manager**: pnpm

## ✨ Tính năng chính

### Backend
- 🤖 **Multi-Agent System**: Hệ thống agent với các vai trò:
  - Planner Agent: Lập kế hoạch tìm kiếm
  - Data Agent: Thu thập dữ liệu sản phẩm
  - Buyer Agent: Hỗ trợ quyết định mua sắm
- 🔗 **API Integration**: Tích hợp với eBay API
- 📊 **Database Management**: Quản lý sản phẩm và người dùng
- 🔄 **State Management**: LangGraph state management

### Frontend
- 💬 **Chat Interface**: Giao diện chat trực quan với AI
- 🎨 **Artifacts**: Hỗ trợ hiển thị code, hình ảnh, documents
- 🔐 **Authentication**: Đăng nhập/đăng ký và guest mode
- 📱 **Responsive**: Giao diện responsive, hỗ trợ mobile
- 🌙 **Dark Mode**: Hỗ trợ dark/light theme

## 🚀 Cài đặt

### Yêu cầu
- Python >= 3.11
- Node.js >= 18
- PostgreSQL
- pnpm (hoặc npm/yarn)

### Backend Setup

```bash
cd app

# Cài đặt dependencies với uv
uv sync

# Hoặc với pip
pip install -r requirements.txt

# Tạo file .env từ env.example
cp env.example .env
# Điền các biến môi trường cần thiết

# Chạy migrations
alembic upgrade head

# Chạy server
uvicorn api.main:app --reload
# Hoặc
python -m uvicorn api.main:app --reload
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
├── app/                    # Backend Python
│   ├── api/                # FastAPI routes
│   ├── agents/             # AI Agents
│   ├── graph/              # LangGraph state & graph
│   ├── models/             # SQLAlchemy models
│   ├── schemas/            # Pydantic schemas
│   ├── services/           # Business logic
│   ├── migration/           # Alembic migrations
│   └── tests/              # Unit tests
│
└── ui/                     # Frontend Next.js
    ├── app/                # Next.js app directory
    ├── components/         # React components
    ├── lib/                # Utilities & helpers
    └── tests/              # E2E tests
```

## 🔧 Biến môi trường

### Backend (`app/.env`)
```env
DATABASE_URL=postgresql://user:password@localhost:5432/dbname
EBAY_ACCESS_TOKEN=your_ebay_token
OPENAI_API_KEY=your_openai_key
```

### Frontend (`ui/.env.local`)
```env
POSTGRES_URL=postgresql://user:password@localhost:5432/dbname
AUTH_SECRET=your_auth_secret
AI_GATEWAY_API_KEY=your_ai_gateway_key
```

## 📚 API Documentation

### Backend API
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Frontend
- Development: `http://localhost:3000`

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

## 📝 Migration

Xem chi tiết trong [MIGRATION_GUIDE.md](app/MIGRATION_GUIDE.md)

## 🤝 Đóng góp

1. Fork dự án
2. Tạo feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Mở Pull Request

## 📄 License

MIT License

## 👤 Tác giả

**Nguyen Tien Duc**
- Email: tienducnguyen174@gmail.com

---

⭐ Nếu dự án này hữu ích, hãy star repo này!

