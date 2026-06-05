"""
DBD Company Data Import Script
================================
นำเข้าข้อมูลจาก CSV ไปยัง Supabase PostgreSQL
รองรับ 1M+ rows ด้วย batch insert

ติดตั้ง dependencies:
  pip install psycopg2-binary pandas python-dotenv

Run:
  python import_csv.py
"""

import csv
import os
import time
import sys
from datetime import datetime

# ============================================================
# CONFIG - แก้ไขค่าเหล่านี้ให้ตรงกับ Supabase ของคุณ
# ============================================================

# หา Database URL ได้ที่: Supabase Dashboard > Settings > Database > Connection string
# เลือก "Transaction pooler" แล้วกรอก password
DB_URL = "postgresql://postgres.jffmbfsckkentfnvdkzk:DBDsearch2024!Secure#@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres"

# CSV file path
CSV_FILE = "ID_ 1,019,360 _DBD_.csv"

# Batch size (แนะนำ 500-1000)
BATCH_SIZE = 1000

# ============================================================
# STATUS MAPPING
# ============================================================
STATUS_MAP = {
    'ยังดำเนินกิจการอยู่': 'ยังดำเนินกิจการอยู่',
    'หยุดประกอบกิจการชั่วคราว': 'หยุดประกอบกิจการชั่วคราว',
    'ยกเลิกการจดทะเบียน': 'ยกเลิกการจดทะเบียน',
    'เลิกกิจการ': 'เลิกกิจการ',
    'ชำระบัญชี': 'ชำระบัญชี',
    'ถูกถอนทะเบียน': 'ถูกถอนทะเบียน',
    'ล้มละลาย': 'ล้มละลาย',
    '8': 'ยังดำเนินกิจการอยู่',  # DBD code
    '9': 'หยุดประกอบกิจการชั่วคราว',  # DBD code
    'A': 'ยกเลิกการจดทะเบียน',
    'B': 'ชำระบัญชี',
    'D': 'ถูกถอนทะเบียน',
}


def calculate_risk_score(status, capital, revenue, profit, entity_type):
    """
    คำนวณคะแนนความเสี่ยง 0-100 (สูง = เสี่ยงมาก)
    """
    score = 0

    # 1. Status score (0-45)
    status_scores = {
        'ยังดำเนินกิจการอยู่': 0,
        'หยุดประกอบกิจการชั่วคราว': 30,
        'ยกเลิกการจดทะเบียน': 40,
        'เลิกกิจการ': 45,
        'ชำระบัญชี': 45,
        'ถูกถอนทะเบียน': 45,
        'ล้มละลาย': 45,
    }
    score += status_scores.get(status, 20)

    # 2. Capital score (0-20)
    if capital is None:
        score += 15
    elif capital >= 10_000_000:   # 10M+
        score += 0
    elif capital >= 1_000_000:    # 1M-10M
        score += 5
    elif capital >= 100_000:      # 100K-1M
        score += 10
    else:                         # < 100K
        score += 20

    # 3. Revenue score (0-20)
    if revenue is None:
        score += 10
    elif revenue == 0:
        score += 15
    elif revenue > 0 and capital and revenue >= capital * 0.5:
        score += 0   # Good revenue relative to capital
    else:
        score += 5

    # 4. Profit score (0-15)
    if profit is None:
        score += 5
    elif profit > 0:
        score += 0
    elif profit < 0:
        score += 15
    else:
        score += 5

    score = min(100, max(0, score))
    return score


def get_risk_level(score):
    if score <= 25:
        return 'ต่ำ'
    elif score <= 50:
        return 'ปานกลาง'
    elif score <= 75:
        return 'สูง'
    else:
        return 'สูงมาก'


def parse_number(val):
    if not val or val.strip() == '':
        return None
    try:
        return float(val.replace(',', '').strip())
    except ValueError:
        return None


