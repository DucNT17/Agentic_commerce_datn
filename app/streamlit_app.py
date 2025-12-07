"""
Streamlit Test App cho Multi-Agent Shopping Assistant.

Chạy với lệnh: 
    cd DATN
    streamlit run app/streamlit_app.py
    
Hoặc từ thư mục app/:
    cd app
    streamlit run streamlit_app.py
"""

import streamlit as st
import sys
import os
from pathlib import Path

# Thêm thư mục gốc vào path để import đúng
# Nếu chạy từ thư mục app/, cần thêm thư mục cha (DATN/) vào path
CURRENT_DIR = Path(__file__).parent.resolve()  # .../DATN/app
ROOT_DIR = CURRENT_DIR.parent.resolve()  # .../DATN

# Thêm cả hai thư mục vào path
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

# Đảm bảo có thể import từ app.*
os.chdir(ROOT_DIR)

from langchain_core.messages import HumanMessage, AIMessage
from app.graph.workflow import shopping_graph, create_initial_state
from app.graph.state import AgentState


# ==============================================================================
# STREAMLIT CONFIG
# ==============================================================================

st.set_page_config(
    page_title="🛒 Shopping AI Assistant",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS styling
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 1rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #666;
        text-align: center;
        margin-bottom: 2rem;
    }
    .stChatMessage {
        padding: 1rem;
        border-radius: 10px;
    }
    .debug-box {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 10px;
        margin: 0.5rem 0;
    }
