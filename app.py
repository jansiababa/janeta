
import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.secret_key = 'secretkey'  # change in production

# Database
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///products.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# File uploads
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'gif'}

db = SQLAlchemy(app)

# Login
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# MODELS
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Float, nullable=False)
    size = db.Column(db.String(20), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    date_added = db.Column(db.String(20), nullable=False)
    image_filename = db.Column(db.String(200), nullable=True)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(50), default='Pending')  # Pending, Processing, Delivered, Cancelled
    total = db.Column(db.Float, nullable=False)
    shipping_address = db.Column(db.String(300), nullable=True)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)

with app.app_context():
    db.create_all()

# Login loader
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Helper - allowed file
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXT

# ---------- AUTH ROUTES -------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if User.query.filter_by(username=username).first():
            flash('Username already exists.')
            return redirect(url_for('register'))
        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('Account created. Please login.')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash('Logged in successfully.')
            return redirect(url_for('index'))
        flash('Invalid credentials.')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out.')
    return redirect(url_for('index'))

# ---------- PRODUCT CRUD (admin) -------------
@app.route('/add', methods=['GET', 'POST'])
@login_required
def add_product():
    if not current_user.is_admin:
        flash('Admin access required.')
        return redirect(url_for('index'))

    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        price = float(request.form['price'])
        size = request.form['size']
        category = request.form['category']
        date_added = request.form.get('date_added', datetime.utcnow().strftime('%Y-%m-%d'))
        image = request.files.get('image')
        filename = None
        if image and allowed_file(image.filename):
            filename = f"{int(datetime.utcnow().timestamp())}_{image.filename}"
            image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        new_product = Product(name=name, description=description,
                              price=price, size=size,
                              category=category, date_added=date_added,
                              image_filename=filename)
        db.session.add(new_product)
        db.session.commit()
        flash('✅ Product added successfully!')
        return redirect(url_for('index'))
    return render_template('add_product.html')

@app.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_product(id):
    if not current_user.is_admin:
        flash('Admin access required.')
        return redirect(url_for('index'))
    product = Product.query.get_or_404(id)
    if request.method == 'POST':
        product.name = request.form['name']
        product.description = request.form['description']
        product.price = float(request.form['price'])
        product.size = request.form['size']
        product.category = request.form['category']
        product.date_added = request.form.get('date_added', product.date_added)
        image = request.files.get('image')
        if image and allowed_file(image.filename):
            filename = f"{int(datetime.utcnow().timestamp())}_{image.filename}"
            image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            product.image_filename = filename
        db.session.commit()
        flash('✏️ Product updated successfully!')
        return redirect(url_for('index'))
    return render_template('edit_product.html', product=product)

@app.route('/delete/<int:id>')
@login_required
def delete_product(id):
    if not current_user.is_admin:
        flash('Admin access required.')
        return redirect(url_for('index'))
    product = Product.query.get_or_404(id)
    if product.image_filename:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], product.image_filename))
        except Exception:
            pass
    db.session.delete(product)
    db.session.commit()
    flash('🗑️ Product deleted successfully!')
    return redirect(url_for('index'))

# ---------- HOME (product grid) -------------
@app.route('/')
def index():
    products = Product.query.all()
    return render_template('index.html', products=products)


# ---------- CART SYSTEM -------------
def _init_cart():
    if 'cart' not in session:
        session['cart'] = {}

