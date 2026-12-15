# Reservation Builder MCP (پایه / Foundation)

سرور MCP مبتنی بر FastMCP برای تولید سیستم رزرواسیون سفارشی. state در فایل JSON است (بدون دیتابیس).

## اجرا
```bash
pip install -e ".[dev]"
RB_WORKSPACE=./workspace reservation-builder-mcp   # stdio
pytest
```

اتصال به Claude Desktop / Claude Code:
```json
{ "mcpServers": { "reservation-builder": { "command": "reservation-builder-mcp", "env": { "RB_WORKSPACE": "/path/to/workspace" } } } }
```

## ساختار
| فایل | نقش |
|---|---|
| `server.py` | ۱۶ ابزار MCP + گیت فازها |
| `models.py` | مدل‌های Pydantic و فازهای pipeline |
| `skills.py` | فهرست و خواندن skillها، اجرای اعتبارسنج‌ها (`RB_SKILLS_DIR` برای مسیر دیگر) |
| `state.py` | workspace فایل‌محور، نوشتن اتمیک، جلوگیری از path traversal |
| `catalog.py` | ۲۰ حوزه، کاتالوگ قابلیت‌ها، ارائه‌دهندگان پیامک/پرداخت |
| `estimator.py` + `pricing.yaml` | تخمین توکن و هزینه‌ی ساخت (قیمت‌ها در pricing.yaml قابل ویرایش)، پیامک و سرور |
| `generators.py` | قالب‌های PRD، معماری (Mermaid)، config.yaml، docker-compose |

## وضعیت ابزارها
- **کامل (در حد پایه):** start_business_discovery, get_feature_catalog, submit_business_requirements, start_technical_discovery, submit_technical_requirements, estimate_token_and_cost, generate_prd, generate_architecture, generate_reservation_config
- **گیت تایید انسانی فعال، اجرا Stub:** deploy_reservation_system
- **Stub:** test_reservation_system، get_deployment_status (گزارش state)

## قدم‌های بعدی (به ترتیب پیشنهادی)
1. موتور رزرواسیون runtime (FastAPI + SQLAlchemy) به‌صورت template برای سیستم نهایی
2. اجرای واقعی docker compose در deploy
3. پنل مدیریت RTL
4. ماژول‌های پیامک/پرداخت، سپس n8n و Google Calendar
