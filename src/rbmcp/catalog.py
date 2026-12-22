"""Static reference data: 20 domains, feature catalog, provider options.

Kept as plain data so it can later move to JSON/YAML without touching tools.
"""

DOMAINS = [
    {"id": "sales", "fa": "فروش", "en": "Sales", "examples": "جلسات دمو، ارزیابی سرنخ، پیش‌فروش"},
    {"id": "marketing", "fa": "بازاریابی", "en": "Marketing", "examples": "وبینار، رویداد جذب مخاطب، مشاوره کمپین"},
    {"id": "talent_acquisition", "fa": "جذب استعداد و استخدام", "en": "Talent Acquisition", "examples": "مصاحبه چندمرحله‌ای، اسکرینینگ"},
    {"id": "customer_support", "fa": "پشتیبانی مشتریان", "en": "Customer Support", "examples": "نوبت پشتیبانی، Onboarding"},
    {"id": "higher_education", "fa": "آموزش عالی", "en": "Higher Education", "examples": "ساعات اداری اساتید، هدایت پایان‌نامه"},
    {"id": "telehealth", "fa": "سلامت از راه دور", "en": "Telehealth", "examples": "ویزیت تصویری، تریاژ، روان‌درمانی"},
    {"id": "healthcare", "fa": "سلامت و درمان", "en": "Healthcare", "examples": "کلینیک، مطب، دندان‌پزشکی، آزمایشگاه"},
    {"id": "professional_services", "fa": "خدمات حرفه‌ای", "en": "Professional Services", "examples": "حقوقی، حسابداری، حسابرسی، معماری"},
    {"id": "hiring_marketplace", "fa": "مارکت‌پلیس استخدام و فریلنسری", "en": "Hiring Marketplace", "examples": "هماهنگی کارفرما، کارجو و پلتفرم"},
    {"id": "human_resources", "fa": "منابع انسانی", "en": "Human Resources", "examples": "جلسات ۱:۱، ارزیابی عملکرد"},
    {"id": "tutoring", "fa": "تدریس خصوصی و آموزش", "en": "Tutoring", "examples": "کلاس تقویتی، زبان، کنکور، پکیج جلسات"},
    {"id": "c_suite", "fa": "مدیران ارشد و سازمانی", "en": "C-suite", "examples": "هیئت مدیره، سرمایه‌گذاران"},
    {"id": "law", "fa": "حقوقی", "en": "Law", "examples": "مشاوره وکیل، بررسی اسناد"},
    {"id": "financial_services", "fa": "خدمات مالی", "en": "Financial Services", "examples": "مشاوره سرمایه‌گذاری، بیمه، مالیات"},
    {"id": "software", "fa": "نرم‌افزار و فناوری", "en": "Software", "examples": "کد ریویو، برنامه‌ریزی اسپرینت، مشاوره ابری"},
    {"id": "travel", "fa": "سفر و گردشگری", "en": "Travel", "examples": "تور، اجاره خودرو، اقامتگاه"},
    {"id": "fitness", "fa": "تناسب اندام و ورزش", "en": "Fitness", "examples": "مربی اختصاصی، کلاس گروهی، سانس"},
    {"id": "beauty_wellness", "fa": "زیبایی و سلامت", "en": "Beauty & Wellness", "examples": "سالن، اسپا، ماساژ، کلینیک زیبایی"},
    {"id": "real_estate", "fa": "املاک و مستغلات", "en": "Real Estate", "examples": "بازدید ملک، مشاوره خرید/فروش، اجاره"},
    {"id": "home_auto_services", "fa": "خدمات فنی، تعمیرات و کارشناسی", "en": "Home & Auto Services", "examples": "کارشناسی خودرو، تکنسین در محل، نصب"},
]
DOMAIN_IDS = {d["id"] for d in DOMAINS}

