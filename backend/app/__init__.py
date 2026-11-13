from flask import Flask
from werkzeug.exceptions import HTTPException

from app.config import settings
from app.db import init_db
from app.routes.conferences import bp as conferences_bp
from app.routes.health import bp as health_bp
from app.routes.me import bp as me_bp


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(test_config if test_config is not None else settings())
    init_db(app)
    app.register_blueprint(health_bp)
    app.register_blueprint(conferences_bp)
    app.register_blueprint(me_bp)

    @app.errorhandler(HTTPException)
    def http_error(error):
        response = error.get_response()
        response.data = app.json.dumps({"error": error.name})
        response.content_type = "application/json"
        return response

    return app
