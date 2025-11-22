import os
import json
import re
import hashlib
import random
from functools import wraps 
from datetime import datetime
from PIL import Image, ImageEnhance, ImageFilter
import pytesseract
from pdf2image import convert_from_path
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    session, flash, jsonify, current_app, make_response
)
from sqlalchemy import func
from werkzeug.utils import secure_filename
from . import db, bcrypt
from .models import User, Expense, ContactMessage, Category

main = Blueprint('main', __name__)

def preprocess_image(image_path):
    try:
        img = Image.open(image_path)
        img = img.convert('L')
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(2.0)
        return img
    except Exception:
        return Image.open(image_path)

def allowed_file(filename):
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('main.login'))
  
        response = make_response(f(*args, **kwargs))

        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        
        return response
    return decorated_function


@main.route('/')
def index():
    
    return render_template('index.html')

@main.route('/features')
def features():
    return render_template('features.html')

@main.route('/contact', methods=['POST'])
def contact():
    try:
        name = request.form.get('name')
        email = request.form.get('email')
        subject = request.form.get('subject')
        message = request.form.get('message')
        newsletter = True if request.form.get('newsletter') else False

        new_message = ContactMessage(
            name=name, email=email, subject=subject, 
            message=message, newsletter=newsletter
        )
        db.session.add(new_message)
        db.session.commit()
        flash('Message sent successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {e}', 'error')
    return redirect(url_for('main.index'))


@main.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('main.home'))

    if request.method == 'POST':
        email = request.form.get('username') 
        password = request.form.get('password')

        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password, password):
            session['user_id'] = user.id
            session.permanent = True  
            flash('Login successful!', 'success')
            return redirect(url_for('main.home'))
        else:
            flash('Invalid email or password.', 'error')
    return render_template('login.html')

@main.route('/register', methods=['GET', 'POST'])
def register():

    if 'user_id' in session:
        return redirect(url_for('main.home'))

    if request.method == 'POST':
        first_name = request.form.get('firstName')
        last_name = request.form.get('lastName')
        email = request.form.get('email')
        password = request.form.get('password')

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email already exists.', 'error')
        else:
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            new_user = User(first_name=first_name, last_name=last_name,
                            email=email, password=hashed_password)
            db.session.add(new_user)
            db.session.commit()

            default_categories = ["Food & Dining", "Transportation", "Shopping", "Entertainment", "Bills", "Groceries", "Other", "Uncategorized"]
            for cat_name in default_categories:
                new_cat = Category(name=cat_name, user_id=new_user.id)
                db.session.add(new_cat)
            db.session.commit()

            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('main.login'))
    return render_template('signup.html')

@main.route('/check_email', methods=['POST'])
def check_email():
    email = request.form.get('email')
    if not email: return jsonify(exists=False), 400
    exists = User.query.filter_by(email=email).first() is not None
    return jsonify(exists=exists)

@main.route('/logout')
def logout():
    session.clear() 
    flash('You have been logged out.', 'success')
    return redirect(url_for('main.login'))

@main.route('/home')
@login_required  
def home():
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    user_expenses = Expense.query.filter_by(user_id=user_id)
    total_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=user_id).scalar() or 0
    
    today = datetime.utcnow().date()
    this_month_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=user_id).filter(
        func.extract('month', Expense.date) == today.month,
        func.extract('year', Expense.date) == today.year
    ).scalar() or 0

    category_count = user_expenses.with_entities(Expense.category_id).distinct().count()
    receipt_count = user_expenses.count()
    
    user_categories = Category.query.filter_by(user_id=user_id).order_by(Category.name).all()
 
    salary = user.monthly_salary or 0.0
    health_status = "Set Salary"
    health_color = "gray"
    advice = "Go to Profile to set your monthly salary."
    savings = 0.0
    health_width = 0

    if salary > 0:
        savings = salary - this_month_spent
        percentage_used = (this_month_spent / salary) * 100
        health_width = min(percentage_used, 100)

        if percentage_used > 100:
            health_status = "Critical"
            health_color = "red"
            advice = f"⚠️ You've overspent by ₹{abs(savings):,.2f}!"
        elif percentage_used > 85:
            health_status = "Over Budget"
            health_color = "orange"
            advice = "Caution: You've used over 85% of your budget."
        elif percentage_used > 50:
            health_status = "Moderate"
            health_color = "yellow"
            advice = "You're within budget, but try to save more."
        else:
            health_status = "Excellent"
            health_color = "green"
            advice = f"Great job! You've saved ₹{savings:,.2f} so far."

    return render_template('home.html', 
                           user=user, 
                           today=today.strftime('%Y-%m-%d'),
                           total_spent=total_spent,
                           this_month_spent=this_month_spent,
                           category_count=category_count,
                           receipt_count=receipt_count,
                           categories=user_categories,
                           salary=salary,
                           savings=savings,
                           health_status=health_status,
                           health_color=health_color,
                           health_width=health_width,
                           advice=advice)

