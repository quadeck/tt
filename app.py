from flask import Flask, g, render_template, request, redirect, flash, url_for, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os

app = Flask(__name__)
app.secret_key = 'fxckbalenci666'


def init_db():
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT,
                    name TEXT,
                    surname TEXT,
                    number TEXT,
                    email TEXT,
                    role TEXT DEFAULT 'user')''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    price REAL NOT NULL,
                    image_url TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS cart (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        product_id INTEGER NOT NULL,
                        quantity INTEGER DEFAULT 1,
                        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_id) REFERENCES users (id),
                        FOREIGN KEY (product_id) REFERENCES products (id))''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    total_amount REAL NOT NULL,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id))''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    price REAL NOT NULL,
                    FOREIGN KEY (order_id) REFERENCES orders (id),
                    FOREIGN KEY (product_id) REFERENCES products (id))''')
    conn.commit()
    conn.close()


init_db()

DATABASE = 'users.db'


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_message = 'Пожалуйста, войдите, чтобы получить доступ к этой странице.'
login_manager.login_view = 'login'


class User(UserMixin):
    def __init__(self, id, username, password_hash, role='user'):
        self.id = id
        self.username = username
        self.password_hash = password_hash
        self.role = role


@login_manager.user_loader
def load_user(user_id):
    db = get_db()
    cursor = db.execute('SELECT * FROM users WHERE id = ?', (user_id,))
    user_data = cursor.fetchone()

    if user_data:
        role = user_data['role'] if 'role' in user_data else 'user'
        return User(
            id=user_data['id'],
            username=user_data['username'],
            password_hash=user_data['password'],
            role=role
        )
    return None


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы успешно вышли!', 'success')
    return redirect(url_for('main'))


@app.route('/')
def main():
    db = get_db()
    products = db.execute('SELECT * FROM products ORDER BY created_at DESC').fetchall()
    return render_template('index.html', products=products)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        db = get_db()
        cursor = db.execute('SELECT * FROM users WHERE username = ?', (username,))
        user_data = cursor.fetchone()

        if user_data and check_password_hash(user_data['password'], password):
            role = user_data['role'] if 'role' in user_data.keys() else 'user'
            user = User(
                id=user_data['id'],
                username=user_data['username'],
                password_hash=user_data['password'],
                role=role
            )
            login_user(user)
            flash('Вы успешно вошли!', 'success')
            return redirect(url_for('main'))
        else:
            flash('Неверный логин или пароль!', 'error')

    return render_template('index.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if current_user.is_authenticated:
        flash('Вы уже авторизованы!', 'info')
        return redirect(url_for('main'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            flash('Все поля обязательны для заполнения!', 'error')
            return redirect(url_for('main'))

        try:
            db = get_db()
            existing_user = db.execute(
                'SELECT id FROM users WHERE username = ?',
                (username,)
            ).fetchone()

            if existing_user:
                flash('Пользователь с таким именем уже существует!', 'error')
                return redirect(url_for('main'))

            role = 'admin' if username.lower() == 'admin123' else 'user'
            password_hash = generate_password_hash(password)

            cursor = db.execute(
                '''INSERT INTO users 
                   (username, password, role) 
                   VALUES (?, ?, ?)''',
                (username, password_hash, role)
            )
            db.commit()

            flash('Регистрация прошла успешно! Теперь вы можете войти.', 'success')
            return redirect(url_for('login'))

        except sqlite3.Error as e:
            db.rollback()
            flash('Произошла ошибка при регистрации. Попробуйте позже.', 'error')
            print(f'Ошибка регистрации: {str(e)}')

    return render_template('index.html')


@app.route('/profile')
@login_required
def profile():
    db = get_db()
    user_data = db.execute(
        'SELECT username FROM users WHERE id = ?',
        (current_user.id,)
    ).fetchone()

    return render_template('profile.html', user=user_data)


@app.route('/cart')
@login_required
def cart():
    db = get_db()

    cart_items = db.execute('''
        SELECT c.id as cart_id, p.id as product_id, p.name, p.description, p.price, p.image_url, c.quantity
        FROM cart c
        JOIN products p ON c.product_id = p.id
        WHERE c.user_id = ?
        ORDER BY c.added_at DESC
    ''', (current_user.id,)).fetchall()

    total = sum(item['price'] * item['quantity'] for item in cart_items)

    return render_template('cart.html', cart_items=cart_items, total=total)


@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    try:
        db = get_db()

        product = db.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
        if not product:
            flash('Товар не найден!', 'error')
            return redirect(url_for('main'))

        existing_item = db.execute(
            'SELECT * FROM cart WHERE user_id = ? AND product_id = ?',
            (current_user.id, product_id)
        ).fetchone()

        if existing_item:
            db.execute(
                'UPDATE cart SET quantity = quantity + 1 WHERE id = ?',
                (existing_item['id'],)
            )
        else:
            db.execute(
                'INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, 1)',
                (current_user.id, product_id)
            )

        db.commit()
        flash('Товар добавлен в корзину!', 'success')

    except sqlite3.Error as e:
        db.rollback()
        flash('Ошибка при добавлении товара в корзину', 'error')
        print(f'Ошибка корзины: {str(e)}')

    return redirect(request.referrer or url_for('main'))


@app.route('/update_cart/<int:cart_id>', methods=['POST'])
@login_required
def update_cart(cart_id):
    try:
        quantity = int(request.form.get('quantity', 1))
        db = get_db()

        if quantity <= 0:
            db.execute('DELETE FROM cart WHERE id = ? AND user_id = ?', (cart_id, current_user.id))
        else:
            db.execute(
                'UPDATE cart SET quantity = ? WHERE id = ? AND user_id = ?',
                (quantity, cart_id, current_user.id)
            )

        db.commit()
        flash('Корзина обновлена!', 'success')

    except (ValueError, sqlite3.Error) as e:
        db.rollback()
        flash('Ошибка при обновлении корзины', 'error')
        print(f'Ошибка обновления корзины: {str(e)}')

    return redirect(url_for('cart'))


@app.route('/remove_from_cart/<int:cart_id>')
@login_required
def remove_from_cart(cart_id):
    try:
        db = get_db()
        db.execute('DELETE FROM cart WHERE id = ? AND user_id = ?', (cart_id, current_user.id))
        db.commit()
        flash('Товар удален из корзины!', 'success')
    except sqlite3.Error as e:
        db.rollback()
        flash('Ошибка при удалении товара из корзины', 'error')
        print(f'Ошибка удаления из корзины: {str(e)}')

    return redirect(url_for('cart'))


@app.route('/clear_cart')
@login_required
def clear_cart():
    try:
        db = get_db()
        db.execute('DELETE FROM cart WHERE user_id = ?', (current_user.id,))
        db.commit()
        flash('Корзина очищена!', 'success')
    except sqlite3.Error as e:
        db.rollback()
        flash('Ошибка при очистке корзины', 'error')
        print(f'Ошибка очистки корзины: {str(e)}')

    return redirect(url_for('cart'))


@app.route('/api/cart_count')
@login_required
def api_cart_count():
    db = get_db()
    count = db.execute(
        'SELECT SUM(quantity) as total FROM cart WHERE user_id = ?',
        (current_user.id,)
    ).fetchone()['total'] or 0

    return jsonify({'count': count})


@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    db = get_db()

    if request.method == 'POST':
        card_number = request.form.get('card_number', '').strip()
        card_expiry = request.form.get('card_expiry', '').strip()
        card_cvv = request.form.get('card_cvv', '').strip()
        card_holder = request.form.get('card_holder', '').strip()

        if not all([card_number, card_expiry, card_cvv, card_holder]):
            flash('Все поля карты обязательны для заполнения!', 'error')
            return redirect(url_for('checkout'))

        if len(card_number.replace(' ', '')) != 16 or not card_number.replace(' ', '').isdigit():
            flash('Неверный номер карты!', 'error')
            return redirect(url_for('checkout'))

        cart_items = db.execute('''
            SELECT c.id as cart_id, p.id as product_id, p.name, p.price, c.quantity
            FROM cart c
            JOIN products p ON c.product_id = p.id
            WHERE c.user_id = ?
        ''', (current_user.id,)).fetchall()

        if not cart_items:
            flash('Корзина пуста!', 'error')
            return redirect(url_for('cart'))

        total = sum(item['price'] * item['quantity'] for item in cart_items)

        try:
            cursor = db.execute('''
                INSERT INTO orders (user_id, total_amount, status, created_at)
                VALUES (?, ?, 'pending', CURRENT_TIMESTAMP)
            ''', (current_user.id, total))

            order_id = cursor.lastrowid

            for item in cart_items:
                db.execute('''
                    INSERT INTO order_items (order_id, product_id, quantity, price)
                    VALUES (?, ?, ?, ?)
                ''', (order_id, item['product_id'], item['quantity'], item['price']))

            db.execute('DELETE FROM cart WHERE user_id = ?', (current_user.id,))

            db.commit()

            flash('Заказ успешно оформлен! Спасибо за покупку!', 'success')
            return redirect(url_for('order_success', order_id=order_id))

        except sqlite3.Error as e:
            db.rollback()
            flash('Ошибка при оформлении заказа. Попробуйте позже.', 'error')
            print(f'Ошибка оформления заказа: {str(e)}')

    cart_items = db.execute('''
        SELECT p.name, p.price, c.quantity
        FROM cart c
        JOIN products p ON c.product_id = p.id
        WHERE c.user_id = ?
    ''', (current_user.id,)).fetchall()

    total = sum(item['price'] * item['quantity'] for item in cart_items)

    return render_template('checkout.html', cart_items=cart_items, total=total)


@app.route('/order/success/<int:order_id>')
@login_required
def order_success(order_id):
    db = get_db()
    order = db.execute('''
        SELECT o.*, COUNT(oi.id) as items_count
        FROM orders o
        LEFT JOIN order_items oi ON o.id = oi.order_id
        WHERE o.id = ? AND o.user_id = ?
        GROUP BY o.id
    ''', (order_id, current_user.id)).fetchone()

    if not order:
        flash('Заказ не найден!', 'error')
        return redirect(url_for('main'))

    return render_template('order_success.html', order=order)


if __name__ == '__main__':
    app.run(debug=True)