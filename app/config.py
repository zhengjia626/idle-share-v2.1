import os


class BaseConfig:
    TESTING = False
    DATABASE = os.environ.get("IDLE_SHARE_DB", "idle_share.db")
    UPLOAD_FOLDER = os.environ.get(
        "IDLE_SHARE_UPLOAD_DIR", "uploads"
    )


class DevelopmentConfig(BaseConfig):
    pass


class TestingConfig(BaseConfig):
    TESTING = True
    DATABASE = ":memory:"