@main.route('/get_dashboard_stats')
def get_dashboard_stats():
    if 'user_id' not in session: return jsonify(error="Not logged in"), 401
    
    user_id = session['user_id']
    user = User.query.get(user_id) 
    user_expenses = Expense.query.filter_by(user_id=user_id)
    total_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=user_id).scalar() or 0
    
    today = datetime.utcnow().date()
    this_month_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=user_id).filter(
        func.extract('month', Expense.date) == today.month,
        func.extract('year', Expense.date) == today.year
    ).scalar() or 0

    category_count = user_expenses.with_entities(Expense.category_id).distinct().count()
    receipt_count = user_expenses.count()

    salary = user.monthly_salary or 0.0
    health_status = "Set Salary"
    health_color = "gray"
    advice = "Go to Profile to set your monthly salary."
    savings = 0.0
    
    if salary > 0:
        savings = salary - this_month_spent
        percentage_used = (this_month_spent / salary) * 100
        
        if percentage_used > 100:
            health_status = "Critical"
            health_color = "red"
            advice = f"⚠️ You've overspent by ₹{abs(savings):,.2f}!"
        elif percentage_used > 85:
            health_status = "Over Budget"
            health_color = "orange"
            advice = "Caution: You've used over 85% of your budget."
        elif percentage_used > 50:
            health_status = "Moderate"
            health_color = "yellow"
            advice = "You're within budget, but try to save more."
        else:
            health_status = "Excellent"
            health_color = "green"
            advice = f"Great job! You've saved ₹{savings:,.2f} so far."

    return jsonify(
        total_spent=total_spent,
        this_month_spent=this_month_spent,
        category_count=category_count,
        receipt_count=receipt_count,
        salary=salary,
        savings=savings,
        health_status=health_status,
        health_color=health_color,
        advice=advice
    )

@main.route('/expenses', methods=['GET'])
@login_required
def view_expenses():
    user_id = session['user_id']
    query = Expense.query.filter_by(user_id=user_id).order_by(Expense.date.desc())

    search_name = request.args.get('name')
    search_date = request.args.get('date')

    if search_name:
        query = query.filter(Expense.name.like(f'%{search_name}%'))
    if search_date:
        query = query.filter(Expense.date == datetime.strptime(search_date, '%Y-%m-%d').date())

    expenses = query.all()
    user_categories = Category.query.filter_by(user_id=user_id).order_by(Category.name).all()

    return render_template('expenses.html', expenses=expenses, categories=user_categories,
                           search_name=search_name, search_date=search_date)

@main.route('/add_expense', methods=['POST'])
def add_expense():
    if 'user_id' not in session: return jsonify(success=False), 401

    try:
        name = request.form['name']
        amount = float(request.form['amount'])
        category_id = request.form.get('category')
        date = request.form.get('date')
        text = request.form.get('text')
        file_hash = request.form.get('file_hash')
        file_path = request.form.get('file_path')

        new_expense = Expense(
            name=name,
            amount=amount,
            category_id=category_id,
            date=datetime.strptime(date, '%Y-%m-%d').date(),
            text=text,
            user_id=session['user_id'],
            file_hash=file_hash,
            file_path=file_path
        )
        db.session.add(new_expense)
        db.session.commit()
        return jsonify(success=True, message="Expense added!")
    except Exception as e:
        db.session.rollback()
        return jsonify(success=False, message=str(e)), 500

