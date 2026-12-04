import asyncio
import base64
import os
import threading
import httpx
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from decimal import Decimal
from dotenv import load_dotenv
from pydantic import BaseModel
from loguru import logger

from app.config import settings

# Load .env from app directory (same directory as this file's parent)
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

# Shared in-process OAuth token cache across EbayService instances/threads
_SHARED_TOKEN_LOCK = threading.Lock()
_SHARED_ACCESS_TOKEN: str = ""
_SHARED_TOKEN_EXPIRES_AT: Optional[datetime] = None


def clear_shared_ebay_token() -> None:
    """Reset shared OAuth token cache (useful in tests)."""
    global _SHARED_ACCESS_TOKEN, _SHARED_TOKEN_EXPIRES_AT
    with _SHARED_TOKEN_LOCK:
        _SHARED_ACCESS_TOKEN = ""
        _SHARED_TOKEN_EXPIRES_AT = None


class EbayConfig(BaseModel):
    """Cấu hình eBay API"""
    # OAuth Credentials
    app_id: str = ""  # Client ID
    dev_id: str = ""
    cert_id: str = ""  # Client Secret
    access_token: str = ""
    
    # API Settings
    base_url: str = "https://api.ebay.com"
    sandbox_url: str = "https://api.sandbox.ebay.com"
    use_sandbox: bool = False
    
    # Token Settings
    token_expires_at: Optional[datetime] = None
    
    # Conversion Rate
    usd_to_vnd_rate: float = 26000.0
    
    @property
    def api_base_url(self) -> str:
        return self.sandbox_url if self.use_sandbox else self.base_url


class EbayProduct(BaseModel):
    """Schema cho sản phẩm từ eBay API"""
    item_id: str
    title: str
    price_usd: float
    price_vnd: Decimal
    currency: str = "USD"
    image_url: Optional[str] = None
    item_web_url: str
    condition: Optional[str] = None
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    seller_username: Optional[str] = None
    seller_feedback_percentage: Optional[float] = None
    location: Optional[str] = None
    shipping_cost_usd: Optional[float] = None
    buying_options: List[str] = []