@app.route('/add-to-cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    _init_cart()
    qty = int(request.form.get('quantity', 1))
    cart = session['cart']
    cart[str(product_id)] = cart.get(str(product_id), 0) + qty
    session['cart'] = cart
    flash('Added to cart.')
    return redirect(url_for('cart'))

@app.route("/cart")
def cart():
    _init_cart()
    cart = session.get('cart', {})

    items = []
    total = 0.0

    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            subtotal = product.price * qty
            items.append({
                'product': product,
                'qty': qty,
                'subtotal': subtotal
            })
            total += subtotal

    return render_template("cart.html", items=items, total=total)

# ✅ Update cart quantities
@app.route('/update-cart', methods=['POST'])
def update_cart():
    _init_cart()
    cart = session.get('cart', {})

    for key, val in request.form.items():
        if key.startswith('qty_'):
            pid = key.split('_', 1)[1]
            try:
                qty = int(val)
                if qty > 0:
                    cart[pid] = qty
                else:
                    cart.pop(pid, None)
            except ValueError:
                pass

    session['cart'] = cart
    session.modified = True
    flash('🛒 Cart updated successfully.')
    return redirect(url_for('cart'))

# ✅ Clear cart
@app.route('/clear-cart')
def clear_cart():
    session.pop('cart', None)
    flash('🗑️ Cart cleared.')
    return redirect(url_for('cart'))

@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    _init_cart()
    cart = session.get('cart', {})
    if not cart:
        flash('Your cart is empty.')
        return redirect(url_for('index'))

    items = []
    total = 0.0
    for pid, qty in cart.items():
        p = Product.query.get(int(pid))
        if not p:
            continue
        subtotal = p.price * qty
        items.append({
            'product': p,
            'qty': qty,
            'subtotal': subtotal
        })
        total += subtotal

    if request.method == 'POST':
        shipping_address = request.form.get('address')
        order = Order(user_id=current_user.id, total=total, shipping_address=shipping_address, status='Pending')
        db.session.add(order)
        db.session.flush()  # get order.id before commit
        for item in items:
            oi = OrderItem(
                order_id=order.id,
                product_id=item['product'].id,
                quantity=item['qty'],
                price=item['product'].price
            )
            db.session.add(oi)
        db.session.commit()
        session.pop('cart', None)
        flash('✅ Order placed successfully!')
        return redirect(url_for('index'))

    return render_template('checkout.html', items=items, total=total)

# ---------- ADMIN ORDERS -------------
@app.route('/admin/orders')
@login_required
def admin_orders():
    if not current_user.is_admin:
        flash('Admin access required.')
        return redirect(url_for('index'))
    orders = Order.query.order_by(Order.created_at.desc()).all()
    orders_with_items = []
    for o in orders:
        items = OrderItem.query.filter_by(order_id=o.id).all()
        orders_with_items.append((o, items))
    return render_template('admin_orders.html', orders=orders_with_items)

@app.route('/admin/order/<int:order_id>/update-status', methods=['POST'])
@login_required
def update_order_status(order_id):
    if not current_user.is_admin:
        flash('Admin access required.')
        return redirect(url_for('index'))
    order = Order.query.get_or_404(order_id)
    order.status = request.form.get('status', order.status)
    db.session.commit()
    flash('Order status updated.')
    return redirect(url_for('admin_orders'))

# ---------- UPLOADS ----------
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
# ---------- MAIN ----------
if __name__ == '__main__':
   with app.app_context():
    # ✅ Add sample products if not existing
    sample_products = [
        {
            "name": "Elegant Leather Bag",
            "description": "Premium green leather handbag with adjustable strap.",
            "price": 2499.99,
            "size": "Medium",
            "category": "Women’s Bags",
            "image_filename": "bag1.jpg"
        },
        {
            "name": "Classic Tote Bag",
            "description": "Spacious tote bag perfect for work or travel.",
            "price": 1999.99,
            "size": "Large",
            "category": "Women’s Bags",
            "image_filename": "bag2.jpg"
        },
        {
            "name": "Mini Crossbody",
            "description": "Chic mini crossbody bag for casual outings.",
            "price": 1499.99,
            "size": "Small",
            "category": "Women’s Bags",
            "image_filename": "bag3.jpg"
        },
        {
            "name": "Luxury Backpack",
            "description": "Stylish backpack with multiple compartments.",
            "price": 2999.99,
            "size": "Medium",
            "category": "Unisex",
            "image_filename": "bag4.jpg"
        }
    ]

    for p in sample_products:
        if not Product.query.filter_by(name=p['name']).first():
            new_product = Product(
                name=p['name'],
                description=p['description'],
                price=p['price'],
                size=p['size'],
                category=p['category'],
                date_added=datetime.utcnow().strftime('%Y-%m-%d'),
                image_filename=p['image_filename']
            )
            db.session.add(new_product)
    db.session.commit()
    print("✅ Sample products added!")

    app.run(debug=True)  

