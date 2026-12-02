"""测试规范 §5：测试库校验应发生在连接之前。"""

import pytest

from tests.conftest import _validate_test_database_url


@pytest.mark.parametrize(
    "url", ["", "postgresql+asyncpg://db/campusclaw", "sqlite:///campusclaw_test"]
)
def test_test_database_rejects_non_test_targets(url: str) -> None:
    with pytest.raises(pytest.UsageError, match="campusclaw_test"):
        _validate_test_database_url(url)