def import_data():
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError:
        print("❌ ต้องติดตั้ง psycopg2-binary ก่อน:")
        print("   pip install psycopg2-binary")
        sys.exit(1)

    print(f"🔗 เชื่อมต่อ Supabase Database...")
    try:
        conn = psycopg2.connect(DB_URL)
        cur = conn.cursor()
        print("✅ เชื่อมต่อสำเร็จ")
    except Exception as e:
        print(f"❌ เชื่อมต่อไม่สำเร็จ: {e}")
        print("\n💡 วิธีแก้:")
        print("   1. ไปที่ Supabase Dashboard > Settings > Database")
        print("   2. คัดลอก Connection string (Transaction pooler)")
        print("   3. แก้ไข DB_URL ในไฟล์นี้")
        sys.exit(1)

    # Check if already imported
    cur.execute("SELECT COUNT(*) FROM companies")
    existing = cur.fetchone()[0]
    if existing > 0:
        print(f"⚠️  มีข้อมูลอยู่แล้ว {existing:,} rows")
        answer = input("ต้องการล้างข้อมูลและ import ใหม่? (yes/no): ")
        if answer.lower() == 'yes':
            cur.execute("TRUNCATE TABLE companies RESTART IDENTITY CASCADE")
            conn.commit()
            print("✅ ล้างข้อมูลเดิมแล้ว")
        else:
            print("ยกเลิก")
            return

    insert_sql = """
        INSERT INTO companies
          (reg_number, name, entity_type, status, business_code,
           business_name, province, capital, revenue, profit,
           assets, equity, risk_score, risk_level)
        VALUES %s
        ON CONFLICT (reg_number) DO UPDATE SET
          name         = EXCLUDED.name,
          status       = EXCLUDED.status,
          capital      = EXCLUDED.capital,
          revenue      = EXCLUDED.revenue,
          profit       = EXCLUDED.profit,
          assets       = EXCLUDED.assets,
          equity       = EXCLUDED.equity,
          risk_score   = EXCLUDED.risk_score,
          risk_level   = EXCLUDED.risk_level,
          updated_at   = NOW()
    """

    print(f"\n📂 เปิดไฟล์: {CSV_FILE}")
    print(f"📦 Batch size: {BATCH_SIZE:,} rows")
    print(f"⏳ กำลัง import... (อาจใช้เวลา 5-15 นาที)\n")

    start_time = time.time()
    total_rows = 0
    batch = []
    errors = 0

    with open(CSV_FILE, encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f)
        next(reader)  # skip header

        for row in reader:
            if len(row) < 9:
                errors += 1
                continue

            reg_number   = row[1].strip()
            name         = row[2].strip()
            entity_type  = row[3].strip()
            raw_status   = row[4].strip()
            business_code = row[5].strip()
            business_name = row[6].strip()
            province     = row[7].strip()
            capital      = parse_number(row[8]) if len(row) > 8 else None
            revenue      = parse_number(row[9]) if len(row) > 9 else None
            profit       = parse_number(row[10]) if len(row) > 10 else None
            assets       = parse_number(row[11]) if len(row) > 11 else None
            equity       = parse_number(row[12]) if len(row) > 12 else None

            if not reg_number or not name:
                errors += 1
                continue

            status = STATUS_MAP.get(raw_status, raw_status)
            risk_score = calculate_risk_score(status, capital, revenue, profit, entity_type)
            risk_level = get_risk_level(risk_score)

            batch.append((
                reg_number, name, entity_type, status, business_code,
                business_name, province, capital, revenue, profit,
                assets, equity, risk_score, risk_level
            ))

            if len(batch) >= BATCH_SIZE:
                try:
                    psycopg2.extras.execute_values(cur, insert_sql, batch)
                    conn.commit()
                    total_rows += len(batch)
                    elapsed = time.time() - start_time
                    rate = total_rows / elapsed
                    remaining = (1_019_360 - total_rows) / rate if rate > 0 else 0
                    print(f"\r  ✅ {total_rows:>8,} rows | "
                          f"{elapsed:.0f}s elapsed | "
                          f"~{remaining:.0f}s remaining  ", end='', flush=True)
                    batch = []
                except Exception as e:
                    print(f"\n⚠️  Batch error: {e}")
                    conn.rollback()
                    errors += len(batch)
                    batch = []

        # Insert remaining
        if batch:
            try:
                psycopg2.extras.execute_values(cur, insert_sql, batch)
                conn.commit()
                total_rows += len(batch)
            except Exception as e:
                print(f"\n⚠️  Final batch error: {e}")
                errors += len(batch)

    elapsed = time.time() - start_time
    print(f"\n\n{'='*50}")
    print(f"✅ Import เสร็จสมบูรณ์!")
    print(f"   Total rows: {total_rows:,}")
    print(f"   Errors:     {errors:,}")
    print(f"   Time:       {elapsed:.0f} วินาที ({elapsed/60:.1f} นาที)")
    print(f"   Rate:       {total_rows/elapsed:.0f} rows/sec")
    print(f"{'='*50}")

    # Final count
    cur.execute("SELECT COUNT(*) FROM companies")
    db_count = cur.fetchone()[0]
    print(f"\n📊 จำนวนข้อมูลใน Database: {db_count:,} บริษัท")

    cur.close()
    conn.close()


if __name__ == '__main__':
    # Check CSV file exists
    if not os.path.exists(CSV_FILE):
        # Try finding it
        for f in os.listdir('.'):
            if 'DBD' in f and f.endswith('.csv'):
                CSV_FILE = f
                break
        else:
            print(f"❌ ไม่พบไฟล์ CSV: {CSV_FILE}")
            print("   วางไฟล์ CSV ไว้ในโฟลเดอร์เดียวกับ script นี้")
            sys.exit(1)

    import_data()
