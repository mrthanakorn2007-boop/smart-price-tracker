import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from supabase import create_client, Client
import os
from dotenv import load_dotenv

load_dotenv()

# --- 1. การตั้งค่าหน้าเว็บ ---
st.set_page_config(page_title="Advanced Price Analytics", layout="wide")
st.title("📊 Advanced Price Analytics Dashboard")

# เชื่อมต่อ Supabase
url = os.environ.get("SUPABASE_URL")
key = os.environ.get("SUPABASE_KEY")
supabase: Client = create_client(url, key)

@st.cache_data(ttl=300)
def get_data():
    response = supabase.table("price_history").select("price, scraped_at, products(name)").execute()
    return response.data

raw_data = get_data()

if raw_data:
    # --- 2. การเตรียมข้อมูล (Data Transformation) ---
    df = pd.DataFrame(raw_data)
    df['product_name'] = df['products'].apply(lambda x: x['name'])
    df['scraped_at'] = pd.to_datetime(df['scraped_at'])
    df = df.sort_values('scraped_at')

    # Sidebar สำหรับเลือกสินค้าและตั้งค่าสถิติ
    st.sidebar.header("Statistical Settings")
    target_product = st.sidebar.selectbox("เลือกสินค้า:", df['product_name'].unique())
    window_size = st.sidebar.slider("Moving Average Window (Days):", 3, 30, 7)

    # กรองข้อมูลเฉพาะสินค้าที่เลือก
    p_df = df[df['product_name'] == target_product].copy()

    # --- 3. การคำนวณสถิติ (Statistical Calculation) ---
    # คำนวณ Moving Average
    p_df['MA'] = p_df['price'].rolling(window=window_size).mean()
    
    # คำนวณค่าเฉลี่ย (Mean) และ ส่วนเบี่ยงเบนมาตรฐาน (SD)
    current_price = p_df['price'].iloc[-1]
    mean_price = p_df['price'].mean()
    std_price = p_df['price'].std()
    
    # คำนวณ Z-Score ของราคาล่าสุด
    z_score = (current_price - mean_price) / std_price if std_price > 0 else 0

    # --- 4. การแสดงผล Metrics ---
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("ราคาปัจจุบัน", f"{current_price:,} ฿")
    col2.metric("ค่าเฉลี่ยรวม (Mean)", f"{mean_price:,.2f} ฿")
    col3.metric("ความผันผวน (SD)", f"{std_price:,.2f} ฿")
    
    # ตีความ Z-Score
    if z_score < -1:
        status = "ถูกกว่าปกติ (Underpriced)"
        color = "normal"
    elif z_score > 1:
        status = "แพงกว่าปกติ (Overpriced)"
        color = "inverse"
    else:
        status = "ราคาปกติ (Normal)"
        color = "off"
    col4.metric("สถานะราคา (Z-Score)", f"{z_score:.2f}", help=status)

    # --- 5. การสร้างกราฟขั้นสูง (Advanced Plotting) ---
    fig = go.Figure()

    # เส้นราคาจริง
    fig.add_trace(go.Scatter(x=p_df['scraped_at'], y=p_df['price'],
                             mode='lines+markers', name='Actual Price',
                             line=dict(color='#1f77b4')))

    # เส้น Moving Average
    fig.add_trace(go.Scatter(x=p_df['scraped_at'], y=p_df['MA'],
                             mode='lines', name=f'{window_size}-Day SMA',
                             line=dict(color='#ff7f0e', dash='dash')))

    fig.update_layout(title=f"Price Analysis: {target_product}",
                      xaxis_title="Date", yaxis_title="Price (Baht)",
                      hovermode="x unified", template="plotly_white")

    st.plotly_chart(fig, use_container_width=True)

    # แสดงคำอธิบายทางสถิติสำหรับพอร์ตโฟลิโอ
    with st.expander("📚 อธิบายหลักการทางสถิติที่ใช้ใน Dashboard นี้"):
        st.write("""
        - **Simple Moving Average (SMA):** ใช้เพื่อลดความผันผวนระยะสั้นและระบุแนวโน้ม (Trend) ของราคาสินค้า
        - **Standard Deviation (SD):** ใช้เป็นตัวบ่งชี้ความเสี่ยงและความมั่นคงของราคา หาก SD ต่ำ แสดงว่าราคามีเสถียรภาพ
        - **Z-Score:** ใช้ระบุตำแหน่งของราคาปัจจุบันในเชิงสถิติเมื่อเทียบกับข้อมูลย้อนหลังทั้งหมด เพื่อช่วยในการตัดสินใจซื้อ (Market Entry)
        """)
else:
    st.error("ไม่พบข้อมูล กรุณารัน Scraper เพื่อเก็บข้อมูลก่อน")