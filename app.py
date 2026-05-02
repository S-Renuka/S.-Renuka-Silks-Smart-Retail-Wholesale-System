from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
import sqlite3, hashlib, os
from datetime import datetime, timedelta
from functools import wraps

app = Flask(__name__)
app.secret_key = 'renuka_silks_2024_secret'
DB = 'renuka.db'

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def h(p): return hashlib.sha256(p.encode()).hexdigest()

def init_db():
    con = db(); c = con.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT, email TEXT UNIQUE, phone TEXT, password TEXT,
          user_type TEXT DEFAULT 'retail', shop_name TEXT, gst_no TEXT,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS addresses(id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER, line1 TEXT, city TEXT, state TEXT, pincode TEXT, is_default INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, icon TEXT);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT, description TEXT, fabric TEXT, color TEXT, design TEXT,
          retail_price REAL, wholesale_price REAL, min_qty INTEGER DEFAULT 1,
          stock INTEGER DEFAULT 0, delivery_days INTEGER DEFAULT 5,
          category_id INTEGER, discount REAL DEFAULT 0,
          img1 TEXT, img2 TEXT, img3 TEXT,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS cart(id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER, product_id INTEGER, quantity INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER, address_id INTEGER, total REAL,
          payment TEXT, pay_status TEXT DEFAULT 'pending',
          status TEXT DEFAULT 'placed', created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY AUTOINCREMENT,
          order_id INTEGER, product_id INTEGER, qty INTEGER, price REAL);
        CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER, product_id INTEGER, rating INTEGER, review TEXT,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS discounts(id INTEGER PRIMARY KEY AUTOINCREMENT,
          code TEXT UNIQUE, percent REAL, valid_till DATE, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS admin(id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT UNIQUE, password TEXT);
    ''')
    c.execute("INSERT OR IGNORE INTO admin VALUES(1,'admin',?)",(h('admin123'),))
    cats=[('Kanjivaram','🌺'),('Banarasi','✨'),('Mysore Silk','🌸'),('Chanderi','🎋'),('Paithani','🦚')]
    for ct in cats: c.execute("INSERT OR IGNORE INTO categories(name,icon) VALUES(?,?)",ct)
    prods=[
      ('Kanjivaram Gold Zari','Pure silk traditional gold zari work','Silk','Red','Traditional',8500,7000,1,25,5,1,10),
      ('Royal Blue Banarasi','Handwoven Banarasi floral motifs','Silk','Blue','Floral',12000,9500,1,15,7,2,5),
      ('Green Mysore Silk','Lightweight pure Mysore silk','Silk','Green','Plain',5500,4500,1,30,4,3,0),
      ('Pink Chanderi Silk','Elegant chanderi block print','Silk Cotton','Pink','Block Print',3500,2800,2,50,3,4,15),
      ('Purple Paithani','Authentic Paithani peacock motif','Silk','Purple','Peacock',15000,12000,1,10,7,5,0),
      ('Yellow Temple Border','Traditional temple border','Silk','Yellow','Temple',9500,8000,1,20,5,1,8),
    ]
    for p in prods:
        c.execute("INSERT OR IGNORE INTO products(name,description,fabric,color,design,retail_price,wholesale_price,min_qty,stock,delivery_days,category_id,discount) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",p)
    con.commit(); con.close()

def login_req(f):
    @wraps(f)
    def w(*a,**k):
        if 'uid' not in session: return redirect(url_for('login'))
        return f(*a,**k)
    return w

def admin_req(f):
    @wraps(f)
    def w(*a,**k):
        if 'admin' not in session: return redirect(url_for('admin_login'))
        return f(*a,**k)
    return w

# ── CUSTOMER ──────────────────────────────────────────

@app.route('/')
def home():
    # Home is always visible
    con=db()
    cats=con.execute("SELECT * FROM categories").fetchall()
    feat=con.execute("SELECT * FROM products WHERE discount>0 LIMIT 6").fetchall()
    prods=con.execute("SELECT * FROM products ORDER BY id DESC LIMIT 8").fetchall()
    revs=con.execute("""SELECT r.*,u.name un,p.name pn FROM reviews r
        JOIN users u ON r.user_id=u.id JOIN products p ON r.product_id=p.id
        ORDER BY r.created_at DESC LIMIT 4""").fetchall()
    con.close()
    return render_template('home.html',cats=cats,feat=feat,prods=prods,revs=revs)

@app.route('/products')
def products():
    con=db()
    s=request.args.get('s','')
    cat=request.args.get('cat','')
    col=request.args.get('col','')
    srt=request.args.get('srt','')
    q="SELECT p.*,c.name cn FROM products p LEFT JOIN categories c ON p.category_id=c.id WHERE 1=1"
    pr=[]
    if s: q+=" AND p.name LIKE ?"; pr.append(f'%{s}%')
    if cat: q+=" AND p.category_id=?"; pr.append(cat)
    if col: q+=" AND p.color LIKE ?"; pr.append(f'%{col}%')
    q+=" ORDER BY p.retail_price ASC" if srt=='asc' else " ORDER BY p.retail_price DESC" if srt=='desc' else " ORDER BY p.id DESC"
    ps=con.execute(q,pr).fetchall()
    cats=con.execute("SELECT * FROM categories").fetchall()
    con.close()
    return render_template('products.html',prods=ps,cats=cats,s=s,cat=cat)

@app.route('/product/<int:pid>')
def product_detail(pid):
    con=db()
    p=con.execute("SELECT p.*,c.name cn FROM products p LEFT JOIN categories c ON p.category_id=c.id WHERE p.id=?",(pid,)).fetchone()
    revs=con.execute("SELECT r.*,u.name un FROM reviews r JOIN users u ON r.user_id=u.id WHERE r.product_id=?",(pid,)).fetchall()
    avg=con.execute("SELECT AVG(rating) av FROM reviews WHERE product_id=?",(pid,)).fetchone()
    rel=con.execute("SELECT * FROM products WHERE category_id=? AND id!=? LIMIT 4",(p['category_id'],pid)).fetchall()
    con.close()
    return render_template('product_detail.html',p=p,revs=revs,avg=avg,rel=rel)

@app.route('/cart')
@login_req
def cart():
    con=db()
    row=con.execute("SELECT user_type FROM users WHERE id=?",(session['uid'],)).fetchone()
    ut=row['user_type'] if row else 'retail'
    pc='wholesale_price' if ut=='wholesale' else 'retail_price'
    items=con.execute(f"SELECT c.id cid,c.quantity,p.name,p.{pc} price,p.stock,p.discount,p.id pid FROM cart c JOIN products p ON c.product_id=p.id WHERE c.user_id=?",(session['uid'],)).fetchall()
    con.close()
    total=sum(i['price']*i['quantity']*(1-i['discount']/100) for i in items)
    return render_template('cart.html',items=items,total=total)

@app.route('/cart/add/<int:pid>',methods=['POST'])
@login_req
def add_cart(pid):
    qty=int(request.form.get('qty',1))
    con=db()
    ex=con.execute("SELECT * FROM cart WHERE user_id=? AND product_id=?",(session['uid'],pid)).fetchone()
    if ex: con.execute("UPDATE cart SET quantity=quantity+? WHERE id=?",(qty,ex['id']))
    else: con.execute("INSERT INTO cart(user_id,product_id,quantity) VALUES(?,?,?)",(session['uid'],pid,qty))
    con.commit(); con.close()
    flash('Added to cart!','success')
    return redirect(request.referrer or url_for('products'))

@app.route('/cart/remove/<int:cid>')
@login_req
def remove_cart(cid):
    con=db(); con.execute("DELETE FROM cart WHERE id=? AND user_id=?",(cid,session['uid'])); con.commit(); con.close()
    return redirect(url_for('cart'))

@app.route('/cart/update',methods=['POST'])
@login_req
def update_cart():
    cid=request.form.get('cid'); qty=int(request.form.get('qty',1))
    con=db()
    if qty<1: con.execute("DELETE FROM cart WHERE id=?",(cid,))
    else: con.execute("UPDATE cart SET quantity=? WHERE id=?",(qty,cid))
    con.commit(); con.close()
    return redirect(url_for('cart'))

@app.route('/checkout',methods=['GET','POST'])
@login_req
def checkout():
    con=db()
    user=con.execute("SELECT * FROM users WHERE id=?",(session['uid'],)).fetchone()
    pc='wholesale_price' if user and user['user_type']=='wholesale' else 'retail_price'
    items=con.execute(f"SELECT c.id cid,c.quantity,p.id pid,p.name,p.{pc} price,p.discount,p.delivery_days FROM cart c JOIN products p ON c.product_id=p.id WHERE c.user_id=?",(session['uid'],)).fetchall()
    addrs=con.execute("SELECT * FROM addresses WHERE user_id=?",(session['uid'],)).fetchall()
    if request.method=='POST':
        aid=request.form.get('aid')
        if not aid:
            line1=request.form.get('line1','').strip()
            city=request.form.get('city','').strip()
            state=request.form.get('state','').strip()
            pin=request.form.get('pin','').strip()
            if not line1 or not city or not state or not pin:
                flash('Please fill in all address fields (Address, City, State, Pincode) before placing your order.','error')
                total=sum(i['price']*i['quantity']*(1-i['discount']/100) for i in items)
                dd=(datetime.now()+timedelta(days=max((i['delivery_days'] for i in items),default=5))).strftime('%d %b %Y')
                con.close()
                return render_template('checkout.html',items=items,total=total,addrs=addrs,dd=dd)
            con.execute("INSERT INTO addresses(user_id,line1,city,state,pincode) VALUES(?,?,?,?,?)",
                (session['uid'],line1,city,state,pin))
            con.commit(); aid=con.execute("SELECT last_insert_rowid()").fetchone()[0]
        total=sum(i['price']*i['quantity']*(1-i['discount']/100) for i in items)
        con.execute("INSERT INTO orders(user_id,address_id,total,payment) VALUES(?,?,?,?)",
            (session['uid'],aid,total,request.form.get('pay')))
        con.commit(); oid=con.execute("SELECT last_insert_rowid()").fetchone()[0]
        for i in items:
            con.execute("INSERT INTO order_items(order_id,product_id,qty,price) VALUES(?,?,?,?)",(oid,i['pid'],i['quantity'],i['price']))
            con.execute("UPDATE products SET stock=stock-? WHERE id=?",(i['quantity'],i['pid']))
        con.execute("DELETE FROM cart WHERE user_id=?",(session['uid'],))
        con.commit(); con.close()
        flash('Order placed successfully!','success')
        return redirect(url_for('orders'))
    total=sum(i['price']*i['quantity']*(1-i['discount']/100) for i in items)
    dd=(datetime.now()+timedelta(days=max((i['delivery_days'] for i in items),default=5))).strftime('%d %b %Y')
    con.close()
    return render_template('checkout.html',items=items,total=total,addrs=addrs,dd=dd)

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        con=db()
        u=con.execute("SELECT * FROM users WHERE email=? AND password=?",(request.form['email'],h(request.form['pwd']))).fetchone()
        con.close()
        if u:
            session['uid']=u['id']; session['uname']=u['name']; session['utype']=u['user_type']
            return redirect(url_for('account'))
        flash('Invalid credentials','error')
    # Home is always visible
    return render_template('login.html')

@app.route('/register',methods=['GET','POST'])
def register():
    # Home is always visible
    if request.method=='POST':
        con=db()
        try:
            con.execute("INSERT INTO users(name,email,phone,password,user_type,shop_name,gst_no) VALUES(?,?,?,?,?,?,?)",
                (request.form['name'],request.form['email'],request.form['phone'],h(request.form['pwd']),
                 request.form.get('utype','retail'),request.form.get('shop',''),request.form.get('gst','')))
            con.commit()
            u=con.execute("SELECT * FROM users WHERE email=?",(request.form['email'],)).fetchone()
            session['uid']=u['id']; session['uname']=u['name']; session['utype']=u['user_type']
            con.close(); return redirect(url_for('account'))
        except: con.close(); flash('Email already registered','error')
    return render_template('register.html')

@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('home'))

@app.route('/account',methods=['GET','POST'])
@login_req
def account():
    con=db()
    if request.method=='POST':
        con.execute("UPDATE users SET name=?,phone=? WHERE id=?",(request.form['name'],request.form['phone'],session['uid']))
        con.commit(); session['uname']=request.form['name']; flash('Updated!','success')
    user=con.execute("SELECT * FROM users WHERE id=?",(session['uid'],)).fetchone()
    addrs=con.execute("SELECT * FROM addresses WHERE user_id=?",(session['uid'],)).fetchall()
    con.close()
    return render_template('account.html',user=user,addrs=addrs)

@app.route('/orders')
@login_req
def orders():
    con=db()
    ords=con.execute("SELECT o.*,a.line1,a.city FROM orders o LEFT JOIN addresses a ON o.address_id=a.id WHERE o.user_id=? ORDER BY o.created_at DESC",(session['uid'],)).fetchall()
    con.close()
    return render_template('orders.html',ords=ords)

@app.route('/order/<int:oid>')
@login_req
def order_detail(oid):
    con=db()
    o=con.execute("SELECT o.*,a.line1,a.city,a.state,a.pincode FROM orders o LEFT JOIN addresses a ON o.address_id=a.id WHERE o.id=? AND o.user_id=?",(oid,session['uid'])).fetchone()
    items=con.execute("SELECT oi.*,p.name FROM order_items oi JOIN products p ON oi.product_id=p.id WHERE oi.order_id=?",(oid,)).fetchall()
    con.close()
    return render_template('order_detail.html',o=o,items=items)

@app.route('/review/<int:pid>',methods=['POST'])
@login_req
def add_review(pid):
    con=db()
    con.execute("INSERT INTO reviews(user_id,product_id,rating,review) VALUES(?,?,?,?)",
        (session['uid'],pid,request.form['rating'],request.form['review']))
    con.commit(); con.close(); flash('Review added!','success')
    return redirect(url_for('product_detail',pid=pid))

@app.route('/contact')
def contact():
    # Home is always visible
    return render_template('contact.html')

@app.route('/about')
def about():
    # Home is always visible
    return render_template('about.html')

# ── ADMIN ─────────────────────────────────────────────

@app.route('/admin/login',methods=['GET','POST'])
def admin_login():
    if request.method=='POST':
        con=db()
        a=con.execute("SELECT * FROM admin WHERE username=? AND password=?",(request.form['username'],h(request.form['pwd']))).fetchone()
        con.close()
        if a: session['admin']=a['id']; return redirect(url_for('admin_dash'))
        flash('Invalid','error')
    return render_template('admin/login.html')

@app.route('/admin/logout')
def admin_logout(): session.pop('admin',None); return redirect(url_for('admin_login'))

@app.route('/admin')
@admin_req
def admin_dash():
    con=db()
    stats={
        'orders':con.execute("SELECT COUNT(*) c FROM orders").fetchone()['c'],
        'revenue':con.execute("SELECT COALESCE(SUM(total),0) s FROM orders").fetchone()['s'],
        'customers':con.execute("SELECT COUNT(*) c FROM users").fetchone()['c'],
        'products':con.execute("SELECT COUNT(*) c FROM products").fetchone()['c'],
        'placed':con.execute("SELECT COUNT(*) c FROM orders WHERE status='placed'").fetchone()['c'],
        'shipped':con.execute("SELECT COUNT(*) c FROM orders WHERE status='shipped'").fetchone()['c'],
        'delivered':con.execute("SELECT COUNT(*) c FROM orders WHERE status='delivered'").fetchone()['c'],
    }
    low=con.execute("SELECT * FROM products WHERE stock<5").fetchall()
    retail=con.execute("SELECT COALESCE(SUM(o.total),0) s FROM orders o JOIN users u ON o.user_id=u.id WHERE u.user_type='retail'").fetchone()['s']
    whole=con.execute("SELECT COALESCE(SUM(o.total),0) s FROM orders o JOIN users u ON o.user_id=u.id WHERE u.user_type='wholesale'").fetchone()['s']
    recent=con.execute("SELECT o.*,u.name un FROM orders o JOIN users u ON o.user_id=u.id ORDER BY o.created_at DESC LIMIT 8").fetchall()
    con.close()
    return render_template('admin/dashboard.html',stats=stats,low=low,retail=retail,whole=whole,recent=recent)

@app.route('/admin/products')
@admin_req
def admin_products():
    con=db()
    ps=con.execute("SELECT p.*,c.name cn FROM products p LEFT JOIN categories c ON p.category_id=c.id ORDER BY p.id DESC").fetchall()
    cats=con.execute("SELECT * FROM categories").fetchall()
    con.close()
    return render_template('admin/products.html',ps=ps,cats=cats)

@app.route('/admin/product/add',methods=['GET','POST'])
@admin_req
def admin_add_product():
    con=db()
    if request.method=='POST':
        f=request.form
        con.execute("INSERT INTO products(name,description,fabric,color,design,retail_price,wholesale_price,min_qty,stock,delivery_days,category_id,discount) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (f['name'],f['desc'],f['fabric'],f['color'],f['design'],f['rp'],f['wp'],f['mq'],f['stock'],f['dd'],f['cat'],f.get('disc',0)))
        con.commit(); con.close(); flash('Product added!','success')
        return redirect(url_for('admin_products'))
    cats=con.execute("SELECT * FROM categories").fetchall(); con.close()
    return render_template('admin/product_form.html',cats=cats,p=None)

@app.route('/admin/product/edit/<int:pid>',methods=['GET','POST'])
@admin_req
def admin_edit_product(pid):
    con=db()
    if request.method=='POST':
        f=request.form
        con.execute("UPDATE products SET name=?,description=?,fabric=?,color=?,design=?,retail_price=?,wholesale_price=?,min_qty=?,stock=?,delivery_days=?,category_id=?,discount=? WHERE id=?",
            (f['name'],f['desc'],f['fabric'],f['color'],f['design'],f['rp'],f['wp'],f['mq'],f['stock'],f['dd'],f['cat'],f.get('disc',0),pid))
        con.commit(); con.close(); flash('Updated!','success')
        return redirect(url_for('admin_products'))
    p=con.execute("SELECT * FROM products WHERE id=?",(pid,)).fetchone()
    cats=con.execute("SELECT * FROM categories").fetchall(); con.close()
    return render_template('admin/product_form.html',p=p,cats=cats)

@app.route('/admin/product/delete/<int:pid>')
@admin_req
def admin_delete_product(pid):
    con=db(); con.execute("DELETE FROM products WHERE id=?",(pid,)); con.commit(); con.close()
    flash('Deleted!','success'); return redirect(url_for('admin_products'))

@app.route('/admin/orders')
@admin_req
def admin_orders():
    con=db()
    st=request.args.get('st','')
    q="SELECT o.*,u.name un,u.email ue FROM orders o JOIN users u ON o.user_id=u.id"
    if st: q+=f" WHERE o.status='{st}'"
    q+=" ORDER BY o.created_at DESC"
    ords=con.execute(q).fetchall(); con.close()
    return render_template('admin/orders.html',ords=ords,st=st)

@app.route('/admin/order/<int:oid>')
@admin_req
def admin_order_detail(oid):
    con=db()
    o=con.execute("SELECT o.*,u.name un,u.email ue,u.phone up,a.line1,a.city,a.state,a.pincode FROM orders o JOIN users u ON o.user_id=u.id LEFT JOIN addresses a ON o.address_id=a.id WHERE o.id=?",(oid,)).fetchone()
    items=con.execute("SELECT oi.*,p.name pn FROM order_items oi JOIN products p ON oi.product_id=p.id WHERE oi.order_id=?",(oid,)).fetchall()
    con.close()
    return render_template('admin/order_detail.html',o=o,items=items)

@app.route('/admin/order/status/<int:oid>',methods=['POST'])
@admin_req
def update_order_status(oid):
    con=db(); con.execute("UPDATE orders SET status=? WHERE id=?",(request.form['status'],oid)); con.commit(); con.close()
    flash('Status updated!','success'); return redirect(url_for('admin_order_detail',oid=oid))

@app.route('/admin/customers')
@admin_req
def admin_customers():
    con=db(); cs=con.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall(); con.close()
    return render_template('admin/customers.html',cs=cs)

@app.route('/admin/discounts',methods=['GET','POST'])
@admin_req
def admin_discounts():
    con=db()
    if request.method=='POST':
        con.execute("INSERT INTO discounts(code,percent,valid_till) VALUES(?,?,?)",(request.form['code'],request.form['pct'],request.form['till']))
        con.commit(); flash('Added!','success')
    ds=con.execute("SELECT * FROM discounts ORDER BY id DESC").fetchall(); con.close()
    return render_template('admin/discounts.html',ds=ds)

@app.route('/admin/payments')
@admin_req
def admin_payments():
    con=db(); ps=con.execute("SELECT o.*,u.name un,u.email ue FROM orders o JOIN users u ON o.user_id=u.id ORDER BY o.created_at DESC").fetchall(); con.close()
    return render_template('admin/payments.html',ps=ps)

@app.route('/admin/reports')
@admin_req
def admin_reports():
    con=db()
    monthly=con.execute("SELECT strftime('%Y-%m',created_at) mo,SUM(total) rev,COUNT(*) cnt FROM orders GROUP BY mo ORDER BY mo DESC LIMIT 12").fetchall()
    top=con.execute("SELECT p.name,SUM(oi.qty) sold FROM order_items oi JOIN products p ON oi.product_id=p.id GROUP BY oi.product_id ORDER BY sold DESC LIMIT 10").fetchall()
    con.close()
    return render_template('admin/reports.html',monthly=monthly,top=top)

@app.route('/api/cart_count')
def cart_count():
    if 'uid' not in session: return jsonify({'c':0})
    con=db(); n=con.execute("SELECT COALESCE(SUM(quantity),0) c FROM cart WHERE user_id=?",(session['uid'],)).fetchone()['c']; con.close()
    return jsonify({'c':n})

if __name__=='__main__':
    init_db(); app.run(debug=True,port=5000)
