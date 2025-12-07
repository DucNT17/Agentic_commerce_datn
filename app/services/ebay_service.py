import os
import requests
import base64
from typing import Optional, Dict, List, Any
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv()


class EbayService:
    """
    Service để tương tác với eBay API
    Hỗ trợ OAuth token generation và các API endpoints để lấy dữ liệu sản phẩm
    """
    
    # Sandbox endpoints
    SANDBOX_OAUTH_URL = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"
    SANDBOX_BROWSE_API = "https://api.sandbox.ebay.com/buy/browse/v1"
    
    # Production endpoints
    PRODUCTION_OAUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"
    PRODUCTION_BROWSE_API = "https://api.ebay.com/buy/browse/v1"
    
    def __init__(self, use_sandbox: bool = True):
        """
        Khởi tạo eBay Service
        
        Args:
            use_sandbox: Sử dụng sandbox environment (mặc định True)
        """
        self.use_sandbox = use_sandbox
        
        # Lấy credentials từ environment variables
        self.app_id = os.getenv("EBAY_APP_ID") or os.getenv("EBAY_CLIENT_ID")
        self.dev_id = os.getenv("EBAY_DEV_ID")
        self.cert_id = os.getenv("EBAY_CERT_ID") or os.getenv("EBAY_CLIENT_SECRET")
        self.access_token = os.getenv("EBAY_ACCESS_TOKEN")
        
        # Xác định base URLs
        if use_sandbox:
            self.oauth_url = self.SANDBOX_OAUTH_URL
            self.browse_api_base = self.SANDBOX_BROWSE_API
        else:
            self.oauth_url = self.PRODUCTION_OAUTH_URL
            self.browse_api_base = self.PRODUCTION_BROWSE_API
        
        # Cache cho access token
        self._cached_token = None
        self._token_expires_at = None
    
    def _get_oauth_token(self) -> str:
        """
        Lấy OAuth access token từ eBay API
        Sử dụng Client Credentials grant type
        
        Returns:
            Access token string
        """
        # Nếu đã có token và chưa hết hạn, trả về token cached
        if self._cached_token and self._token_expires_at:
            if datetime.now() < self._token_expires_at:
                return self._cached_token
        
        if not self.app_id or not self.cert_id:
            raise ValueError(
                "EBAY_APP_ID (hoặc EBAY_CLIENT_ID) và EBAY_CERT_ID (hoặc EBAY_CLIENT_SECRET) "
                "phải được cấu hình trong file .env"
            )
        
        # Tạo Basic Auth header
        credentials = f"{self.app_id}:{self.cert_id}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {encoded_credentials}"
        }
        
        # Grant type cho Client Credentials
        data = {
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope"
        }
        
        try:
            response = requests.post(self.oauth_url, headers=headers, data=data)
            response.raise_for_status()
            
            token_data = response.json()
            access_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 7200)  # Mặc định 2 giờ
            
            # Cache token
            self._cached_token = access_token
            self._token_expires_at = datetime.now() + timedelta(seconds=expires_in - 300)  # Trừ 5 phút để an toàn
            
            return access_token
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Lỗi khi lấy OAuth token từ eBay: {str(e)}")
    
    def _get_access_token(self) -> str:
        """
        Lấy access token (ưu tiên từ env, nếu không có thì generate OAuth token)
        
        Returns:
            Access token string
        """
        if self.access_token:
            # Loại bỏ "Bearer " prefix nếu có
            return self.access_token.replace("Bearer ", "").strip()
        return self._get_oauth_token()
    
    def _get_headers(self) -> Dict[str, str]:
        """
        Tạo headers cho API requests
        
        Returns:
            Dictionary chứa headers
        """
        token = self._get_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US"  # Bắt buộc cho Browse API
        }
    
    def search_products(
        self,
        keywords: str,
        limit: int = 20,
        offset: int = 0,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        category_ids: Optional[List[str]] = None,
        sort: str = "BestMatch",
        filter_: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Tìm kiếm sản phẩm trên eBay
        
        Args:
            keywords: Từ khóa tìm kiếm
            limit: Số lượng kết quả (mặc định 20, tối đa 200)
            offset: Offset cho pagination
            min_price: Giá tối thiểu (USD)
            max_price: Giá tối đa (USD)
            category_ids: Danh sách category IDs
            sort: Cách sắp xếp (BestMatch, PricePlusShippingLowest, PricePlusShippingHighest, etc.)
            filter_: Filter string theo eBay API format
        
        Returns:
            Dictionary chứa kết quả tìm kiếm
        """
        url = f"{self.browse_api_base}/item_summary/search"
        
        params = {
            "q": keywords,
            "limit": min(limit, 200),  # eBay giới hạn tối đa 200
            "offset": offset,
            "sort": sort
        }
        
        # Thêm price filters nếu có
        if min_price is not None:
            params["filter"] = f"price:[{min_price}.."
            if max_price is not None:
                params["filter"] = f"price:[{min_price}..{max_price}]"
        elif max_price is not None:
            params["filter"] = f"price:[..{max_price}]"
        
        # Thêm category filter nếu có
        if category_ids:
            category_filter = ",".join(category_ids)
            if "filter" in params:
                params["filter"] += f",categoryIds:{{{category_filter}}}"
            else:
                params["filter"] = f"categoryIds:{{{category_filter}}}"
        
        # Thêm custom filter nếu có
        if filter_:
            if "filter" in params:
                params["filter"] += f",{filter_}"
            else:
                params["filter"] = filter_
        
        try:
            response = requests.get(url, headers=self._get_headers(), params=params)
            response.raise_for_status()
            
            return response.json()
            
        except requests.exceptions.HTTPError as e:
            if response.status_code == 204:
                return {"itemSummaries": [], "total": 0}
            raise Exception(f"Lỗi HTTP khi tìm kiếm sản phẩm: {response.status_code} - {response.text}")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Lỗi khi tìm kiếm sản phẩm: {str(e)}")
    
    def get_product(self, item_id: str) -> Dict[str, Any]:
        """
        Lấy thông tin chi tiết của một sản phẩm
        
        Args:
            item_id: eBay item ID
        
        Returns:
            Dictionary chứa thông tin chi tiết sản phẩm
        """
        url = f"{self.browse_api_base}/item/{item_id}"
        
        try:
            response = requests.get(url, headers=self._get_headers())
            response.raise_for_status()
            
            return response.json()
            
        except requests.exceptions.HTTPError as e:
            raise Exception(f"Lỗi HTTP khi lấy thông tin sản phẩm: {response.status_code} - {response.text}")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Lỗi khi lấy thông tin sản phẩm: {str(e)}")
    
    def get_product_by_legacy_id(self, legacy_item_id: str) -> Dict[str, Any]:
        """
        Lấy thông tin sản phẩm bằng legacy item ID
        
        Args:
            legacy_item_id: Legacy eBay item ID
        
        Returns:
            Dictionary chứa thông tin chi tiết sản phẩm
        """
        url = f"{self.browse_api_base}/item/get_item_by_legacy_id"
        
        params = {
            "legacy_item_id": legacy_item_id
        }
        
        try:
            response = requests.get(url, headers=self._get_headers(), params=params)
            response.raise_for_status()
            
            return response.json()
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Lỗi khi lấy thông tin sản phẩm bằng legacy ID: {str(e)}")
    
    def normalize_product(self, ebay_item: Dict[str, Any]) -> Dict[str, Any]:
        """
        Chuẩn hóa dữ liệu sản phẩm từ eBay API về format chuẩn
        
        Args:
            ebay_item: Dictionary từ eBay API response
        
        Returns:
            Dictionary đã được chuẩn hóa
        """
        # Xử lý price
        price_info = ebay_item.get("price", {})
        price_value = float(price_info.get("value", 0))
        currency = price_info.get("currency", "USD")
        
        # Convert USD to VND (tỷ giá mặc định 26000, có thể config)
        exchange_rate = float(os.getenv("USD_TO_VND_RATE", "26000"))
        price_vnd = price_value * exchange_rate
        
        # Xử lý images
        image_url = None
        if "image" in ebay_item:
            image_url = ebay_item["image"].get("imageUrl")
        elif "thumbnailImages" in ebay_item and ebay_item["thumbnailImages"]:
            image_url = ebay_item["thumbnailImages"][0].get("imageUrl")
        
        # Xử lý category
        category_name = "Unknown"
        if "categoryPath" in ebay_item:
            category_path = ebay_item["categoryPath"]
            if isinstance(category_path, list) and len(category_path) > 0:
                category_name = category_path[-1].get("categoryName", "Unknown")
        elif "category" in ebay_item:
            category_name = ebay_item["category"].get("categoryName", "Unknown")
        
        # Xử lý specifications từ item specifics
        specifications = {}
        if "itemSpecifics" in ebay_item:
            for spec in ebay_item["itemSpecifics"]:
                spec_name = spec.get("name", "")
                spec_value = spec.get("value", "")
                if spec_name and spec_value:
                    # Chuẩn hóa key name
                    normalized_key = spec_name.lower().replace(" ", "_")
                    specifications[normalized_key] = spec_value
        
        # Xử lý brand
        brand = None
        if "brand" in ebay_item:
            brand = ebay_item["brand"]
        elif "itemSpecifics" in ebay_item:
            for spec in ebay_item["itemSpecifics"]:
                if spec.get("name", "").lower() == "brand":
                    brand = spec.get("value")
                    break
        
        # Xử lý rating và reviews
        rating_score = None
        review_count = None
        if "seller" in ebay_item:
            seller = ebay_item["seller"]
            if "feedbackPercentage" in seller:
                rating_score = seller["feedbackPercentage"] / 100.0 * 5.0  # Convert to 5-star scale
            if "feedbackScore" in seller:
                review_count = seller["feedbackScore"]
        
        # Xử lý availability
        is_available = ebay_item.get("itemEndDate") is None  # Nếu có endDate thì có thể đã kết thúc
        
        # Tạo normalized product dict
        normalized = {
            "itemId": ebay_item.get("itemId"),
            "title": ebay_item.get("title", ""),
            "itemWebUrl": ebay_item.get("itemWebUrl", ""),
            "categoryName": category_name,
            "price": {
                "value": price_value,
                "currency": currency
            },
            "price_vnd": price_vnd,
            "brand": brand,
            "imageUrl": image_url,
            "specifications": specifications,
            "ratingScore": rating_score,
            "reviewCount": review_count,
            "is_available": is_available,
            "description": ebay_item.get("shortDescription") or ebay_item.get("description", ""),
            "condition": ebay_item.get("condition", ""),
            "conditionId": ebay_item.get("conditionId"),
            "seller": ebay_item.get("seller", {}),
            "shippingOptions": ebay_item.get("shippingOptions", []),
        }
        
        return normalized


# Tạo instance mặc định để sử dụng trong các module khác
ebay_service = EbayService(use_sandbox=True)
