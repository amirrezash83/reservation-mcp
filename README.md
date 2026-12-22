# Reservation Builder MCP

سرور **MCP** مبتنی بر `FastMCP` برای کشف نیازمندی‌ها، تخمین توکن/هزینه و منابع، اعتبارسنجی مشخصات (`YAML`) و تولید زیرساخت سیستم‌های رزرواسیون ماژولار و چندحوزه‌ای. این ریپو هم‌زمان میزبان مجموعه‌ای از اسکیل‌های تخصصی (ماشین وضعیت، دیتابیس PostgreSQL، API فست‌اپی، پرداخت/BNPL، پیامک، تقویم گوگل، پنل ادمین، نقشه بصری و استقرار) است.

## قابلیت‌های کلیدی
* **کشف دو مرحله‌ای و تطبیقی:** کشف نیازمندی‌های کسب‌وکار در ۲۰ حوزه و ۵ آرکتایپ (`A`–`E`) و کشف فنی متناسب با سطح دانش (`non_technical`، `developer`، `system_expert`).
* **تخمین شفاف و گیت تایید:** برآورد توکن، بازه هزینه بر اساس `pricing.yaml`، حجم پیامک ماهانه و تیر سرور، همراه با `fingerprint` برای باطل شدن خودکار تایید در صورت تغییر نیازمندی‌ها.
* **اعتبارسنجی متقاطع Specها:** اجرای اسکریپت‌های `validate_*.py` از طریق `validate_spec` (به‌ویژه cross-check با `workflow.yaml`) و مسدود کردن تولید کانفیگ/دیپلوی در صورت نامعتبر بودن مشخصات.
* **گیت انسانی برای دیپلوی:** نیاز به تایید صریح (`human_approved=True`) پیش از اجرای استقرار.
* **ذخیره‌سازی اتمیک Workspace:** نگهداری وضعیت پروژه به صورت JSON با جایگزینی اتمیک و محافظت در برابر path traversal.

## نصب و اجرا
```bash
python -m venv .venv
source .venv/bin/activate   # در ویندوز: .venv\Scripts\activate
pip install -e ".[dev]"

# اجرای سرور MCP (stdio)
RB_WORKSPACE=./workspace reservation-builder-mcp

# اجرای تست‌ها
pytest
```

برای اشاره به پوشه اسکیل‌ها در محیط‌های سفارشی می‌توانید `RB_SKILLS_DIR` را تنظیم کنید (در غیر این صورت از `_skills` داخل پکیج یا `skills/` در ریشه استفاده می‌شود).

### اتصال به کلاینت‌های MCP
```json
{
  "mcpServers": {
    "reservation-builder": {
      "command": "reservation-builder-mcp",
      "env": {
        "RB_WORKSPACE": "/path/to/workspace"
      }
    }
  }
}
```

## ساختار مخزن
* `src/rbmcp/server.py`: تعریف ابزارهای MCP و گیت فازها / تاییدها
* `src/rbmcp/models.py`: مدل‌های Pydantic، فازهای خط لوله و وضعیت پروژه
* `src/rbmcp/catalog.py`: فهرست ۲۰ حوزه، فیچرهای قابل انتخاب (شامل `visual_map_picker`) و ارائه‌دهندگان پیامک/پرداخت
* `src/rbmcp/estimator.py` و `src/rbmcp/pricing.yaml`: تخمین توکن، هزینه، پیامک و مشخصات سرور
* `src/rbmcp/skills.py`: فهرست‌سازی، مطالعه امن فایل‌های اسکیل و اجرای validatorها
* `src/rbmcp/state.py`: مدیریت Workspace فایل‌محور و آرتیفکت‌ها
* `src/rbmcp/generators.py`: تولید قالب‌های اولیه `PRD.md`، `ARCHITECTURE.md`، `config.yaml`، `docker-compose.yml` و `.env.example`
* `skills/`: اسکیل‌های تخصصی همراه با `references/`، `assets/` و `scripts/`
* `tests/`: تست‌های جریان کامل، گیت تخمین/تایید و اعتبارسنجی اسکیل‌ها

## جریان کار ابزارها
1. **کشف کسب‌وکار:** `start_business_discovery` ⬅️ `get_feature_catalog` ⬅️ `submit_business_requirements`
2. **کشف فنی و تخمین:** `start_technical_discovery` ⬅️ `submit_technical_requirements` ⬅️ `estimate_token_and_cost` ⬅️ `approve_estimate`
3. **تولید و اعتبارسنجی:** `validate_spec` (برای `workflow.yaml` و specهای فعال) ⬅️ `generate_prd` ⬅️ `generate_architecture` ⬅️ `generate_reservation_config`
4. **استقرار و بررسی:** `deploy_reservation_system(human_approved=True)` ⬅️ `test_reservation_system` ⬅️ `get_deployment_status`

## وضعیت فعلی و محدودیت‌ها
* **هسته MCP و اعتبارسنجی:** پیاده‌سازی شده و دارای تست‌های `pytest` است.
* **اجرای استقرار و تست خودکار:** `deploy_reservation_system` گیت تایید انسانی دارد اما executor واقعی Docker هنوز پیاده‌سازی نشده است؛ `test_reservation_system` نیز در حد Stub است.
* **موتور Runtime نهایی:** کدهای مرجع در `skills/*/assets/` قرار دارند و پیاده‌سازی کاملِ سرویس زمان اجرا (FastAPI + SQLAlchemy/Alembic + Worker + فرانت‌اند) در گام‌های بعدی تکمیل می‌شود.
* **یکدستی پوشه‌های `skills/`:** در نسخه فعلی بسته، برخی اسکیل‌های قدیمی (مثل `payment`، `deployment`، `google-integration`، `admin-panel`، `sms-gateway`) در کنار نسخه‌های `reservation-*` دیده می‌شوند؛ پیش از انتشار عمومی بهتر است یکدست شوند.