</style>
""", unsafe_allow_html=True)


# ==============================================================================
# HELPER FUNCTIONS
# ==============================================================================

def initialize_session_state():
    """Khởi tạo session state nếu chưa có."""
    if "messages" not in st.session_state:
        st.session_state.messages = []
    
    if "agent_state" not in st.session_state:
        # State ban đầu của agent workflow
        st.session_state.agent_state = {
            "messages": [],
            "user_request": "",
            "plan": None,
            "product_list": None,
            "final_report": None,
            "report_generated": False,
            "critique": None,
            "next_agent_to_call": None,
            "next_agent": None,
            "previous_agent": None
        }
    
    if "debug_logs" not in st.session_state:
        st.session_state.debug_logs = []


def format_plan(plan: dict) -> str:
    """Format plan dict thành string dễ đọc."""
    if not plan:
        return "Không có"
    
    lines = []
    for key, value in plan.items():
        if value is not None and value != []:
            lines.append(f"  - **{key}**: {value}")
    
    return "\n".join(lines) if lines else "Không có thông tin"


def format_product_list(products: list) -> str:
    """Format danh sách sản phẩm thành string dễ đọc."""
    if not products:
        return "Không có sản phẩm"
    
    lines = []
    for i, product in enumerate(products, 1):
        if hasattr(product, 'name'):
            name = product.name
            price = getattr(product, 'price', 'N/A')
            source = getattr(product, 'source', 'local')
            lines.append(f"{i}. **{name}** - {price:,}đ ({source})" if isinstance(price, (int, float)) else f"{i}. **{name}**")
        elif isinstance(product, dict):
            name = product.get('name', 'Unknown')
            price = product.get('price', 'N/A')
            lines.append(f"{i}. **{name}** - {price}")
        else:
            lines.append(f"{i}. {str(product)[:50]}...")
    
    return "\n".join(lines[:10]) + (f"\n... và {len(products) - 10} sản phẩm khác" if len(products) > 10 else "")


def run_agent_workflow(user_input: str) -> tuple[str, dict]:
    """
    Chạy agent workflow và trả về response + debug info.
    
    Args:
        user_input: Tin nhắn từ người dùng
        
    Returns:
        Tuple (response_text, debug_info)
    """
    # Lấy state hiện tại
    current_state = st.session_state.agent_state.copy()
    
    # Thêm message mới
    current_state["messages"] = current_state.get("messages", []) + [HumanMessage(content=user_input)]
    current_state["user_request"] = user_input
    
    # Invoke workflow
    try:
        final_state = shopping_graph.invoke(current_state)
        
        # Lưu state mới
        st.session_state.agent_state = dict(final_state)
        
        # Lấy response cuối cùng
        response = ""
        if final_state.get("messages"):
            last_msg = final_state["messages"][-1]
            if isinstance(last_msg, AIMessage):
                response = last_msg.content
            elif hasattr(last_msg, 'content'):
                response = last_msg.content
            else:
                response = str(last_msg)
        
        # Debug info
        debug_info = {
            "plan": final_state.get("plan"),
            "product_count": len(final_state.get("product_list") or []),
            "report_generated": final_state.get("report_generated"),
            "previous_agent": final_state.get("previous_agent"),
            "next_agent": final_state.get("next_agent")
        }
        
        return response or "Xin lỗi, đã có lỗi xảy ra.", debug_info
        
    except Exception as e:
        error_msg = f"Lỗi khi chạy workflow: {str(e)}"
        st.error(error_msg)
        return error_msg, {"error": str(e)}


# ==============================================================================
# SIDEBAR
# ==============================================================================

def render_sidebar():
    """Render sidebar với các controls và debug info."""
    with st.sidebar:
        st.markdown("## 🔧 Controls")
        
        # Reset button
        if st.button("🔄 Reset Conversation", use_container_width=True):
            st.session_state.messages = []
            st.session_state.agent_state = {
                "messages": [],
                "user_request": "",
                "plan": None,
                "product_list": None,
                "final_report": None,
                "report_generated": False,
                "critique": None,
                "next_agent_to_call": None,
                "next_agent": None,
                "previous_agent": None
            }
            st.session_state.debug_logs = []
            st.rerun()
        
        st.markdown("---")
        
        # Debug toggle
        show_debug = st.toggle("🐛 Show Debug Info", value=True)
        
        if show_debug:
            st.markdown("## 📊 Agent State")
            
            state = st.session_state.agent_state
            
            # Plan
            with st.expander("📋 Plan", expanded=False):
                st.markdown(format_plan(state.get("plan")))
            
            # Products
            with st.expander(f"📦 Products ({len(state.get('product_list') or [])})", expanded=False):
                st.markdown(format_product_list(state.get("product_list")))
            
            # Flags
            with st.expander("🚩 Flags", expanded=False):
                st.markdown(f"""
                - **report_generated**: `{state.get('report_generated')}`
                - **previous_agent**: `{state.get('previous_agent')}`
                - **next_agent**: `{state.get('next_agent')}`
                - **next_agent_to_call**: `{state.get('next_agent_to_call')}`
                """)
        
        st.markdown("---")
        
        # Example queries
        st.markdown("## 💡 Ví dụ")
        examples = [
            "Xin chào",
            "Tìm laptop gaming dưới 25 triệu",
            "Điện thoại Samsung giá từ 5 đến 10 triệu",
            "Laptop Dell có RTX 4060",
            "So sánh 1 và 2",
        ]
        
        for example in examples:
            if st.button(example, key=f"ex_{example}", use_container_width=True):
                # Thêm vào chat
                st.session_state.messages.append({"role": "user", "content": example})
                # Chạy agent
                response, debug = run_agent_workflow(example)
                st.session_state.messages.append({"role": "assistant", "content": response, "debug": debug})
                st.rerun()


# ==============================================================================
# MAIN CHAT INTERFACE
# ==============================================================================

def render_chat():
    """Render giao diện chat chính."""
    # Header
    st.markdown('<h1 class="main-header">🛒 Shopping AI Assistant</h1>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Trợ lý mua sắm thông minh - Hỗ trợ tìm kiếm và so sánh sản phẩm điện tử</p>', unsafe_allow_html=True)
    
    # Chat container
    chat_container = st.container()
    
    with chat_container:
        # Hiển thị messages
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
                
                # Show debug info if available
                if message["role"] == "assistant" and "debug" in message:
                    debug = message["debug"]
                    if debug and not debug.get("error"):
                        with st.expander("🔍 Debug Info", expanded=False):
                            col1, col2 = st.columns(2)
                            with col1:
                                st.markdown(f"**Products found**: {debug.get('product_count', 0)}")
                                st.markdown(f"**Report generated**: {debug.get('report_generated')}")
                            with col2:
                                st.markdown(f"**Previous agent**: {debug.get('previous_agent')}")
                                st.markdown(f"**Next agent**: {debug.get('next_agent')}")
    
    # Chat input
    if prompt := st.chat_input("Nhập yêu cầu của bạn..."):
        # Hiển thị user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Chạy agent và hiển thị response
        with st.chat_message("assistant"):
            with st.spinner("🤔 Đang xử lý..."):
                response, debug_info = run_agent_workflow(prompt)
            
            st.markdown(response)
            
            # Debug expander
            if debug_info and not debug_info.get("error"):
                with st.expander("🔍 Debug Info", expanded=False):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown(f"**Products found**: {debug_info.get('product_count', 0)}")
                        st.markdown(f"**Report generated**: {debug_info.get('report_generated')}")
                    with col2:
                        st.markdown(f"**Previous agent**: {debug_info.get('previous_agent')}")
                        st.markdown(f"**Next agent**: {debug_info.get('next_agent')}")
        
        # Save assistant message
        st.session_state.messages.append({
            "role": "assistant", 
            "content": response,
            "debug": debug_info
        })


# ==============================================================================
# MAIN
# ==============================================================================

def main():
    """Main entry point."""
    initialize_session_state()
    render_sidebar()
    render_chat()


if __name__ == "__main__":
    main()
