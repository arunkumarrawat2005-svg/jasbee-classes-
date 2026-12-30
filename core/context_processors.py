from django.conf import settings
from .models import SystemSetting


def site_meta(request):
    try:
        setting = SystemSetting.get_solo()
        site_name = setting.institute_name or settings.SITE_NAME
        tagline = setting.tagline
        logo = setting.logo if setting.logo else None
    except Exception:
        site_name = getattr(settings, "SITE_NAME", "Jasbee Classes")
        tagline = "Study Library & Coaching Center"
        logo = None
        setting = None

    return {
        "SITE_NAME": site_name,
        "SITE_TAGLINE": tagline,
        "SITE_LOGO": logo,
        "SYSTEM_SETTING": setting,
    }
