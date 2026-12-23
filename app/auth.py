import base64, hashlib, hmac, json, secrets, time
from .config import env

def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 260000).hex()
    return salt + "$" + digest

def verify_password(password, encoded):
    salt, digest = encoded.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 260000).hex()
    return hmac.compare_digest(check, digest)

def b64(raw): return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
def unb64(raw): return base64.urlsafe_b64decode(raw+"="*(-len(raw)%4))
def secret(db):
    if env("JWT_SECRET"): return env("JWT_SECRET").encode()
    db.execute("INSERT INTO settings VALUES ('jwt_secret',%s) ON CONFLICT DO NOTHING",(secrets.token_hex(32),))
    return db.execute("SELECT value FROM settings WHERE key='jwt_secret'").fetchone()[0].encode()

def token_for(user_id, key):
    header=b64(b'{"alg":"HS256","typ":"JWT"}')
    claims=b64(json.dumps({"sub":str(user_id),"exp":int(time.time())+86400,"iat":int(time.time())}).encode())
    base=header+"."+claims
    return base+"."+b64(hmac.new(key,base.encode(),hashlib.sha256).digest())

def token_user(token, key):
    try:
        header, claims, signature = token.split(".")
        if not hmac.compare_digest(b64(hmac.new(key,(header+"."+claims).encode(),hashlib.sha256).digest()),signature):
            return None
        if json.loads(unb64(header)).get("alg")!="HS256": return None
        data=json.loads(unb64(claims))
        if data["exp"] <= time.time(): return None
        return int(data["sub"])
    except (ValueError, TypeError, KeyError, UnicodeError): return None

def public_user(row): return {"id":row["id"],"email":row["email"],"name":row["name"],"role":row["role"]}
