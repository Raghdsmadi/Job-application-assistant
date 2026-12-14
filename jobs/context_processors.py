from django.conf import settings


def llm_status(request):
    return {"llm_enabled": settings.LLM_ENABLED, "llm_model": settings.LLM_MODEL}