# group -> features. mvp: must | should | later  (mirrors PRD section 6)
FEATURES = [
    # scheduling & capacity
    {"id": "recurring_events", "group": "scheduling", "fa": "رویداد تکرارشونده", "mvp": "must"},
    {"id": "manual_approval", "group": "scheduling", "fa": "تایید دستی رزرو", "mvp": "must"},
    {"id": "instant_meeting", "group": "scheduling", "fa": "جلسه آنی", "mvp": "later"},
    {"id": "time_off", "group": "scheduling", "fa": "مرخصی / عدم حضور", "mvp": "must"},
    {"id": "group_booking", "group": "scheduling", "fa": "لینک چندنفره", "mvp": "later"},
    {"id": "capacity_seats", "group": "scheduling", "fa": "ظرفیت و صندلی", "mvp": "must"},
    {"id": "booking_form", "group": "scheduling", "fa": "سوالات فرم رزرو", "mvp": "must"},
    {"id": "buffer", "group": "scheduling", "fa": "بافر بین جلسات", "mvp": "must"},
    # team & routing
    {"id": "collective_events", "group": "team", "fa": "رویداد اشتراکی چندمیزبانه", "mvp": "later"},
    {"id": "round_robin", "group": "team", "fa": "تخصیص گردشی", "mvp": "later"},
    {"id": "smart_routing", "group": "team", "fa": "مسیریابی هوشمند", "mvp": "later"},
    {"id": "roles", "group": "team", "fa": "نقش‌ها", "mvp": "later"},
    {"id": "no_show_stats", "group": "team", "fa": "آمار غیبت", "mvp": "later"},
    {"id": "audit_log", "group": "team", "fa": "لاگ ممیزی", "mvp": "later"},
    # automation & platform
    {"id": "sms_email_reminders", "group": "automation", "fa": "یادآور پیامکی/ایمیلی", "mvp": "should"},
    {"id": "deposit_payment", "group": "automation", "fa": "پرداخت و بیعانه", "mvp": "should"},
    {"id": "video_call", "group": "automation", "fa": "تماس تصویری داخلی", "mvp": "later"},
    {"id": "embed_code", "group": "automation", "fa": "کد Embed", "mvp": "should"},
    {"id": "webhooks", "group": "automation", "fa": "وب‌هوک", "mvp": "should"},
    # ui/ux
    {"id": "admin_panel", "group": "ui", "fa": "پنل ادمین", "mvp": "must"},
    {"id": "theming", "group": "ui", "fa": "تم ظاهری", "mvp": "should"},
    {"id": "calendar_table_views", "group": "ui", "fa": "چیدمان تقویمی/جدولی", "mvp": "must"},
    {"id": "visual_map_picker", "group": "ui", "fa": "نقشه بصری و انتخاب صندلی/اتاق", "mvp": "later"},
    {"id": "rtl_fa", "group": "ui", "fa": "فارسی و راست‌چین", "mvp": "must"},
]
FEATURE_IDS = {f["id"] for f in FEATURES}

SMS_PROVIDERS = [
    {"id": "kavenegar", "fa": "کاوه‌نگار", "mvp": "should", "note": "REST، سوییچ خودکار خطوط، OTP سریع"},
    {"id": "smsir", "fa": "SMS.ir", "mvp": "should", "note": "API استاندارد، SDK آماده"},
    {"id": "melipayamak", "fa": "ملی‌پیامک", "mvp": "should", "note": "بانک شماره، افزونه‌های آماده"},
    {"id": "faraz", "fa": "فراز اس‌ام‌اس", "mvp": "should", "note": "ابزار باشگاه مشتریان"},
]
PAYMENT_PROVIDERS = [
    {"id": "zarinpal", "fa": "زرین‌پال", "mvp": "should", "kind": "gateway"},
    {"id": "zibal", "fa": "زیبال", "mvp": "should", "kind": "gateway"},
    {"id": "snappay", "fa": "اسنپ‌پی", "mvp": "later", "kind": "bnpl"},
    {"id": "digipay", "fa": "دیجی‌پی", "mvp": "later", "kind": "bnpl"},
]
SMS_IDS = {p["id"] for p in SMS_PROVIDERS}
PAYMENT_IDS = {p["id"] for p in PAYMENT_PROVIDERS}

# Technical-discovery questions per knowledge level (tone/depth differs).
TECH_QUESTIONS = {
    "non_technical": [
        "برای یادآوری به مشتری‌ها پیامک می‌خواهید؟ (پیشنهاد: کاوه‌نگار)",
        "بیعانه یا پرداخت آنلاین لازم است؟ (پیشنهاد: زرین‌پال)",
        "به تقویم گوگل وصل شویم؟",
    ],
    "developer": [
        "SMS provider و نحوه احراز (API key / sender line)؟",
        "درگاه پرداخت و callback URL؟",
        "وب‌هوک‌ها: چه رویدادهایی (booking.created/cancelled/paid) و به کجا؟",
        "Google Calendar OAuth یا service account؟",
    ],
    "system_expert": [
        "هدف استقرار (VPS/k8s)، reverse proxy و TLS؟",
        "سیاست retry/idempotency وب‌هوک‌ها و صف (Celery vs ARQ)؟",
        "نیازهای backup پایگاه‌داده و observability؟",
        "provider پیامک/پرداخت و مدیریت secrets؟",
    ],
}
