import os

from flask import Flask, jsonify

from .auth import auth_bp
from .basic_auth import install_basic_auth
from .config import DevelopmentConfig, TestingConfig
from .db import close_db, init_db_for_app
from .errors import APIError
from .items import item_bp
from .me import me_bp
from .messages import messages_bp
from .requests import requests_bp
from .web import web_bp
from .trade import trades_bp
from .notifications import notifications_bp
from .reviews import reviews_bp


def create_app(config_overrides=None):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = Flask(
        __name__,
        template_folder=os.path.join(root, "templates"),
        static_folder=os.path.join(root, "static"),
    )
    testing = bool(config_overrides and config_overrides.get("TESTING"))
    app.config.from_object(TestingConfig if testing else DevelopmentConfig)
    if config_overrides:
        app.config.update(config_overrides)
    app.register_blueprint(auth_bp)
    app.register_blueprint(item_bp)
    app.register_blueprint(requests_bp)
    app.register_blueprint(web_bp)
    app.register_blueprint(trades_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(me_bp)
    app.register_blueprint(messages_bp)

    @app.errorhandler(APIError)
    def handle_api_error(error):
        payload = {"error": {"code": error.status_code}}
        payload["error"]["message"] = error.message
        return jsonify(payload), error.status_code

    init_db_for_app(app)
    app.teardown_appcontext(close_db)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    install_basic_auth(app)
    return app