class EbayService:
    """
    Service để tương tác với eBay Browse API.
    
    Hỗ trợ:
    - Tìm kiếm sản phẩm theo từ khóa
    - Lọc theo giá, danh mục, điều kiện
    - Tự động refresh OAuth token
    """
    
    def __init__(self):
        self.config = EbayConfig(
            app_id=os.getenv("EBAY_APP_ID", ""),
            dev_id=os.getenv("EBAY_DEV_ID", ""),
            cert_id=os.getenv("EBAY_CERT_ID", ""),
            access_token=os.getenv("EBAY_ACCESS_TOKEN", ""),
            usd_to_vnd_rate=settings.usd_to_vnd_rate,
            use_sandbox=False
        )
        self._http_client: Optional[httpx.AsyncClient] = None
    
    @property
    def is_configured(self) -> bool:
        """Kiểm tra xem service đã được cấu hình đầy đủ chưa"""
        # Có access token trực tiếp hoặc có credentials để generate token
        has_direct_token = bool(self.config.access_token)
        has_oauth_creds = bool(self.config.app_id and self.config.cert_id)
        return has_direct_token or has_oauth_creds
    
    async def _get_http_client(self) -> httpx.AsyncClient:
        """Lấy hoặc tạo HTTP client"""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(timeout=30.0)
        return self._http_client
    
    async def close(self):
        """Đóng HTTP client"""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
    
    def _get_base64_credentials(self) -> str:
        """Tạo Base64 encoded credentials cho OAuth"""
        credentials = f"{self.config.app_id}:{self.config.cert_id}"
        return base64.b64encode(credentials.encode()).decode()
    
    async def _refresh_access_token(self) -> bool:
        """
        Lấy Application Access Token mới từ eBay OAuth.
        Sử dụng Client Credentials Grant Flow.
        
        Returns:
            bool: True nếu thành công, False nếu thất bại
        """
        if not self.config.app_id or not self.config.cert_id:
            logger.info("ERROR: Missing EBAY_APP_ID or EBAY_CERT_ID for OAuth")
            return False
        
        token_url = f"{self.config.api_base_url}/identity/v1/oauth2/token"
        
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {self._get_base64_credentials()}"
        }
        
        # Scope cho Browse API
        data = {
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope"
        }
        
        try:
            client = await self._get_http_client()
            response = await client.post(token_url, headers=headers, data=data)
            
            if response.status_code == 200:
                token_data = response.json()
                new_token = token_data.get("access_token", "")
                expires_in = token_data.get("expires_in", 7200)  # Default 2 hours
                expires_at = datetime.now() + timedelta(seconds=expires_in - 300)  # 5 phút buffer
                self.config.access_token = new_token
                self.config.token_expires_at = expires_at
                with _SHARED_TOKEN_LOCK:
                    global _SHARED_ACCESS_TOKEN, _SHARED_TOKEN_EXPIRES_AT
                    _SHARED_ACCESS_TOKEN = new_token
                    _SHARED_TOKEN_EXPIRES_AT = expires_at
                logger.info("eBay OAuth token refreshed, expires in {}s", expires_in)
                return True
            else:
                logger.info(f"ERROR: Failed to refresh eBay token: {response.status_code}")
                logger.info(f"Response: {response.text}")
                return False
                
        except Exception as e:
            logger.info(f"ERROR: Exception while refreshing eBay token: {e}")
            return False
    
    async def _ensure_valid_token(self) -> bool:
        """Đảm bảo có access token hợp lệ (ưu tiên dùng lại token cache dùng chung)."""
        # Kiểm tra cache dùng chung giữa các thread/instance
        with _SHARED_TOKEN_LOCK:
            if (
                _SHARED_ACCESS_TOKEN
                and _SHARED_TOKEN_EXPIRES_AT is not None
                and datetime.now() < _SHARED_TOKEN_EXPIRES_AT
            ):
                self.config.access_token = _SHARED_ACCESS_TOKEN
                self.config.token_expires_at = _SHARED_TOKEN_EXPIRES_AT
                return True

        # Nếu đã có token trên instance và chưa hết hạn
        if self.config.access_token:
            if self.config.token_expires_at is None or datetime.now() < self.config.token_expires_at:
                return True
        
        # Thử refresh token
        return await self._refresh_access_token()
    
    def _convert_to_vnd(self, price_usd: float) -> Decimal:
        """Chuyển đổi giá từ USD sang VND"""
        return Decimal(str(price_usd * self.config.usd_to_vnd_rate))
    
    def _parse_item(self, item: Dict[str, Any]) -> EbayProduct:
        """Parse item JSON từ eBay API thành EbayProduct"""
        price_data = item.get("price", {})
        price_usd = float(price_data.get("value", 0))
        
        # Shipping cost
        shipping_options = item.get("shippingOptions", [])
        shipping_cost = None
        if shipping_options:
            shipping_cost_data = shipping_options[0].get("shippingCost", {})
            shipping_cost = float(shipping_cost_data.get("value", 0)) if shipping_cost_data else None
        
        # Seller info
        seller = item.get("seller", {})
        
        # Image
        image = item.get("image", {})
        thumbnail = item.get("thumbnailImages", [{}])
        image_url = image.get("imageUrl") or (thumbnail[0].get("imageUrl") if thumbnail else None)
        
        # Categories
        categories = item.get("categories", [{}])
        category_id = categories[0].get("categoryId") if categories else None
        category_name = categories[0].get("categoryName") if categories else None
        
        return EbayProduct(
            item_id=item.get("itemId", ""),
            title=item.get("title", ""),
            price_usd=price_usd,
            price_vnd=self._convert_to_vnd(price_usd),
            currency=price_data.get("currency", "USD"),
            image_url=image_url,
            item_web_url=item.get("itemWebUrl", ""),
            condition=item.get("condition", ""),
            category_id=category_id,
            category_name=category_name,
            seller_username=seller.get("username"),
            seller_feedback_percentage=seller.get("feedbackPercentage"),
            location=item.get("itemLocation", {}).get("country"),
            shipping_cost_usd=shipping_cost,
            buying_options=item.get("buyingOptions", [])
        )
    
    async def search_products(
        self,
        keywords: str,
        category_id: Optional[str] = None,
        min_price_usd: Optional[float] = None,
        max_price_usd: Optional[float] = None,
        condition: Optional[str] = None,  # NEW, USED, etc.
        limit: int = 20,
        offset: int = 0,
        sort: Optional[str] = None,  # price, -price, newlyListed, etc.
        marketplace: str = "EBAY_US"
    ) -> Dict[str, Any]:
        """
        Tìm kiếm sản phẩm trên eBay.
        
        Args:
            keywords: Từ khóa tìm kiếm
            category_id: ID danh mục eBay (optional)
            min_price_usd: Giá tối thiểu (USD)
            max_price_usd: Giá tối đa (USD)
            condition: Tình trạng sản phẩm (NEW, USED)
            limit: Số lượng kết quả (max 200)
            offset: Vị trí bắt đầu cho phân trang
            sort: Cách sắp xếp
            marketplace: Marketplace ID (EBAY_US, EBAY_GB, etc.)
            
        Returns:
            Dict với products, total, offset, limit
        """
        if not self.is_configured:
            return {
                "error": "eBay API chưa được cấu hình. Vui lòng thêm EBAY_ACCESS_TOKEN hoặc EBAY_APP_ID + EBAY_CERT_ID vào file .env",
                "products": [],
                "total": 0
            }
        
        # Đảm bảo có token hợp lệ
        if not await self._ensure_valid_token():
            return {
                "error": "Không thể lấy eBay access token. Kiểm tra lại credentials.",
                "products": [],
                "total": 0
            }
        
        # Build URL
        search_url = f"{self.config.api_base_url}/buy/browse/v1/item_summary/search"
        
        # Query params
        params = {
            "q": keywords,
            "limit": min(limit, 200),  # eBay max is 200
            "offset": offset
        }
        
        if category_id:
            params["category_ids"] = category_id
        
        if sort:
            params["sort"] = sort
        
        # Build filter string
        filters = []
        if min_price_usd is not None or max_price_usd is not None:
            price_filter = "price:["
            price_filter += str(min_price_usd) if min_price_usd else ""
            price_filter += ".."
            price_filter += str(max_price_usd) if max_price_usd else ""
            price_filter += "]"
            filters.append(price_filter)
            filters.append("priceCurrency:USD")
        
        if condition:
            filters.append(f"conditions:{{{condition}}}")
        
        if filters:
            params["filter"] = ",".join(filters)
        
        # Headers
        headers = {
            "Authorization": f"Bearer {self.config.access_token}",
            "X-EBAY-C-MARKETPLACE-ID": marketplace,
            "Content-Type": "application/json"
        }
        
        try:
            client = await self._get_http_client()
            response = await client.get(search_url, headers=headers, params=params)
            
            if response.status_code == 200:
                data = response.json()
                items = data.get("itemSummaries", [])
                
                products = [self._parse_item(item) for item in items]
                
                return {
                    "products": [p.model_dump() for p in products],
                    "total": data.get("total", len(products)),
                    "offset": offset,
                    "limit": limit,
                    "href": data.get("href"),
                    "next": data.get("next")
                }
            
            elif response.status_code == 401:
                # Token expired, try refresh
                logger.info("eBay token expired, attempting refresh...")
                if await self._refresh_access_token():
                    # Retry request
                    headers["Authorization"] = f"Bearer {self.config.access_token}"
                    response = await client.get(search_url, headers=headers, params=params)
                    if response.status_code == 200:
                        data = response.json()
                        items = data.get("itemSummaries", [])
                        products = [self._parse_item(item) for item in items]
                        return {
                            "products": [p.model_dump() for p in products],
                            "total": data.get("total", len(products)),
                            "offset": offset,
                            "limit": limit
                        }
                
                return {
                    "error": "eBay authentication failed",
                    "products": [],
                    "total": 0
                }
            
            else:
                error_data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
                return {
                    "error": f"eBay API error: {response.status_code}",
                    "error_details": error_data,
                    "products": [],
                    "total": 0
                }
                
        except Exception as e:
            logger.info(f"ERROR: Exception during eBay search: {e}")
            return {
                "error": f"Exception: {str(e)}",
                "products": [],
                "total": 0
            }
    
    async def get_item_details(self, item_id: str, marketplace: str = "EBAY_US") -> Dict[str, Any]:
        """
        Lấy thông tin chi tiết của một sản phẩm từ eBay.
        
        Args:
            item_id: ID sản phẩm eBay (ví dụ: v1|123456789|0)
            marketplace: Marketplace ID
            
        Returns:
            Dict với thông tin chi tiết sản phẩm bao gồm specifications
        """
        if not await self._ensure_valid_token():
            return {"error": "Không thể lấy eBay access token"}
        
        # Build URL
        item_url = f"{self.config.api_base_url}/buy/browse/v1/item/{item_id}"
        
        headers = {
            "Authorization": f"Bearer {self.config.access_token}",
            "X-EBAY-C-MARKETPLACE-ID": marketplace
        }
        
        try:
            client = await self._get_http_client()
            response = await client.get(item_url, headers=headers)
            
            if response.status_code == 200:
                item = response.json()
                
                # Parse specifications from localizedAspects
                specifications = {}
                for aspect in item.get("localizedAspects", []):
                    name = aspect.get("name", "")
                    value = aspect.get("value", "")
                    if name and value:
                        # Chuẩn hóa key
                        key = name.lower().replace(" ", "_")
                        specifications[key] = value
                
                # Get price
                price_data = item.get("price", {})
                price_usd = float(price_data.get("value", 0))
                
                # Get images
                images = []
                if item.get("image"):
                    images.append(item["image"].get("imageUrl"))
                for img in item.get("additionalImages", []):
                    if img.get("imageUrl"):
                        images.append(img["imageUrl"])
                
                return {
                    "item_id": item.get("itemId"),
                    "title": item.get("title"),
                    "price_usd": price_usd,
                    "price_vnd": float(self._convert_to_vnd(price_usd)),
                    "currency": price_data.get("currency", "USD"),
                    "condition": item.get("condition"),
                    "condition_description": item.get("conditionDescription"),
                    "description": item.get("description", "")[:500],  # Truncate long descriptions
                    "brand": item.get("brand"),
                    "mpn": item.get("mpn"),  # Manufacturer Part Number
                    "gtin": item.get("gtin"),  # Global Trade Item Number
                    "specifications": specifications,
                    "image_url": images[0] if images else None,
                    "images": images[:5],  # Max 5 images
                    "item_web_url": item.get("itemWebUrl"),
                    "seller": {
                        "username": item.get("seller", {}).get("username"),
                        "feedback_percentage": item.get("seller", {}).get("feedbackPercentage"),
                        "feedback_score": item.get("seller", {}).get("feedbackScore")
                    },
                    "location": item.get("itemLocation", {}).get("country"),
                    "shipping_options": [
                        {
                            "type": opt.get("shippingServiceCode"),
                            "cost": float(opt.get("shippingCost", {}).get("value", 0))
                        }
                        for opt in item.get("shippingOptions", [])[:3]
                    ]
                }
            
            elif response.status_code == 404:
                return {"error": f"Sản phẩm không tồn tại: {item_id}"}
            
            else:
                return {"error": f"eBay API error: {response.status_code}"}
                
        except Exception as e:
            return {"error": f"Exception: {str(e)}"}
    
    async def search_products_with_details(
        self,
        keywords: str,
        limit: int = 10,
        min_price_usd: Optional[float] = None,
        max_price_usd: Optional[float] = None,
        marketplace: str = "EBAY_US"
    ) -> Dict[str, Any]:
        """
        Tìm kiếm sản phẩm và lấy thông tin chi tiết cho mỗi sản phẩm.
        
        Lưu ý: Chậm hơn search_products vì phải gọi API thêm cho mỗi item.
        
        Args:
            keywords: Từ khóa tìm kiếm
            limit: Số lượng sản phẩm (max 10 để tránh quá nhiều API calls)
            min_price_usd: Giá tối thiểu (USD)
            max_price_usd: Giá tối đa (USD)
            marketplace: Marketplace ID
            
        Returns:
            Dict với products có đầy đủ specifications
        """
        # Giới hạn để tránh quá nhiều API calls
        limit = min(limit, 10)
        
        # Bước 1: Tìm kiếm sản phẩm
        search_result = await self.search_products(
            keywords=keywords,
            limit=limit,
            min_price_usd=min_price_usd,
            max_price_usd=max_price_usd,
            marketplace=marketplace
        )
        
        if "error" in search_result and search_result["error"]:
            return search_result
        
        products = search_result.get("products", [])
        
        if not products:
            return {"products": [], "total": 0}
        
        # Bước 2: Lấy chi tiết song song (giới hạn concurrency tránh chạm rate limit eBay)
        semaphore = asyncio.Semaphore(5)

        async def _fetch_one(product: Dict[str, Any]) -> Dict[str, Any]:
            item_id = product.get("item_id")
            if not item_id:
                product["specifications"] = {}
                return product
            async with semaphore:
                logger.debug("Fetching eBay details for: {}", product.get("title", "")[:40])
                try:
                    details = await self.get_item_details(item_id, marketplace)
                    if isinstance(details, dict) and "error" not in details:
                        return details
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed fetching eBay details for {}: {}", item_id, exc)
                product["specifications"] = {}
                return product

        detailed_products = list(await asyncio.gather(*(_fetch_one(p) for p in products)))
        
        return {
            "products": detailed_products,
            "total": len(detailed_products)
        }


# Singleton instance
ebay_service = EbayService()

