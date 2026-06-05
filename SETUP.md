# คู่มือติดตั้งระบบค้นหานิติบุคคล DBD
## GitHub Pages + Supabase + Claude AI

---

## สิ่งที่ต้องมี
- บัญชี GitHub (ฟรี)
- บัญชี Supabase (ฟรี) — มีแล้ว ✅
- Anthropic API Key (สำหรับ AI วิเคราะห์)
- Python 3.8+ (สำหรับ import ข้อมูล)

---

## ขั้นตอนที่ 1 — ตั้งค่า Supabase Database

### 1.1 เข้า Supabase Dashboard
ไปที่ https://supabase.com/dashboard → เลือก Project ของคุณ

### 1.2 รัน Schema SQL
1. ไปที่ **SQL Editor** (เมนูซ้าย)
2. คลิก **New query**
3. เปิดไฟล์ `schema.sql` แล้วก็อปเนื้อหาทั้งหมดวางลงไป
4. คลิก **Run** (Ctrl+Enter)
5. ตรวจว่าไม่มี error

### 1.3 เปิด pg_trgm Extension
ถ้า schema.sql รัน error ที่ `pg_trgm`:
1. ไปที่ **Database → Extensions**
2. ค้นหา `pg_trgm` แล้วเปิดใช้งาน
3. รัน schema.sql ใหม่

---

## ขั้นตอนที่ 2 — นำเข้าข้อมูล CSV

### 2.1 ติดตั้ง Python dependencies
```bash
pip install psycopg2-binary
```

### 2.2 หา Database Connection String
1. Supabase Dashboard → **Settings → Database**
2. เลื่อนลงหา **Connection string**
3. เลือก **Transaction pooler** (Mode: Transaction)
4. คัดลอก URI ที่มีหน้าตาแบบนี้:
   ```
   postgresql://postgres.XXXX:[YOUR-PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres
   ```

### 2.3 แก้ไข import_csv.py
เปิดไฟล์ `import_csv.py` แล้วแก้ไขบรรทัดนี้:
```python
DB_URL = "postgresql://postgres.XXXX:YOUR_PASSWORD@..."
```

### 2.4 รัน import script
วางไฟล์ CSV (`ID_ 1,019,360 _DBD_.csv`) ไว้ในโฟลเดอร์เดียวกับ `import_csv.py` แล้วรัน:
```bash
cd dbd-app
python import_csv.py
```

**เวลาที่ใช้**: ประมาณ 5–15 นาที สำหรับ 1M rows
**พื้นที่ที่ใช้**: ~300–400 MB ใน Supabase (อยู่ในขีดจำกัด free tier 500MB)

---

## ขั้นตอนที่ 3 — Deploy Edge Function (AI วิเคราะห์)

### 3.1 ติดตั้ง Supabase CLI
```bash
# macOS
brew install supabase/tap/supabase

# Windows (PowerShell)
scoop install supabase

# หรือดาวน์โหลดจาก https://github.com/supabase/cli/releases
```

### 3.2 Login และ link project
```bash
supabase login
supabase link --project-ref YOUR_PROJECT_REF
```

หา `project-ref` ได้จาก URL ของ Dashboard: `https://supabase.com/dashboard/project/YOUR_PROJECT_REF`

### 3.3 ตั้งค่า Secrets (API Keys ปลอดภัย)
```bash
# Anthropic API Key
supabase secrets set ANTHROPIC_API_KEY=sk-ant-api03-...

# ตรวจสอบ
supabase secrets list
```

### 3.4 Deploy function
```bash
supabase functions deploy analyze --no-verify-jwt
```

ตรวจสอบว่า deploy สำเร็จ:
```bash
supabase functions list
```

---

## ขั้นตอนที่ 4 — แก้ไข index.html

เปิดไฟล์ `index.html` และแก้ไข 3 ค่านี้ใกล้บรรทัดที่ 400+:

```javascript
const SUPABASE_URL      = 'https://YOUR_PROJECT.supabase.co';
const SUPABASE_ANON_KEY = 'YOUR_ANON_KEY';
const ADMIN_PASSWORD    = 'your-secure-password';  // ← เปลี่ยนด้วย!
```

### หา Supabase URL และ Anon Key
Supabase Dashboard → **Settings → API**
- **Project URL** → ใส่ใน `SUPABASE_URL`
- **anon public** key → ใส่ใน `SUPABASE_ANON_KEY`

> ⚠️ **Anon key ปลอดภัย** — เป็น public key ที่ออกแบบมาให้ใช้ใน frontend
> ข้อมูลถูกปกป้องด้วย Row Level Security (RLS) ใน Supabase

---

## ขั้นตอนที่ 5 — Deploy บน GitHub Pages

