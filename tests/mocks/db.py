from typing import Optional, Dict, Any, List

_mock_users: Dict[str, Dict[str, Any]] = {}
_mock_audit_logs: List[Dict[str, Any]] = []

async def get_user(email: str) -> Optional[Dict[str, Any]]:
    for user in _mock_users.values():
        if user.get("email") == email:
            return user
    return None

async def create_user(user_data: Dict[str, Any]) -> Dict[str, Any]:
    user_id = f"mock-user-{len(_mock_users) + 1}"
    user = {**user_data, "id": user_id}
    _mock_users[user_id] = user
    return user

async def create_audit_log(log_data: Dict[str, Any]) -> Dict[str, Any]:
    log_id = f"mock-log-{len(_mock_audit_logs) + 1}"
    log = {**log_data, "id": log_id}
    _mock_audit_logs.append(log)
    return log

async def get_audit_logs(user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    if user_id is None:
        return _mock_audit_logs[-limit:]
    return [log for log in _mock_audit_logs if log.get("user_id") == user_id][-limit:]

async def update_user(user_id: str, user_data: Dict[str, Any]) -> Dict[str, Any]:
    if user_id in _mock_users:
        _mock_users[user_id].update(user_data)
        return _mock_users[user_id]
    raise ValueError(f"User {user_id} not found")

def reset_mocks():
    _mock_users.clear()
    _mock_audit_logs.clear()