@main.route('/edit_expense/<int:expense_id>', methods=['POST'])
def edit_expense(expense_id):
    if 'user_id' not in session: return jsonify(success=False), 401
    
    expense = Expense.query.get_or_404(expense_id)
    if expense.user_id != session['user_id']: return jsonify(success=False), 403

    try:
        expense.name = request.form.get('name')
        expense.amount = float(request.form.get('amount', 0))
        expense.category_id = request.form.get('category')
        db.session.commit()
        return ('', 204) 
    except Exception:
        db.session.rollback()
        return ('Error', 500)

@main.route('/delete_expense/<int:expense_id>', methods=['POST'])
def delete_expense(expense_id):
    if 'user_id' not in session: return jsonify(success=False), 401

    expense = Expense.query.get_or_404(expense_id)
    if expense.user_id != session['user_id']: return jsonify(success=False), 403

    try:
        db.session.delete(expense)
        db.session.commit()
        return jsonify(success=True, message="Deleted")
    except Exception as e:
        db.session.rollback()
        return jsonify(success=False, message=str(e)), 500

@main.route('/upload_receipt', methods=['POST'])
def upload_receipt():

    if 'user_id' not in session: return jsonify(success=False, message="Login required"), 401
    
    pytesseract.pytesseract.tesseract_cmd = current_app.config['TESSERACT_CMD']
    if 'receipt' not in request.files: return jsonify(success=False, message="No file"), 400

    file = request.files['receipt']
    if not (file and allowed_file(file.filename)): return jsonify(success=False, message="Invalid type"), 400

    file_data = file.read()
    file_hash = hashlib.sha256(file_data).hexdigest()
    existing = Expense.query.filter_by(user_id=session['user_id'], file_hash=file_hash).first()
    if existing:
        return jsonify(success=False, message=f"Duplicate receipt: Already uploaded on {existing.date.strftime('%Y-%m-%d')}."), 409

    filename = secure_filename(file.filename)
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
    try:
        with open(file_path, 'wb') as f: f.write(file_data)
    except Exception as e:
        return jsonify(success=False, message=f"Save failed: {e}"), 500

    try:
        if filename.lower().endswith('.pdf'):
            pages = convert_from_path(file_path, 300)
            text_data = "".join([pytesseract.image_to_string(p) for p in pages])
        else:
            img = preprocess_image(file_path)
            text_data = pytesseract.image_to_string(img)
    except Exception as e:
        return jsonify(success=False, message=f"OCR failed: {e}"), 500

    lines = text_data.splitlines()
    expense_name = "Scanned Receipt"
    amount = 0.0
    number_pattern = r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?|\d+)'
    amount_keywords = ["payable amount", "net amount", "grand total", "total", "paid", "bill amount", "amt", "receipt total", "balance due"]

    for line in lines:
        line_clean = line.strip()
        if not line_clean: continue
        
        if expense_name == "Scanned Receipt":
            if re.search('[a-zA-Z]', line_clean) and not any(h in line_clean.lower() for h in ["receipt", "invoice", "bill", "tax", "payment"]):
                expense_name = line_clean

        line_lower = line_clean.lower()
        if any(k in line_lower for k in amount_keywords):
            matches = re.findall(number_pattern, line_clean)
            for match in matches:
                clean_num = match.replace(',', '')
                try:
                    val = float(clean_num)
                    if val > 0 and val not in [2023, 2024, 2025, 2026]:
                        amount = val
                except ValueError: continue
            if amount > 0 and ("payable" in line_lower or "paid" in line_lower or "total" in line_lower): break

    if amount == 0.0: 
        all_nums = re.findall(number_pattern, text_data)
        valid_amts = []
        for num in all_nums:
            try:
                val = float(num.replace(',', ''))
                if 1.0 < val < 500000 and val not in [2023, 2024, 2025]: valid_amts.append(val)
            except ValueError: continue
        if valid_amts: amount = max(valid_amts)

    user_categories = Category.query.filter_by(user_id=session['user_id']).order_by(Category.name).all()
    categories_list = [{"id": cat.id, "name": cat.name} for cat in user_categories]

    return jsonify(success=True, expense_name=expense_name, amount=amount, raw_text=text_data, categories=categories_list, file_hash=file_hash, file_path=file_path)

