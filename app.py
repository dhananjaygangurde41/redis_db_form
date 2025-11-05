from flask import Flask, render_template, request
import psycopg2
import redis
import time
from config import POSTGRES, REDIS
from flask import redirect, url_for
import os
import json

app = Flask(__name__)

# Wait for DB ready
import time
time.sleep(5)

# Connect to PostgreSQL
conn = psycopg2.connect(**POSTGRES)
cur = conn.cursor()

# Create table if not exists
cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        name VARCHAR(100),
        phone VARCHAR(20)
    )
""")
conn.commit()

# Connect to Redis
r = redis.Redis(**REDIS)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/add', methods=['POST'])
def add_data():
    name = request.form['name']
    phone = request.form['phone']

    cur.execute("INSERT INTO users (name, phone) VALUES (%s, %s)", (name, phone))
    conn.commit()
    return "✅ Data Added Successfully! <a href='/'>Go Back</a>"

@app.route('/search', methods=['POST'])
def search():
    try:
        name = request.form['name']

        # Measure Redis lookup time
        start_time = time.time()
        cached = r.get(name)
        redis_time = round(time.time() - start_time, 5)

        # Increment counter for this name
        r.incr(f"count:{name}")
        user_search_count = int(r.get(f"count:{name}") or 0)

        if cached:
            data = json.loads(cached)
            source = "Redis"
            return render_template(
                "result.html",
                name=data.get("name"),
                phone=data.get("phone"),
                source=source,
                redis_time=redis_time,
                db_time=None,
                search_count=user_search_count
            )

        # Search in PostgreSQL if not in Redis
        start_time = time.time()
        cur.execute("SELECT name, phone FROM users WHERE name = %s", (name,))
        result = cur.fetchone()
        db_time = round(time.time() - start_time, 5)

        if result:
            name, phone = result
            # Cache it for next time
            r.set(name, json.dumps({"name": name, "phone": phone}))
            source = "PostgreSQL"
            return render_template(
                "result.html",
                name=name,
                phone=phone,
                source=source,
                redis_time=redis_time,
                db_time=db_time,
                search_count=user_search_count
            )
        else:
            return f"No data found for {name}"

    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"❌ Error occurred: {str(e)}"



@app.route('/show_db')
def show_db():
    cur.execute("SELECT name, phone FROM users")
    rows = cur.fetchall()
    return render_template('show.html', source='PostgreSQL Database', data=rows)

@app.route('/show_redis')
def show_redis():
    keys = r.keys('*')
    data = []
    for key in keys:
        value = r.get(key)
        ttl = r.ttl(key)  # Time to live in seconds (-1 = no expiry)
        if ttl == -1:
            ttl_str = "∞ (No Expiry)"
        elif ttl == -2:
            ttl_str = "Expired/Deleted"
        else:
            ttl_str = f"{ttl} sec"
        data.append((key.decode('utf-8'), value.decode('utf-8'), ttl_str))
    return render_template('show.html', source='Redis Cache', data=data, show_ttl=True)

@app.route('/clear_redis')
def clear_redis():
    r.flushall()
    return "🗑️ All Redis cache cleared! <a href='/show_redis'>Go Back</a>"

@app.route('/delete_redis_key/<key>')
def delete_redis_key(key):
    r.delete(key)
    return f"❌ Deleted Redis key: <b>{key}</b> <a href='/show_redis'>Go Back</a>"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)

