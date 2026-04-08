"""
App Factory
Initializes Flask app with all extensions and blueprints
"""
import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from dotenv import load_dotenv

load_dotenv()

# Extensions (initialized here, bound to app in create_app)
db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()


def create_app():
    app = Flask(
        __name__,
        template_folder='../frontend/templates',
        static_folder='../frontend/static'
    )

    # ── Config ────────────────────────────────────────────────────────────
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
        'DATABASE_URL', 'postgresql://postgres:password@localhost:5432/smart_sales_db'
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key')
    app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'dev-jwt-secret')
    app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), '..', 'uploads')
    app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_CONTENT_LENGTH', 52428800))

    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    # ── Extensions ────────────────────────────────────────────────────────
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # ── Register Blueprints ───────────────────────────────────────────────
    from app.routes.auth import auth_bp
    from app.routes.ingestion import ingestion_bp
    from app.routes.analytics import analytics_bp
    from app.routes.ai_insights import ai_bp
    from app.routes.chatbot import chatbot_bp
    from app.routes.anomaly import anomaly_bp
    from app.routes.prediction import prediction_bp
    from app.routes.reports import reports_bp
    from app.routes.dashboard import dashboard_bp

    app.register_blueprint(auth_bp,       url_prefix='/api/auth')
    app.register_blueprint(ingestion_bp,  url_prefix='/api/ingestion')
    app.register_blueprint(analytics_bp,  url_prefix='/api/analytics')
    app.register_blueprint(ai_bp,         url_prefix='/api/ai')
    app.register_blueprint(chatbot_bp,    url_prefix='/api/chatbot')
    app.register_blueprint(anomaly_bp,    url_prefix='/api/anomaly')
    app.register_blueprint(prediction_bp, url_prefix='/api/prediction')
    app.register_blueprint(reports_bp,    url_prefix='/api/reports')
    app.register_blueprint(dashboard_bp,  url_prefix='/api/dashboard')

    # ── Frontend route ─────────────────────────────────────────────────────
    from flask import render_template

    @app.route('/')
    @app.route('/<path:path>')
    def index(path=''):
        return render_template('index.html')

    # ── Create tables ──────────────────────────────────────────────────────
    with app.app_context():
        db.create_all()

    return app
