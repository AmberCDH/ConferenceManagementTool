from flask import Flask
from werkzeug.exceptions import HTTPException

from app.config import settings
from app.db import init_db
from app.routes.conferences import bp as conferences_bp
from app.routes.health import bp as health_bp
from app.routes.papers import bp as papers_bp


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(test_config if test_config is not None else settings())
    app.config.setdefault("MAX_CONTENT_LENGTH", 12 * 1024 * 1024)
    init_db(app)
    app.register_blueprint(health_bp)
    app.register_blueprint(conferences_bp)
    app.register_blueprint(papers_bp)

    @app.errorhandler(HTTPException)
    def http_error(error):
        response = error.get_response()
        response.data = app.json.dumps({"error": error.name})
        response.content_type = "application/json"
        return response

    return app
