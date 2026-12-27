import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP

DB = os.environ.get("TWIGGY_DB", "twiggy.db")
app = FastAPI(title="Twiggy Genie Starter")
mcp = FastMCP("Twiggy", stateless_http=True, json_response=True, streamable_http_path="/")

@contextmanager
def conn():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()
    finally:
        db.close()

def init():
    with conn() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, salt TEXT, diet TEXT, allergens TEXT, city TEXT, budget INTEGER, address TEXT);
        CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY, user_id INTEGER);
        CREATE TABLE IF NOT EXISTS restaurants(id INTEGER PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT, rating REAL, distance_km REAL, is_open INTEGER);
        CREATE TABLE IF NOT EXISTS dishes(id INTEGER PRIMARY KEY, restaurant_id INTEGER, name TEXT, price INTEGER, diet TEXT, allergens TEXT, spice INTEGER, prep INTEGER);
        CREATE TABLE IF NOT EXISTS carts(user_id INTEGER, dish_id INTEGER, qty INTEGER, PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY, user_id INTEGER, fingerprint TEXT, expires REAL, used INTEGER);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, items TEXT, total INTEGER, status TEXT, created REAL);
        """)
        if not db.execute('SELECT 1 FROM restaurants LIMIT 1').fetchone():
            db.executemany('INSERT INTO restaurants VALUES (?,?,?,?,?,?,?)', [(1,'Spice Garden','Hyderabad','Indian',4.5,2.0,1),(2,'Green Bowl','Hyderabad','Healthy',4.3,3.0,1)])
            db.executemany('INSERT INTO dishes VALUES (?,?,?,?,?,?,?,?)', [(1,1,'Spicy Paneer Bowl',249,'veg','["milk"]',4,20),(2,1,'Peanut Noodles',199,'veg','["peanut","wheat"]',3,18),(3,2,'Jain Veg Rice',220,'jain','[]',1,15)])
init()

class Profile(BaseModel):
    diet: str = 'veg'
    allergens: list[str] = Field(default_factory=list)
    city: str = 'Hyderabad'
    budget: int = Field(default=500, ge=0)
    address: str = ''
class Signup(Profile):
    username: str
    password: str
class Login(BaseModel):
    username: str
    password: str
class Add(BaseModel):
    dish_id: int
    quantity: int = Field(default=1, ge=1, le=20)
class Confirm(BaseModel):
    confirmation_id: str

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 250000).hex()
def create_user(p, username=None, password=None):
    if p.diet not in ('veg','jain','eggetarian','nonveg'): raise HTTPException(400,'Invalid diet')
    with conn() as db:
        salt=secrets.token_hex(16)
        try:
            cur=db.execute('INSERT INTO users(username,password_hash,salt,diet,allergens,city,budget,address) VALUES(?,?,?,?,?,?,?,?)',(username,hash_password(password,salt) if password else None,salt,p.diet,json.dumps([a.lower() for a in p.allergens]),p.city,p.budget,p.address))
        except sqlite3.IntegrityError: raise HTTPException(409,'Username already exists')
        token=secrets.token_urlsafe(32)
        db.execute('INSERT INTO tokens VALUES (?,?)',(token,cur.lastrowid))
    return {'token':token}
def user_for(token):
    with conn() as db:
        row=db.execute('SELECT u.* FROM users u JOIN tokens t ON u.id=t.user_id WHERE t.token=?',(token,)).fetchone()
    if not row: raise HTTPException(401,'Invalid bearer token')
    return dict(row)
def bearer(header):
    if not header or not header.lower().startswith('bearer '): raise HTTPException(401,'Bearer token required')
    return user_for(header[7:].strip())
def allowed(dish,user):
    if set(json.loads(dish['allergens'])) & set(json.loads(user['allergens'])): return False
    diet=user['diet']; item=dish['diet']
    return diet=='nonveg' or (diet=='eggetarian' and item in ('veg','jain','eggetarian')) or (diet=='veg' and item in ('veg','jain')) or (diet=='jain' and item=='jain')
def search(user,cuisine=None,max_price=None,min_rating=None,max_eta=None):
    with conn() as db:
        rows=db.execute('SELECT d.*,r.name restaurant,r.city,r.cuisine,r.rating,r.distance_km,r.is_open FROM dishes d JOIN restaurants r ON d.restaurant_id=r.id WHERE r.city=?',(user['city'],)).fetchall()
    return [dict(r)|{'eta_minutes':r['prep']+round(r['distance_km']*5)} for r in rows if r['is_open'] and allowed(r,user) and (not cuisine or cuisine.lower() in r['cuisine'].lower()) and (max_price is None or r['price']<=max_price) and (min_rating is None or r['rating']>=min_rating) and (max_eta is None or r['prep']+round(r['distance_km']*5)<=max_eta)]
def menu(user,restaurant_id):
    return [r for r in search(user) if r['restaurant_id']==restaurant_id]
def cart(user):
    with conn() as db:
        rows=db.execute('SELECT d.*,c.qty,r.name restaurant,r.is_open FROM carts c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=?',(user['id'],)).fetchall()
    items=[dict(r) for r in rows]
    return {'items':items,'total':sum(r['price']*r['qty'] for r in items)}
def add(user,dish_id,quantity=1):
    if quantity<1 or quantity>20: raise HTTPException(400,'Invalid quantity')
    with conn() as db:
        d=db.execute('SELECT d.*,r.is_open,r.city FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?',(dish_id,)).fetchone()
        if not d: raise HTTPException(404,'Dish not found')
        if not d['is_open'] or d['city']!=user['city']: raise HTTPException(400,'Restaurant unavailable')
        if not allowed(d,user): raise HTTPException(400,'Diet or allergen restriction')
        previous=db.execute('SELECT qty FROM carts WHERE user_id=? AND dish_id=?',(user['id'],dish_id)).fetchone()
        if previous and previous['qty']+quantity>20: raise HTTPException(400,'Quantity limit')
        db.execute('INSERT INTO carts VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET qty=qty+excluded.qty',(user['id'],dish_id,quantity))
        db.execute('DELETE FROM previews WHERE user_id=?',(user['id'],))
    return cart(user)
def fingerprint(items):
    return hashlib.sha256(json.dumps([(i['id'],i['qty']) for i in sorted(items,key=lambda x:x['id'])]).encode()).hexdigest()
def validate_cart(user,c):
    if not c['items']: raise HTTPException(400,'Cart is empty')
    for d in c['items']:
        if not d['is_open'] or not allowed(d,user): raise HTTPException(400,'Cart contains unavailable or unsafe dish')
    if c['total']>2000: raise HTTPException(400,'Above ₹2000: reduce cart and reconfirm')
    if c['total']>user['budget']: raise HTTPException(400,'Cart exceeds profile budget')
def preview(user):
    c=cart(user); validate_cart(user,c)
    ident=secrets.token_urlsafe(24)
    with conn() as db: db.execute('INSERT INTO previews VALUES (?,?,?,?,0)',(ident,user['id'],fingerprint(c['items']),time.time()+300))
    return {'confirmation_id':ident,'expires_in_seconds':300,'cart':c}
def place(user,confirmation_id):
    c=cart(user); validate_cart(user,c)
    with conn() as db:
        p=db.execute('SELECT * FROM previews WHERE id=? AND user_id=?',(confirmation_id,user['id'])).fetchone()
        if not p or p['used'] or p['expires']<time.time() or p['fingerprint']!=fingerprint(c['items']): raise HTTPException(400,'Invalid, expired or stale confirmation')
        db.execute('UPDATE previews SET used=1 WHERE id=?',(confirmation_id,))
        order=db.execute('INSERT INTO orders(user_id,items,total,status,created) VALUES(?,?,?,?,?)',(user['id'],json.dumps(c['items']),c['total'],'PLACED',time.time()))
        db.execute('DELETE FROM carts WHERE user_id=?',(user['id'],))
        return {'order_id':order.lastrowid,'status':'PLACED','total':c['total']}
def track(user,order_id):
    with conn() as db: r=db.execute('SELECT * FROM orders WHERE id=? AND user_id=?',(order_id,user['id'])).fetchone()
    if not r: raise HTTPException(404,'Order not found')
    return {'order_id':r['id'],'status':r['status'],'total':r['total']}
def cancel(user,order_id):
    with conn() as db:
        r=db.execute('SELECT * FROM orders WHERE id=? AND user_id=?',(order_id,user['id'])).fetchone()
        if not r: raise HTTPException(404,'Order not found')
        if r['status'] not in ('PLACED','ACCEPTED'): raise HTTPException(400,'Too late to cancel')
        db.execute("UPDATE orders SET status='CANCELLED' WHERE id=?",(order_id,))
    return {'order_id':order_id,'status':'CANCELLED'}

@app.post('/api/eval/token')
def eval_token(profile:Profile): return create_user(profile)
@app.post('/api/signup')
def signup(profile:Signup): return create_user(profile,profile.username,profile.password)
@app.post('/api/login')
def login(data:Login):
    with conn() as db: u=db.execute('SELECT * FROM users WHERE username=?',(data.username,)).fetchone()
    if not u or not u['password_hash'] or not secrets.compare_digest(u['password_hash'],hash_password(data.password,u['salt'])): raise HTTPException(401,'Invalid credentials')
    token=secrets.token_urlsafe(32)
    with conn() as db: db.execute('INSERT INTO tokens VALUES (?,?)',(token,u['id']))
    return {'token':token}
@app.get('/api/restaurants')
def restaurants(authorization:str=Header(default='')):
    u=bearer(authorization)
    with conn() as db: return [dict(r) for r in db.execute('SELECT * FROM restaurants WHERE city=?',(u['city'],))]
@app.get('/api/search')
def search_api(cuisine:str|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta:int|None=None,authorization:str=Header(default='')): return search(bearer(authorization),cuisine,max_price,min_rating,max_eta)
@app.get('/api/menu/{restaurant_id}')
def menu_api(restaurant_id:int,authorization:str=Header(default='')): return menu(bearer(authorization),restaurant_id)
@app.get('/api/cart')
def cart_api(authorization:str=Header(default='')): return cart(bearer(authorization))
@app.post('/api/cart/add')
def add_api(data:Add,authorization:str=Header(default='')): return add(bearer(authorization),data.dish_id,data.quantity)
@app.post('/api/orders/preview')
def preview_api(authorization:str=Header(default='')): return preview(bearer(authorization))
@app.post('/api/orders/place')
def place_api(data:Confirm,authorization:str=Header(default='')): return place(bearer(authorization),data.confirmation_id)
@app.get('/api/orders/{order_id}')
def track_api(order_id:int,authorization:str=Header(default='')): return track(bearer(authorization),order_id)
@app.post('/api/orders/{order_id}/cancel')
def cancel_api(order_id:int,authorization:str=Header(default='')): return cancel(bearer(authorization),order_id)

# MCP tools use a per-request bearer token from the HTTP transport.
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
# The middleware below validates tokens and places an AccessToken in MCP auth context.
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
class MCPAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        if request.url.path.startswith('/mcp'):
            try: bearer(request.headers.get('authorization',''))
            except HTTPException as e: return JSONResponse({'detail':e.detail},status_code=e.status_code)
        return await call_next(request)
app.add_middleware(MCPAuthMiddleware)

def mcp_user():
    # MCP HTTP request is available via FastMCP request context.
    from mcp.server.lowlevel.server import request_ctx
    ctx=request_ctx.get()
    if ctx is None: raise ValueError('MCP request context required')
    return bearer(ctx.request.headers.get('authorization',''))
@mcp.tool()
def search_restaurants(cuisine:str|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta:int|None=None)->list[dict]:
    """Search safe dishes from open restaurants by cuisine, price, rating and ETA."""
    return search(mcp_user(),cuisine,max_price,min_rating,max_eta)
@mcp.tool()
def get_menu(restaurant_id:int)->list[dict]:
    """Get the safe menu of a restaurant."""
    return menu(mcp_user(),restaurant_id)
@mcp.tool()
def add_to_cart(dish_id:int,quantity:int=1)->dict:
    """Add an allowed dish to the authenticated user's cart."""
    return add(mcp_user(),dish_id,quantity)
@mcp.tool()
def view_cart()->dict:
    """View the current user's cart."""
    return cart(mcp_user())
@mcp.tool()
def preview_order()->dict:
    """Preview cart and issue a five-minute one-use confirmation ID."""
    return preview(mcp_user())
@mcp.tool()
def place_order(confirmation_id:str)->dict:
    """Place order only after explicit confirmation with valid preview ID."""
    return place(mcp_user(),confirmation_id)
@mcp.tool()
def track_order(order_id:int)->dict:
    """Get order status for the authenticated user."""
    return track(mcp_user(),order_id)
@mcp.tool()
def cancel_order(order_id:int)->dict:
    """Cancel a placed order if still eligible."""
    return cancel(mcp_user(),order_id)

@app.get('/',response_class=HTMLResponse)
def home(): return Path(__file__).with_name('index.html').read_text()
app.mount('/mcp',mcp.streamable_http_app())

# Initialize MCP lifespan when FastAPI starts.
from contextlib import asynccontextmanager
@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield
app.router.lifespan_context=lifespan
