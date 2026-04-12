import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from finzup_api.main import app
from tests.mocks import db as mock_db

@pytest.fixture(autouse=True)
def reset_mock_db():
    mock_db.reset_mocks()
    yield
    mock_db.reset_mocks()

@pytest.fixture
def mock_supabase():
    mock_client = MagicMock()
    mock_table = MagicMock()
    mock_client.table.return_value = mock_table
    
    mock_table.select.return_value = mock_table
    mock_table.insert.return_value = mock_table
    mock_table.update.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.limit.return_value = mock_table
    mock_table.order.return_value = mock_table
    mock_table.execute.return_value = MagicMock(data=[])
    
    return mock_client

@pytest.fixture
def client(mock_supabase):
    with patch("finzup_api.main.supabase", mock_supabase):
        with patch("finzup_api.db.supabase", mock_supabase):
            with patch("finzup_api.db.get_user", mock_db.get_user):
                with patch("finzup_api.db.create_user", mock_db.create_user):
                    with patch("finzup_api.db.create_audit_log", mock_db.create_audit_log):
                        with patch("finzup_api.db.get_audit_logs", mock_db.get_audit_logs):
                            with patch("finzup_api.db.update_user", mock_db.update_user):
                                yield TestClient(app)

@pytest.fixture
def mock_user():
    return {
        "id": "test-user-id-123",
        "email": "test@example.com",
        "hashed_password": "$2b$12$test_hash",
        "full_name": "Test User",
        "is_active": True,
        "is_superuser": False,
        "api_key": None,
        "api_key_created_at": None,
        "api_key_last_used": None,
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z"
    }

@pytest.fixture
def mock_audit_log():
    return {
        "id": "test-log-id-123",
        "user_id": "test-user-id-123",
        "api_key": None,
        "file_name": "test_invoice.pdf",
        "file_size": 1024,
        "num_pages": 1,
        "tokens_used": 100,
        "status": "success",
        "created_at": "2024-01-01T00:00:00Z",
        "input_data": {},
        "output_data": {},
        "error_message": None
    }
