"""
Test script cho eBay Browse API integration.
Chạy: python -m app.tests.test_ebay_api
"""

import asyncio
import os
import sys

# Add app directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.services.ebay_service import ebay_service


async def test_ebay_search():
    """Test tìm kiếm sản phẩm trên eBay"""
    
    print("=" * 60)
    print("🔍 TEST: eBay Browse API Search")
    print("=" * 60)
    
    # Kiểm tra cấu hình
    print(f"\n📋 Configuration:")
    print(f"  - Is configured: {ebay_service.is_configured}")
    print(f"  - Has access token: {bool(ebay_service.config.access_token)}")
    print(f"  - Has OAuth credentials: {bool(ebay_service.config.app_id and ebay_service.config.cert_id)}")
    print(f"  - Using sandbox: {ebay_service.config.use_sandbox}")
    print(f"  - USD to VND rate: {ebay_service.config.usd_to_vnd_rate:,.0f}")
    
    if not ebay_service.is_configured:
        print("\n❌ eBay API chưa được cấu hình!")
        print("   Vui lòng thêm các biến sau vào file .env:")
        print("   - EBAY_ACCESS_TOKEN (hoặc)")
        print("   - EBAY_APP_ID + EBAY_CERT_ID")
        return
    
    # Test 1: Tìm kiếm cơ bản
    print("\n" + "-" * 40)
    print("📱 Test 1: Tìm kiếm 'iPhone 15'")
    print("-" * 40)
    
    result = await ebay_service.search_products(
        keywords="iPhone 15",
        limit=5
    )
    
    if "error" in result and result["error"]:
        print(f"❌ Error: {result['error']}")
        if "error_details" in result:
            print(f"   Details: {result['error_details']}")
    else:
        products = result.get("products", [])
        print(f"✅ Tìm thấy {len(products)} sản phẩm (total: {result.get('total', 'N/A')})")
        
        for i, p in enumerate(products[:3], 1):
            print(f"\n  {i}. {p['title'][:60]}...")
            print(f"     💰 ${p['price_usd']:.2f} USD = {p['price_vnd']:,.0f} VND")
            print(f"     📦 Condition: {p.get('condition', 'N/A')}")
            print(f"     📍 Location: {p.get('location', 'N/A')}")
            print(f"     🔗 {p['item_web_url'][:50]}...")
    
    # Test 2: Tìm kiếm với filter giá
    print("\n" + "-" * 40)
    print("💻 Test 2: Tìm kiếm 'laptop gaming' (max $500)")
    print("-" * 40)
    
    result = await ebay_service.search_products(
        keywords="laptop gaming",
        max_price_usd=500,
        limit=3
    )
    
    if "error" in result and result["error"]:
        print(f"❌ Error: {result['error']}")
    else:
        products = result.get("products", [])
        print(f"✅ Tìm thấy {len(products)} sản phẩm")
        
        for i, p in enumerate(products, 1):
            print(f"\n  {i}. {p['title'][:60]}...")
            print(f"     💰 ${p['price_usd']:.2f} USD = {p['price_vnd']:,.0f} VND")
    
    # Cleanup
    await ebay_service.close()
    
    print("\n" + "=" * 60)
    print("✅ Test completed!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_ebay_search())
