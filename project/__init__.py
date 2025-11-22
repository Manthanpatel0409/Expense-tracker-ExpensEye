from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from .config import Config
from datetime import timedelta  
import os

db = SQLAlchemy()

bcrypt = Bcrypt()

def create_app():
    app = Flask(__name__, 
                instance_relative_config=True,
                static_folder='static',  
                template_folder='templates') 
    
    app.config.from_object(Config)
    
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)

    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass 

    db.init_app(app)

    bcrypt.init_app(app)

    from .routes import main as main_blueprint
    app.register_blueprint(main_blueprint)

    with app.app_context():

        from . import models
 
        db.create_all() 
        
        return app