### 5.1 สร้าง GitHub Repository
1. ไปที่ https://github.com/new
2. ตั้งชื่อ repo เช่น `dbd-search`
3. เลือก **Public** (GitHub Pages ต้องการ Public สำหรับ free account)
4. คลิก **Create repository**

### 5.2 อัปโหลดไฟล์
วิธีที่ง่ายที่สุด — อัปโหลดผ่าน browser:
1. ในหน้า repo คลิก **Add file → Upload files**
2. ลากไฟล์ `index.html` ขึ้นไป
3. เขียน commit message: "Initial deploy"
4. คลิก **Commit changes**

หรือใช้ git:
```bash
git init
git add index.html
git commit -m "Deploy DBD search app"
git remote add origin https://github.com/YOUR_USERNAME/dbd-search.git
git push -u origin main
```

### 5.3 เปิด GitHub Pages
1. ใน repo ไปที่ **Settings → Pages**
2. Source: **Deploy from a branch**
3. Branch: **main** / folder: **/ (root)**
4. คลิก **Save**

รอ 1–3 นาที แล้ว URL จะปรากฏ:
```
https://YOUR_USERNAME.github.io/dbd-search/
```

---

## ขั้นตอนที่ 6 — ทดสอบระบบ

เปิด URL แล้วทดสอบ:
- [ ] ค้นหาชื่อบริษัท เช่น "ซีพี"
- [ ] ค้นหาด้วยเลขทะเบียน
- [ ] กรองด้วยจังหวัด/สถานะ
- [ ] เปิดรายละเอียดบริษัท
- [ ] กดปุ่ม "วิเคราะห์ด้วย AI"
- [ ] เปิด Admin (คลิก logo 5 ครั้ง → ใส่รหัสผ่าน)
- [ ] แชร์ลิงก์ผ่าน LINE

---

## การแชร์ให้ทีม

ส่ง URL นี้ผ่าน LINE:
```
https://YOUR_USERNAME.github.io/dbd-search/
```

หรือแชร์ลิงก์บริษัทเฉพาะ:
```
https://YOUR_USERNAME.github.io/dbd-search/?reg=0105568128251
```

---

## โครงสร้างไฟล์

```
dbd-app/
├── index.html                      ← เว็บแอปหลัก (deploy บน GitHub Pages)
├── schema.sql                      ← Supabase database schema
├── import_csv.py                   ← สคริปต์นำเข้าข้อมูล
├── SETUP.md                        ← คู่มือนี้
└── supabase/
    └── functions/
        └── analyze/
            └── index.ts            ← Edge function สำหรับ AI
```

---

## ข้อมูลที่มีและไม่มี

| ข้อมูล | มี | หมายเหตุ |
|--------|-----|---------|
| ชื่อบริษัท | ✅ | ค้นหาแบบ partial match |
| เลขทะเบียน | ✅ | ค้นหาแบบ exact match |
| ประเภทนิติบุคคล | ✅ | |
| สถานะกิจการ | ✅ | |
| จังหวัด | ✅ | |
| ทุนจดทะเบียน | ✅ | |
| รายได้/กำไร/สินทรัพย์ | ✅ (74%) | บางบริษัทไม่มีข้อมูล |
| ชื่อกรรมการ/ผู้ถือหุ้น | ❌ | ไม่อยู่ใน CSV นี้ |
| ที่อยู่บริษัท | ❌ | ไม่อยู่ใน CSV นี้ |

> หากต้องการข้อมูลกรรมการ สามารถขอข้อมูลเพิ่มเติมจาก DBD หรือใช้ API ของ DBD

---

## Troubleshooting

**ค้นหาแล้วไม่ได้ผล**
→ ตรวจสอบ SUPABASE_URL และ SUPABASE_ANON_KEY ใน index.html

**Import ช้ามาก**
→ ปกติ — 1M rows ใช้เวลา 10-15 นาที

**AI ไม่ทำงาน**
→ ตรวจสอบว่า deploy Edge Function แล้ว และ set ANTHROPIC_API_KEY แล้ว

**Supabase เกิน quota**
→ Free tier: 500MB database, 500K edge function calls/month
→ ถ้าเต็ม สมัคร Pro plan ($25/เดือน) หรือ optimize ข้อมูล

---

## ค่าใช้จ่าย

| บริการ | ค่าใช้จ่าย |
|--------|-----------|
| GitHub Pages | ฟรี |
| Supabase Free Tier | ฟรี (500MB DB, 500K API calls) |
| AI วิเคราะห์ (Claude Haiku) | ~฿0.35 ต่อการวิเคราะห์ 1 ครั้ง |

---

*สร้างด้วย Claude AI — Cowork Mode*
