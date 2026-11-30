"""Cost guard theo doi chi phi LLM trong Redis (tieu chi 8)."""
from datetime import datetime, timezone

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

# Gia USD / 1K tokens (tham khao gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006

_local_daily_cost = 0.0
_local_monthly_cost = 0.0


def _budget_keys() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return f"budget:daily:{now:%Y-%m-%d}", f"budget:monthly:{now:%Y-%m}"


def check_budget() -> None:
    """Goi TRUOC khi goi LLM. Het budget -> raise HTTPException(status_code=402)."""
    daily_key, monthly_key = _budget_keys()
    if r is not None:
        try:
            daily_spent = float(r.get(daily_key) or 0.0)
            monthly_spent = float(r.get(monthly_key) or 0.0)
        except Exception:
            daily_spent, monthly_spent = _local_daily_cost, _local_monthly_cost
    else:
        daily_spent, monthly_spent = _local_daily_cost, _local_monthly_cost

    if daily_spent >= settings.daily_budget_usd or monthly_spent >= settings.monthly_budget_usd:
        raise HTTPException(status_code=402, detail="Budget exceeded")


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Goi SAU khi goi LLM. Cong chi phi request vao Redis va tra ve chi phi request."""
    global _local_daily_cost, _local_monthly_cost
    cost = (input_tokens / 1000.0) * PRICE_INPUT_PER_1K + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    daily_key, monthly_key = _budget_keys()

    if r is not None:
        try:
            pipe = r.pipeline()
            pipe.incrbyfloat(daily_key, cost)
            pipe.expire(daily_key, 172800)
            pipe.incrbyfloat(monthly_key, cost)
            pipe.expire(monthly_key, 3024000)
            pipe.execute()
            return cost
        except Exception:
            pass

    _local_daily_cost += cost
    _local_monthly_cost += cost
    return cost
