from unittest.mock import patch

import structlog

from src.api.v1.logging_config import setup_logging


class TestSetupLogging:
    def test_setup_logging_console_format(self):
        """LOG_FORMAT=console でセットアップが例外なく完了する"""
        with patch("src.api.v1.logging_config.settings") as mock_settings:
            mock_settings.log_level = "DEBUG"
            mock_settings.log_format = "console"
            setup_logging()
            # structlog が設定されていることを確認
            log = structlog.get_logger()
            assert log is not None

    def test_setup_logging_json_format(self):
        """LOG_FORMAT=json でセットアップが例外なく完了する"""
        with patch("src.api.v1.logging_config.settings") as mock_settings:
            mock_settings.log_level = "INFO"
            mock_settings.log_format = "json"
            setup_logging()
            log = structlog.get_logger()
            assert log is not None

    def test_setup_logging_invalid_format_falls_back_to_console(self):
        """不正な LOG_FORMAT 値は ConsoleRenderer にフォールバックする"""
        with patch("src.api.v1.logging_config.settings") as mock_settings:
            mock_settings.log_level = "DEBUG"
            mock_settings.log_format = "invalid"
            with patch("src.api.v1.logging_config.structlog.configure") as mock_configure:
                setup_logging()
                processors = mock_configure.call_args[1]["processors"]
                assert any(isinstance(p, structlog.dev.ConsoleRenderer) for p in processors)


class TestConfigLogSettings:
    def test_default_log_level(self):
        """LOG_LEVEL のデフォルト値が DEBUG"""
        from src.api.v1.config import Settings

        s = Settings()
        assert s.log_level == "DEBUG"

    def test_default_log_format(self):
        """LOG_FORMAT のデフォルト値が console"""
        from src.api.v1.config import Settings

        s = Settings()
        assert s.log_format == "console"
