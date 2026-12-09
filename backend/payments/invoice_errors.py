"""Public messages for recognized invoice business errors."""
import json
from collections.abc import Mapping

MAIN_CONTRACT_MESSAGE = "Не знайдено основний договір для вибраного контрагента. Зверніться до менеджера."


def missing_main_contract_error(details):
    if not isinstance(details, Mapping):
        return None
    body = details
    if isinstance(details.get("response_text"), str):
        try:
            body = json.loads(details["response_text"])
        except (ValueError, TypeError):
            return None
    if not isinstance(body, Mapping):
        return None
    message = str(body.get("error") or "").strip().rstrip(".").casefold()
    if message not in {"не знайдено основний договір", "не найден основной договор"}:
        return None
    return {"success": False, "code": "main_contract_not_found", "error": MAIN_CONTRACT_MESSAGE}
