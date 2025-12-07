"""
eBay Service - Lấy dữ liệu sản phẩm từ eBay API

Ví dụ sử dụng:
    from app.services.ebay_service import EbayService
    
    # Khởi tạo service (mặc định dùng Sandbox)
    ebay = EbayService(use_sandbox=True)
    
    # Tìm kiếm sản phẩm
    products = ebay.search_items(
        keywords="laptop gaming RTX 4060",
        min_price_usd=500,
        max_price_usd=2000,
        limit=20
    )
    
    # Lấy thông tin chi tiết một sản phẩm
    item = ebay.get_item(item_id="v1234567890")

Cấu hình trong .env:
    EBAY_APP_ID=your_app_id
    EBAY_CERT_ID=your_cert_id
    EBAY_DEV_ID=your_dev_id (optional)
    USD_TO_VND_RATE=26000
"""
import os
import base64
import requests
from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()


class EbayService:
    """
    Service để tương tác với eBay Browse API
    Sử dụng OAuth 2.0 Client Credentials để lấy access token
    """
    
    # eBay API endpoints
    SANDBOX_BASE_URL = "https://api.sandbox.ebay.com"
    PRODUCTION_BASE_URL = "https://api.ebay.com"
    
    SANDBOX_OAUTH_URL = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"
    PRODUCTION_OAUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"
    
    def __init__(self, use_sandbox: bool = True):
        """
        Khởi tạo eBay Service
        
        Args:
            use_sandbox: Sử dụng Sandbox environment (mặc định True)
        """
        self.use_sandbox = use_sandbox
        self.base_url = self.SANDBOX_BASE_URL if use_sandbox else self.PRODUCTION_BASE_URL
        self.oauth_url = self.SANDBOX_OAUTH_URL if use_sandbox else self.PRODUCTION_OAUTH_URL
        
        # Lấy credentials từ environment variables
        self.app_id = os.getenv("EBAY_APP_ID") or os.getenv("EBAY_CLIENT_ID")
        self.cert_id = os.getenv("EBAY_CERT_ID") or os.getenv("EBAY_CLIENT_SECRET")
        self.dev_id = os.getenv("EBAY_DEV_ID")
        
        # Cache cho access token
        self._access_token: Optional[str] = None
        self._token_expires_at: Optional[datetime] = None
        
        # Exchange rate USD to VND (có thể lấy từ API hoặc cấu hình)
        self.usd_to_vnd_rate = float(os.getenv("USD_TO_VND_RATE", "26000"))
    
    def _get_access_token(self) -> str:
        """
        Lấy OAuth 2.0 access token sử dụng Client Credentials grant
        Token được cache để tránh request không cần thiết
        
        Returns:
            Access token string
        """
        # Kiểm tra token cache
        if self._access_token and self._token_expires_at:
            if datetime.now() < self._token_expires_at - timedelta(minutes=5):
                return self._access_token
        
        if not self.app_id or not self.cert_id:
            raise ValueError(
                "EBAY_APP_ID (hoặc EBAY_CLIENT_ID) và EBAY_CERT_ID (hoặc EBAY_CLIENT_SECRET) "
                "phải được cấu hình trong environment variables"
            )
        
        # Tạo Basic Auth header
        credentials = f"{self.app_id}:{self.cert_id}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {encoded_credentials}"
        }
        
        data = {
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope"
        }
        
        try:
            response = requests.post(self.oauth_url, headers=headers, data=data)
            response.raise_for_status()
            
            token_data = response.json()
            self._access_token = token_data["access_token"]
            
            # Cache token với thời gian hết hạn (trừ 5 phút để an toàn)
            expires_in = token_data.get("expires_in", 7200)  # Mặc định 2 giờ
            self._token_expires_at = datetime.now() + timedelta(seconds=expires_in - 300)
            
            return self._access_token
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Lỗi khi lấy eBay access token: {str(e)}")
    
    def _make_api_request(self, endpoint: str, params: Optional[Dict] = None) -> Dict:
        """
        Thực hiện request đến eBay API với authentication
        
        Args:
            endpoint: API endpoint (ví dụ: "/buy/browse/v1/item_summary/search")
            params: Query parameters
            
        Returns:
            JSON response từ API
        """
        token = self._get_access_token()
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US"  # Có thể config
        }
        
        url = f"{self.base_url}{endpoint}"
        
        try:
            response = requests.get(url, headers=headers, params=params)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            raise Exception(f"Lỗi khi gọi eBay API: {str(e)}")
    
    def search_items(
        self,
        keywords: str,
        min_price_usd: Optional[float] = None,
        max_price_usd: Optional[float] = None,
        limit: int = 20,
        category_ids: Optional[List[str]] = None,
        sort: str = "BestMatch"
    ) -> List[Dict[str, Any]]:
        """
        Tìm kiếm sản phẩm trên eBay
        
        Args:
            keywords: Từ khóa tìm kiếm
            min_price_usd: Giá tối thiểu (USD)
            max_price_usd: Giá tối đa (USD)
            limit: Số lượng kết quả (tối đa 200)
            category_ids: Danh sách category IDs
            sort: Cách sắp xếp (BestMatch, PricePlusShippingLowest, PricePlusShippingHighest, etc.)
            
        Returns:
            Danh sách sản phẩm dưới dạng dict
        """
        endpoint = "/buy/browse/v1/item_summary/search"
        
        params = {
            "q": keywords,
            "limit": min(limit, 200),  # eBay giới hạn tối đa 200
            "sort": sort
        }
        
        # Thêm filter giá nếu có
        if min_price_usd is not None or max_price_usd is not None:
            price_filter = []
            if min_price_usd is not None:
                price_filter.append(f"price:[{min_price_usd}..]")
            if max_price_usd is not None:
                price_filter.append(f"price:[..{max_price_usd}]")
            params["filter"] = ",".join(price_filter)
        
        # Thêm category filter nếu có
        if category_ids:
            params["category_ids"] = ",".join(category_ids)
        
        try:
            response = self._make_api_request(endpoint, params)
            items = response.get("itemSummaries", [])
            
            # Chuẩn hóa dữ liệu về format mong đợi
            normalized_items = []
            for item in items:
                normalized_item = self._normalize_item(item)
                normalized_items.append(normalized_item)
            
            return normalized_items
            
        except Exception as e:
            raise Exception(f"Lỗi khi tìm kiếm sản phẩm eBay: {str(e)}")
    
    def get_item(self, item_id: str) -> Dict[str, Any]:
        """
        Lấy thông tin chi tiết của một sản phẩm
        
        Args:
            item_id: eBay item ID
            
        Returns:
            Thông tin chi tiết sản phẩm
        """
        endpoint = f"/buy/browse/v1/item/{item_id}"
        
        try:
            response = self._make_api_request(endpoint)
            return self._normalize_item(response)
        except Exception as e:
            raise Exception(f"Lỗi khi lấy thông tin sản phẩm eBay: {str(e)}")
    
    def _normalize_item(self, item: Dict) -> Dict[str, Any]:
        """
        Chuẩn hóa dữ liệu từ eBay API về format mong đợi
        
        Args:
            item: Item data từ eBay API
            
        Returns:
            Dict đã được chuẩn hóa
        """
        # Lấy giá
        price_value = 0.0
        currency = "USD"
        if "price" in item:
            price_obj = item["price"]
            price_value = float(price_obj.get("value", 0))
            currency = price_obj.get("currency", "USD")
        
        # Convert sang VND
        price_vnd = price_value * self.usd_to_vnd_rate
        
        # Lấy ảnh
        image_url = None
        if "image" in item:
            image_url = item["image"].get("imageUrl")
        elif "thumbnailImages" in item and len(item["thumbnailImages"]) > 0:
            image_url = item["thumbnailImages"][0].get("imageUrl")
        
        # Lấy category
        category_name = "Unknown"
        if "categoryPath" in item:
            category_path = item["categoryPath"]
            if isinstance(category_path, list) and len(category_path) > 0:
                category_name = category_path[-1].get("categoryName", "Unknown")
        elif "primaryCategory" in item:
            category_name = item["primaryCategory"].get("categoryName", "Unknown")
        
        # Lấy brand từ item specifics hoặc title
        brand = None
        if "itemSpecifics" in item:
            for spec in item["itemSpecifics"]:
                if spec.get("name", "").lower() in ["brand", "thương hiệu"]:
                    brand = spec.get("value")
                    break
        
        # Lấy specifications từ itemSpecifics
        specifications = {}
        if "itemSpecifics" in item:
            for spec in item["itemSpecifics"]:
                spec_name = spec.get("name", "")
                spec_value = spec.get("value", "")
                if spec_name and spec_value:
                    specifications[spec_name] = spec_value
        
        # Lấy rating và review count
        rating_score = None
        review_count = None
        if "seller" in item and "feedbackPercentage" in item["seller"]:
            # eBay không cung cấp rating trực tiếp, có thể dùng feedback percentage
            rating_score = item["seller"]["feedbackPercentage"] / 100.0 * 5.0  # Convert to 5-star scale
        
        normalized = {
            "itemId": item.get("itemId", ""),
            "title": item.get("title", ""),
            "itemWebUrl": item.get("itemWebUrl", ""),
            "categoryName": category_name,
            "price": {
                "value": price_value,
                "currency": currency
            },
            "priceVnd": price_vnd,
            "imageUrl": image_url,
            "brand": brand,
            "specifications": specifications,
            "ratingScore": rating_score,
            "reviewCount": review_count,
            "description": item.get("shortDescription") or item.get("description", ""),
            "condition": item.get("condition", ""),
            "conditionId": item.get("conditionId", ""),
            "availability": item.get("availability", {}),
            "seller": item.get("seller", {}),
            "shippingOptions": item.get("shippingOptions", []),
        }
        
        return normalized


# Tạo instance mặc định để sử dụng
ebay_service = EbayService(use_sandbox=True)
