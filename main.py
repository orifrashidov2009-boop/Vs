from flask import Flask, render_template, request, redirect, session, flash, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from datetime import datetime
import json
import os

app = Flask(__name__)
app.secret_key = '90909009'

USERS_FILE = 'users.json'
INVENTORY_FILE = 'inventory.json'
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# ------------------- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ -------------------

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {}
    return {}

def save_users(users):
    with open(USERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(users, f, indent=2, ensure_ascii=False)

def load_inventory():
    if os.path.exists(INVENTORY_FILE):
        with open(INVENTORY_FILE, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []

def save_inventory(items):
    with open(INVENTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(items, f, indent=2, ensure_ascii=False)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'username' not in session:
            flash("Пожалуйста, войдите в систему", "error")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


# ------------------- АВТОРИЗАЦИЯ -------------------

@app.route('/')
def index():
    return redirect(url_for('login'))


@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username').strip()
        password = request.form.get('password')

        users = load_users()

        if username in users and check_password_hash(users[username]['password'], password):
            session['username'] = username
            session['role'] = users[username]['role']
            flash(f'Добро пожаловать, {username}!', 'success')
            return redirect(url_for('dashboard'))

        flash('Неверный логин или пароль', 'error')

    return render_template('login.html')


@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username').strip()
        password = request.form.get('password')
        confirm = request.form.get('confirm_password')
        role = request.form.get('role')

        if password != confirm:
            flash("Пароли не совпадают", "error")
            return render_template('register.html')

        users = load_users()

        if username in users:
            flash("Пользователь уже существует", "error")
            return render_template('register.html')

        users[username] = {
            'password': generate_password_hash(password),
            'role': role,
            'registration_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }

        save_users(users)
        flash("Регистрация успешна!", "success")
        return redirect(url_for('login'))

    return render_template('register.html')


# ------------------- DASHBOARD -------------------

@app.route('/dashboard')
@login_required
def dashboard():
    username = session.get('username')
    role = session.get('role')
    items = load_inventory()

    total_items = sum(item.get('quantity', 0) for item in items)
    in_use = sum(item.get('quantity', 0) for item in items if item.get('status') == 'в работе')
    in_stock = sum(item.get('quantity', 0) for item in items if item.get('status') == 'на складе')
    needs_attention = sum(item.get('quantity', 0) for item in items if item.get('status') == 'ремонт')

    return render_template('dashboard.html',
                           username=username,
                           role=role,
                           total_items=total_items,
                           in_use=in_use,
                           in_stock=in_stock,
                           needs_attention=needs_attention)


# ------------------- ИНВЕНТАРЬ -------------------

@app.route('/inventory')
@login_required
def inventory():
    items = load_inventory()
    categories = list(set([item.get('category',"Другое") for item in items]))
    return render_template('inventory.html', items=items, categories=categories)


@app.route('/add', methods=['GET','POST'])
@login_required
def add_item():
    if session.get('role') != 'admin':
        flash("Нет прав", "error")
        return redirect(url_for('inventory'))

    if request.method == 'POST':
        items = load_inventory()
        new_id = max([item.get('id',0) for item in items], default=0) + 1

        photo_filename = None
        file = request.files.get('photo')
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            photo_filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
            file.save(os.path.join(UPLOAD_FOLDER, photo_filename))

        new_item = {
            'id': new_id,
            'name': request.form.get('name'),
            'category': request.form.get('category'),
            'quantity': int(request.form.get('quantity')),
            'status': request.form.get('status'),
            'location': request.form.get('location'),
            'owner': request.form.get('owner'),
            'specs': request.form.get('specs'),
            'description': request.form.get('description'),
            'photo': photo_filename,
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'created_by': session.get('username'),
            'history': []
        }

        items.append(new_item)
        save_inventory(items)

        flash("Актив добавлен", "success")
        return redirect(url_for('inventory'))

    return render_template('add_item.html')

@app.route('/inventory/view/<int:item_id>')
@login_required
def view_item(item_id):
    items = load_inventory()
    item = next((i for i in items if i['id'] == item_id), None)

    if not item:
        flash("Актив не найден", "error")
        return redirect(url_for('inventory'))

    return render_template('view_item.html', item=item)


@app.route('/inventory/edit/<int:item_id>', methods=['GET','POST'])
@login_required
def edit_item(item_id):
    if session.get('role') != 'admin':
        flash("Нет прав", "error")
        return redirect(url_for('inventory'))

    items = load_inventory()
    item = next((i for i in items if i['id'] == item_id), None)

    if not item:
        flash("Актив не найден", "error")
        return redirect(url_for('inventory'))

    if request.method == 'POST':
        old_item = item.copy()

        file = request.files.get('photo')
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            photo_filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
            file.save(os.path.join(UPLOAD_FOLDER, photo_filename))

            if item.get('photo'):
                old_path = os.path.join(UPLOAD_FOLDER, item['photo'])
                if os.path.exists(old_path):
                    os.remove(old_path)

            item['photo'] = photo_filename

        fields = ['name', 'category', 'status', 'location', 'owner', 'specs', 'description']
        for f in fields:
            item[f] = request.form.get(f)

        item['quantity'] = int(request.form.get('quantity'))
        item['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        item['updated_by'] = session.get('username')

        changes = {}
        compare_fields = ['name','category','quantity','status','location','owner','specs','description']
        for f in compare_fields:
            if old_item.get(f) != item.get(f):
                changes[f] = [old_item.get(f), item.get(f)]

        if changes:
            item['history'] = {
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'user': session.get('username'),
                'action': 'edit',
                'changes': changes
            }

        save_inventory(items)
        flash("Актив обновлён", "success")
        return redirect(url_for('inventory'))

    return render_template('edit_item.html', item=item)



@app.route('/inventory/delete/<int:item_id>')
@login_required
def delete_item(item_id):
    if session.get('role') != 'admin':
        flash("Нет прав", "error")
        return redirect(url_for('inventory'))

    items = load_inventory()
    item = next((i for i in items if i['id'] == item_id), None)

    if item and item.get('photo'):
        path = os.path.join(UPLOAD_FOLDER, item['photo'])
        if os.path.exists(path):
            os.remove(path)

    items = [i for i in items if i['id'] != item_id]
    save_inventory(items)

    flash("Актив удалён", "success")
    return redirect(url_for('inventory'))


# ------------------- АНАЛИТИКА -------------------

@app.route('/analytics')
@login_required
def analytics():
    items = load_inventory()
    
    # Группировка по категориям
    category_stats = {}
    for item in items:
        category = item.get('category', 'Другое')
        if category not in category_stats:
            category_stats[category] = {
                'category': category,
                'total': 0,
                'in_use': 0,
                'in_stock': 0,
                'decommissioned': 0
            }
        
        quantity = item.get('quantity', 0)
        status = item.get('status', '')
        
        category_stats[category]['total'] += quantity
        
        if status == 'в работе':
            category_stats[category]['in_use'] += quantity
        elif status == 'на складе':
            category_stats[category]['in_stock'] += quantity
        elif status == 'списано':
            category_stats[category]['decommissioned'] += quantity
    
    stats = list(category_stats.values())
    
    # Данные для графика
    chart_labels = [stat['category'] for stat in stats]
    chart_data = [stat['total'] for stat in stats]
    
    return render_template('analytics.html', 
                         stats=stats,
                         chart_labels=json.dumps(chart_labels),
                         chart_data=json.dumps(chart_data))


# ------------------- ПРОФИЛЬ -------------------

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    username = session.get('username')
    users = load_users()
    user_data = users.get(username, {})
    
    if request.method == 'POST':
        # Обработка изменения пароля
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        
        if current_password and new_password:
            if not check_password_hash(user_data['password'], current_password):
                flash('Неверный текущий пароль', 'error')
            elif new_password != confirm_password:
                flash('Новые пароли не совпадают', 'error')
            else:
                users[username]['password'] = generate_password_hash(new_password)
                save_users(users)
                flash('Пароль успешно изменён', 'success')
                return redirect(url_for('profile'))
        
        # Обработка других данных профиля (если нужно)
        email = request.form.get('email')
        full_name = request.form.get('full_name')
        phone = request.form.get('phone')
        
        if email or full_name or phone:
            if email:
                users[username]['email'] = email
            if full_name:
                users[username]['full_name'] = full_name
            if phone:
                users[username]['phone'] = phone
            
            save_users(users)
            flash('Профиль обновлён', 'success')
            return redirect(url_for('profile'))
    
    return render_template('profile.html',
                         registration_date=user_data.get('registration_date', ''),
                         email=user_data.get('email', ''),
                         full_name=user_data.get('full_name', ''),
                         phone=user_data.get('phone', ''))


# ------------------- ВЫХОД -------------------

@app.route('/logout')
def logout():
    session.clear()
    flash("Вы вышли из системы", "success")
    return redirect(url_for('login'))


# ------------------- СТАРТ -------------------

if __name__ == '__main__':
    if not os.path.exists(USERS_FILE):
        save_users({})
    if not os.path.exists(INVENTORY_FILE):
        save_inventory([])

    app.run(debug=True, host='0.0.0.0', port=5000)