@main.route('/analytics')
@login_required
def analytics():
    user_id = session['user_id']
    
    # Stats
    total_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=user_id).scalar() or 0
    total_expenses = Expense.query.filter_by(user_id=user_id).count()
    
    today = datetime.utcnow()
    monthly_count = Expense.query.filter_by(user_id=user_id).filter(
        func.extract('month', Expense.date) == today.month,
        func.extract('year', Expense.date) == today.year
    ).count()
    
    category_count = Expense.query.with_entities(Expense.category_id).filter_by(user_id=user_id).distinct().count()
    top_expenses = Expense.query.filter_by(user_id=user_id).order_by(Expense.amount.desc()).limit(5).all()

    # Charts
    monthly_data = db.session.query(
        func.strftime('%Y-%m', Expense.date).label('month'),
        func.sum(Expense.amount)
    ).filter_by(user_id=user_id).group_by('month').all()
    m_labels = [r[0] for r in monthly_data]
    m_values = [r[1] for r in monthly_data]

    cat_data = db.session.query(
        Category.name, func.sum(Expense.amount)
    ).join(Category, Expense.category_id == Category.id).filter(Expense.user_id==user_id).group_by(Category.name).all()
    c_labels = [r[0] for r in cat_data]
    c_values = [r[1] for r in cat_data]

    return render_template('analytics.html',
                           total_spent=total_spent, total_expenses=total_expenses,
                           monthly_count=monthly_count, category_count=category_count,
                           top_expenses=top_expenses,
                           monthly_labels=json.dumps(m_labels), monthly_values=json.dumps(m_values),
                           category_labels=json.dumps(c_labels), category_values=json.dumps(c_values))

@main.route('/report')
@login_required
def report():
    user_id = session['user_id']
    expenses = Expense.query.filter_by(user_id=user_id).all()

    total_spent = sum(exp.amount for exp in expenses)
    total_expenses = len(expenses)
    monthly_count = len([exp for exp in expenses if exp.date.month == datetime.now().month])
    
    categories_used = set()
    for exp in expenses:
        if exp.category_ref:
            categories_used.add(exp.category_ref.name)
    category_count = len(categories_used)

    monthly_data = {}
    for exp in expenses:
        month = exp.date.strftime('%Y-%m')
        monthly_data[month] = monthly_data.get(month, 0) + exp.amount

    category_data = {}
    for exp in expenses:
        if exp.category_ref:
            name = exp.category_ref.name
            category_data[name] = category_data.get(name, 0) + exp.amount

    top_expenses = sorted([(exp.name, exp.amount) for exp in expenses],
                          key=lambda x: x[1], reverse=True)[:5]

    return render_template('report.html',
                           total_spent=total_spent,
                           total_expenses=total_expenses,
                           monthly_count=monthly_count,
                           category_count=category_count,
                           monthly_labels=list(monthly_data.keys()),
                           monthly_values=list(monthly_data.values()),
                           category_labels=list(category_data.keys()),
                           category_values=list(category_data.values()),
                           top_expenses=top_expenses)


@main.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = User.query.get(session['user_id'])
    
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'update_details':
            user.first_name = request.form.get('first_name')
            user.last_name = request.form.get('last_name')
            try:
                user.monthly_salary = float(request.form.get('monthly_salary', 0))
            except: pass
            db.session.commit()
            flash('Profile updated!', 'success')
        elif action == 'change_password':
             current_pw = request.form.get('current_password')
             new_pw = request.form.get('new_password')
             confirm_pw = request.form.get('confirm_password')
             
             if not bcrypt.check_password_hash(user.password, current_pw):
                 flash('Incorrect password.', 'error')
             elif new_pw != confirm_pw:
                 flash('Passwords do not match.', 'error')
             else:
                 user.password = bcrypt.generate_password_hash(new_pw).decode('utf-8')
                 db.session.commit()
                 flash('Password changed!', 'success')

        elif action == 'change_photo':
             if 'profile_pic' in request.files:
                f = request.files['profile_pic']
                if f and allowed_file(f.filename):
                    
                    ext = f.filename.rsplit('.', 1)[1].lower()
                    timestamp = int(datetime.utcnow().timestamp())
                    fn = f"user_{user.id}_{timestamp}.{ext}"
                 
                    import glob
                    folder = current_app.config['PROFILE_PIC_FOLDER']
                    for old_file in glob.glob(os.path.join(folder, f"user_{user.id}_*")):
                        try: os.remove(old_file)
                        except: pass

                    f.save(os.path.join(folder, fn))
                    user.profile_image = fn
                    db.session.commit()
                    flash('Photo updated!', 'success')
        
    return render_template('profile.html', user=user)

