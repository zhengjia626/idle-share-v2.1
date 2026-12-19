import os


class BaseConfig:
    TESTING = False
    DATABASE = os.environ.get("IDLE_SHARE_DB", "idle_share.db")


class DevelopmentConfig(BaseConfig):
    pass


class TestingConfig(BaseConfig):
    TESTING = True
    DATABASE = ":memory:"
