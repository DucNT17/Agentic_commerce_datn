# Hướng dẫn Deploy với Docker

Hướng dẫn đóng gói và chạy ứng dụng E-Commerce Agentic AI bằng Docker.

## 📋 Yêu cầu

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows/Mac) hoặc Docker Engine (Linux)
- Docker Compose (đi kèm với Docker Desktop)

## 📁 Cấu trúc Docker

```
DATN/
├── docker compose.yml      # Orchestration file
├── .env                    # Environment variables
├── .env.docker.example     # Template env
├── app/
│   ├── Dockerfile          # Backend image
│   └── .dockerignore
└── ui/
    ├── Dockerfile          # Frontend image
    └── .dockerignore
```

## 🚀 Khởi động nhanh

### 1. Cấu hình Environment Variables

Copy file `.env.docker.example` thành `.env` và điền các giá trị:

```powershell
cp .env.docker.example .env
```

Các biến cần cấu hình:
| Biến | Mô tả |
|------|-------|
| `POSTGRES_PASSWORD` | Mật khẩu PostgreSQL |
| `OPENAI_API_KEY` | API key cho OpenAI (backend dùng ChatOpenAI) |
| `JWT_SECRET_KEY` | Secret cho JWT, tối thiểu 32 ký tự |
| `AUTH_SECRET` | Secret cho NextAuth, tối thiểu 32 ký tự |
| `APP_URL` | URL public của frontend (mặc định http://localhost:3000) |

### 2. Build và khởi động

```powershell
cd d:\Learning\Engineer_Project\DATN
docker compose up -d --build
```

### 3. Database Migration

Backend container tự chạy `alembic upgrade head` trước khi start uvicorn. Nếu cần chạy thủ công:

```powershell
docker compose exec backend uv run --directory /code/app alembic upgrade head
```

### 4. Truy cập ứng dụng

| Service               | URL                        |
| --------------------- | -------------------------- |
| 🌐 Frontend           | http://localhost:3000      |
| 🔧 Backend API        | http://localhost:8000      |
| 📚 API Docs (Swagger) | http://localhost:8000/docs |
| 🗄️ Database           | localhost:5432             |

## 📝 Commands thường dùng

### Kiểm tra trạng thái containers

```powershell
docker compose ps
```

### Xem logs

```powershell
# Tất cả services
docker compose logs -f

# Chỉ backend
docker compose logs -f backend

# Chỉ frontend
docker compose logs -f frontend
```

### Dừng services

```powershell
docker compose down
```

### Dừng và xóa data (reset database)

```powershell
docker compose down -v
```

### Rebuild sau khi sửa code

```powershell
docker compose up -d --build
```

### Rebuild chỉ một service

```powershell
# Rebuild backend
docker compose up -d --build backend

# Rebuild frontend
docker compose up -d --build frontend
```

### Dừng và khởi động lại containers

```powershell
# Cách 1: Dừng tạm thời (giữ containers)
docker compose stop

# Khởi động lại containers đã dừng
docker compose start

# Cách 2: Dừng và xóa containers (giữ data)
docker compose down

# Khởi động lại (tạo containers mới)
docker compose up -d
```

> 💡 **Lưu ý**: Dữ liệu database được lưu trong volume nên không bị mất khi dùng `down`. Chỉ mất khi dùng `down -v`.

## 🏗️ Chi tiết Architecture

### Services

| Service    | Image              | Port | Mô tả               |
| ---------- | ------------------ | ---- | ------------------- |
| `db`       | postgres:15-alpine | 5432 | PostgreSQL database |
| `backend`  | datn-backend       | 8000 | FastAPI + LangGraph |
| `frontend` | datn-frontend      | 3000 | Next.js UI          |

### Network

Tất cả services kết nối qua Docker network `agentic_network`:

- Frontend gọi backend qua: `http://backend:8000`
- Backend kết nối database qua: `db:5432`

### Volumes

- `agentic-commerce_postgres_data`: Lưu trữ dữ liệu PostgreSQL persistent

## 🔧 Troubleshooting

### Container restart liên tục

```powershell
# Kiểm tra logs
docker logs agentic_backend --tail 100
```

### Port đã được sử dụng

```powershell
# Tìm process đang dùng port
netstat -ano | findstr :8000

# Hoặc đổi port trong docker compose.yml
ports:
  - "8001:8000"  # Host:Container
```

### Xóa tất cả Docker cache

```powershell
docker system prune -a
```

### Database connection refused

Đảm bảo container `db` đã healthy trước khi backend khởi động:

```powershell
docker compose ps
# db phải hiển thị "healthy"
```

## 🔐 Bảo mật

> ⚠️ **Quan trọng**: Không commit file `.env` lên git vì chứa API keys và secrets!

File `.gitignore` đã được cấu hình để exclude:

```
.env
.env.local
```

Chỉ commit file `.env.docker.example` với placeholder values.

## 📊 Health Checks

Các services được cấu hình health check tự động:

- **Database**: `pg_isready` mỗi 10s
- **Backend**: `GET /health` mỗi 30s
- **Frontend**: HTTP check mỗi 30s

Kiểm tra thủ công:

```powershell
# Backend health
curl http://localhost:8000/health

# Kết quả mong đợi:
# {"status":"healthy","version":"1.0.0","environment":"production"}
```
