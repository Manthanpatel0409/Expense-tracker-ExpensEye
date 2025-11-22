from . import db
from datetime import datetime

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    profile_image = db.Column(db.String(100), nullable=False, default='default.png')
    
    is_bank_connected = db.Column(db.Boolean, default=False)
    bank_account_number = db.Column(db.String(20), nullable=True)
    monthly_salary = db.Column(db.Float, default=0.0)
    # role = db.Column(db.String(10), nullable=False, default='user')

    expenses = db.relationship('Expense', backref='user', lazy=True)
    categories = db.relationship('Category', backref='user', lazy=True)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    expenses = db.relationship('Expense', backref='category_ref', lazy=True)

    def __repr__(self):
        return f'<Category {self.name}>'


class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=True)
    
    date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    text = db.Column(db.Text, nullable=True)
    file_path = db.Column(db.String(255), nullable=True)
    file_hash = db.Column(db.String(64), nullable=True, index=True) 
    
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    newsletter = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)