@main.route('/api/get_categories', methods=['GET'])
def get_categories():
    if 'user_id' not in session: return jsonify(error="Auth"), 401
    cats = Category.query.filter_by(user_id=session['user_id']).all()
    return jsonify(success=True, categories=[{"id":c.id, "name":c.name} for c in cats])

@main.route('/api/add_category', methods=['POST'])
def add_category():
    if 'user_id' not in session: return jsonify(error="Auth"), 401
    name = request.get_json().get('name')
    if Category.query.filter_by(user_id=session['user_id'], name=name).first():
        return jsonify(success=False, message="Exists"), 409
    new_c = Category(name=name, user_id=session['user_id'])
    db.session.add(new_c)
    db.session.commit()
    return jsonify(success=True, id=new_c.id, name=new_c.name)

@main.route('/api/delete_category/<int:id>', methods=['POST'])
def delete_category(id):
    if 'user_id' not in session: return jsonify(error="Auth"), 401
    c = Category.query.get_or_404(id)
    if c.user_id == session['user_id']:
        db.session.delete(c)
        db.session.commit()
        return jsonify(success=True)
    return jsonify(success=False), 403


@main.route('/api/connect_bank', methods=['POST'])
def connect_bank():
    if 'user_id' not in session: return jsonify(error="Auth"), 401
    user = User.query.get(session['user_id'])
    user.is_bank_connected = True
    user.bank_account_number = f"**** {random.randint(1000,9999)}"
    db.session.commit()
    return jsonify(success=True, message="Connected!", account=user.bank_account_number)

@main.route('/api/disconnect_bank', methods=['POST'])
def disconnect_bank():
    if 'user_id' not in session: return jsonify(error="Auth"), 401
    user = User.query.get(session['user_id'])
    user.is_bank_connected = False
    user.bank_account_number = None
    db.session.commit()
    return jsonify(success=True)

@main.route('/api/sync_transactions', methods=['POST'])
def sync_transactions():
    if 'user_id' not in session: return jsonify(error="Auth"), 401
    user = User.query.get(session['user_id'])
    if not user.is_bank_connected: return jsonify(success=False, message="No Bank"), 400

    mock_vendors = [
        ("Starbucks", 350.00, "Food & Dining"),
        ("Uber Ride", 420.50, "Transportation"),
        ("Netflix Subscription", 649.00, "Entertainment"),
        ("Amazon Purchase", 1299.00, "Shopping"),
        ("JioMart Groceries", 2450.00, "Groceries"),
        ("Electricity Bill", 1850.00, "Bills"),
        ("Spotify Premium", 119.00, "Entertainment"),
        ("McDonald's", 480.00, "Food & Dining"),
        ("Shell Petrol Pump", 2100.00, "Transportation"),
        ("Zomato Order", 550.00, "Food & Dining")
    ]
    
    num_new = random.randint(1, 2)
    new_expenses = []

    for _ in range(num_new):
        vendor, amount, cat_name = random.choice(mock_vendors)
        final_amount = round(amount + random.uniform(-50.0, 50.0), 2)
        if final_amount < 0: final_amount = 10.00
        
        cat = Category.query.filter_by(user_id=user.id, name=cat_name).first()
        if not cat: cat = Category.query.filter_by(user_id=user.id, name="Uncategorized").first()
        
        exp = Expense(
            name=f"{vendor} (Auto-Sync)", amount=final_amount, 
            category_id=cat.id if cat else None, 
            date=datetime.utcnow().date(), 
            text="Imported from Bank Feed",
            user_id=user.id,
            file_path=None
        )
        db.session.add(exp)
        new_expenses.append(f"{vendor} (₹{final_amount})")

    db.session.commit()
    return jsonify(success=True, message=f"Synced {num_new} txn(s)", transactions=new_expenses)