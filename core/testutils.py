"""测试辅助工具。"""

import shutil
import tempfile

from django.test import override_settings


class TempMediaMixin:
    """让每个测试类使用独立的临时 MEDIA_ROOT，避免上传文件污染项目目录。"""

    @classmethod
    def setUpClass(cls):
        cls._hina_media_dir = tempfile.mkdtemp(prefix="hinadms-test-media-")
        cls._hina_media_override = override_settings(MEDIA_ROOT=cls._hina_media_dir)
        cls._hina_media_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._hina_media_override.disable()
        shutil.rmtree(cls._hina_media_dir, ignore_errors=True)
