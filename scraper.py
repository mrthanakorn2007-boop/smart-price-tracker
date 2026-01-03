import os
import requests
import statistics
from bs4 import BeautifulSoup
from supabase import create_client, Client
from datetime import datetime, timedelta
from dotenv import load_dotenv
import re
from datetime import datetime, timedelta, timezone

load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")

# CSS Selector สำหรับดึงราคาสินค้า (ปรับตามโครงสร้างเว็บ)
PRICE_SELECTOR = ".price_block strong" 

# ตั้งค่า Supabase
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

def send_discord_alert(message):
    if not DISCORD_WEBHOOK_URL:
        return
    try:
        data = {"content": message, "username": "Smart Price Tracker"}
        requests.post(DISCORD_WEBHOOK_URL, json=data)
        print("✅ ส่งแจ้งเตือน Discord แล้ว")
    except Exception as e:
        print(f"❌ ส่ง Discord ไม่ผ่าน: {e}")

def get_clean_price(soup):
    try:
        price_tag = soup.select_one(PRICE_SELECTOR)
        if not price_tag:
            return None
        
        raw_text = price_tag.get_text()
        print(f"   (เจอข้อความดิบ: {raw_text.strip()[:50]}...)") 
        match = re.search(r'[\d,]+', raw_text)
        
        if match:
            clean_text = match.group().replace(',', '')
            return int(clean_text)
        else:
            return None
            
    except Exception as e:
        print(f"   แปลงตัวเลขไม่ได้: {e}")
        return None

def run_scraper():
    print(f"--- เริ่มต้นการดึงข้อมูล: {datetime.now()} ---")
    
    # 1. ดึงรายการสินค้า
    response = supabase.table("products").select("*").execute()
    products = response.data

    if not products:
        print("⚠️ ไม่พบข้อมูลสินค้าใน Database (เช็ค Supabase ว่าใส่ข้อมูลหรือยัง)")
        return

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9,th;q=0.8',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Referer': 'https://www.google.com/'
    }

    for product in products:
        p_id = product['id'] 
        p_name = product['name']
        p_url = product['url']
        p_target = product['target_price']

        print(f"\n🔎 กำลังเช็ค: {p_name}")

        try:
            # ยิง Request
            page = requests.get(p_url, headers=headers, timeout=15)
            
            if page.status_code != 200:
                print(f"   ❌ เข้าเว็บไม่ได้ (Status Code: {page.status_code})")
                continue

            soup = BeautifulSoup(page.content, 'html.parser')

            # ดึงราคา
            current_price = get_clean_price(soup)
            
            if current_price is None:
                print(f"   ⚠️ หา element ราคาไม่เจอ!")
                print(f"   💾 กำลังบันทึกไฟล์ 'debug.html' เพื่อตรวจสอบ...")
                with open("debug.html", "w", encoding="utf-8") as f:
                    f.write(soup.prettify())
                print("   👉 ลองเปิดไฟล์ debug.html ในโฟลเดอร์ดูว่าหน้าเว็บเป็นยังไง")
                continue
            # -----------------------------------

            print(f"   💰 ราคาปัจจุบัน: {current_price:,} บาท")

            # บันทึกลง DB
            supabase.table("price_history").insert({
                "product_id": p_id,
                "price": current_price
            }).execute()

            # คำนวณค่าเฉลี่ยย้อนหลัง 7 วัน
            date_threshold = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
            history = supabase.table("price_history").select("price").eq("product_id", p_id).gte("scraped_at", date_threshold).execute().data
            
            moving_avg = None
            if history:
                prices = [h['price'] for h in history]
                moving_avg = statistics.mean(prices)

            # แจ้งเตือน
            msg_buffer = []
            if current_price <= p_target:
                msg_buffer.append(f"🎉 **เป้าแตก!** {p_name} เหลือ {current_price:,} (เป้า: {p_target:,})")
            
            if moving_avg and current_price < moving_avg:
                msg_buffer.append(f"📉 **ราคาลง!** ต่ำกว่าเฉลี่ย 7 วัน ({current_price:,} < {moving_avg:,.0f})")

            if msg_buffer:
                full_msg = "\n".join(msg_buffer) + f"\n🔗 [ไปที่สินค้า]({p_url})"
                send_discord_alert(full_msg)

        except Exception as e:
            print(f"   ❌ Error: {e}")

if __name__ == "__main__":
    run_scraper()