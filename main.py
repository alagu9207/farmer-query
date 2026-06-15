
# =========================
# Farmer Query Bot Backend (Gemini AI - FIXED)
# =========================

from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import Optional
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta
import requests
import google.generativeai as genai

# =========================
# CONFIG
# =========================

DATABASE_URL = "sqlite:///./farmer_bot.db"
SECRET_KEY = "CHANGE_THIS_SECRET_KEY"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

WEATHER_API_KEY = "d508b1ed1e6d9529d83897d62afd464c"

# ✅ Gemini API Key
GEMINI_API_KEY = "YOUR_REAL_API_KEY"

# ✅ Correct Gemini Setup (FREE TIER)
genai.configure(api_key=GEMINI_API_KEY)

# =========================
# DB SETUP
# =========================

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# =========================
# SECURITY
# =========================

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password: str, hashed: str):
    return pwd_context.verify(password, hashed)

def create_token(data: dict):
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

# =========================
# MODELS
# =========================

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    email = Column(String(150), unique=True, index=True)
    password = Column(String(255))
    language = Column(String(50), default="english")
    created_at = Column(DateTime, default=datetime.utcnow)

class ChatHistory(Base):
    __tablename__ = "chat_history"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    question = Column(Text)
    answer = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class MarketPrice(Base):
    __tablename__ = "market_prices"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer)
    crop = Column(String(100))
    price = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# =========================
# APP
# =========================

app = FastAPI(title="Farmer Query AI Backend (Gemini)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# DEPENDENCIES
# =========================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    payload = decode_token(token)
    user = db.query(User).filter(User.id == payload["user_id"]).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

# =========================
# SCHEMAS
# =========================

class Register(BaseModel):
    name: str
    email: EmailStr
    password: str
    language: Optional[str] = "english"

class Login(BaseModel):
    email: EmailStr
    password: str

class Query(BaseModel):
    question: str

class Market(BaseModel):
    crop: str
    price: str

# =========================
# AUTH
# =========================

@app.post("/auth/register")
def register(data: Register, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(400, "Email already registered")
    user = User(
        name=data.name,
        email=data.email,
        password=hash_password(data.password),
        language=data.language
    )
    db.add(user)
    db.commit()
    return {"message": "Registered successfully"}

@app.post("/auth/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not verify_password(data.password, user.password):
        raise HTTPException(401, "Invalid credentials")
    return {
        "access_token": create_token({"user_id": user.id}),
        "token_type": "bearer",
        "name": user.name
    }

# =========================
# 🤖 AI QUERY (FINAL FIX)
# =========================

@app.post("/ai/query")
def ai_query(data: Query, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        model = genai.GenerativeModel("gemini-pro")

        response = model.generate_content(
            f"You are an agriculture expert.\n"
            f"Answer in {user.language}.\n"
            f"Give simple advice.\n\n"
            f"Question: {data.question}"
        )

        answer = response.text.strip()

    except Exception as e:
        print("GEMINI ERROR:", e)
        raise HTTPException(500, "AI service error")

    db.add(ChatHistory(user_id=user.id, question=data.question, answer=answer))
    db.commit()
    return {"answer": answer}

# =========================
# WEATHER
# =========================

@app.get("/weather")
def weather(city: str, user: User = Depends(get_current_user)):
    r = requests.get(
        "https://api.openweathermap.org/data/2.5/weather",
        params={"q": city, "appid": WEATHER_API_KEY, "units": "metric"}
    ).json()

    if r.get("cod") != 200:
        raise HTTPException(400, r)

    return {
        "temperature": r["main"]["temp"],
        "condition": r["weather"][0]["description"]
    }

# =========================
# MARKET
# =========================

@app.post("/market")
def market(data: Market, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.add(MarketPrice(user_id=user.id, crop=data.crop, price=data.price))
    db.commit()
    return {"message": "Saved"}

# =========================
# Farmer Query Bot Backend (Gemini AI - FIXED)
# =========================

from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import Optional
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta
import requests
import google.generativeai as genai

# =========================
# CONFIG
# =========================

DATABASE_URL = "sqlite:///./farmer_bot.db"
SECRET_KEY = "CHANGE_THIS_SECRET_KEY"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

WEATHER_API_KEY = "d508b1ed1e6d9529d83897d62afd464c"

# ✅ Gemini API Key
GEMINI_API_KEY = "YOUR_REAL_API_KEY"

# ✅ Correct Gemini Setup (FREE TIER)
genai.configure(api_key=GEMINI_API_KEY)

# =========================
# DB SETUP
# =========================

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# =========================
# SECURITY
# =========================

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password: str, hashed: str):
    return pwd_context.verify(password, hashed)

def create_token(data: dict):
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

# =========================
# MODELS
# =========================

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    email = Column(String(150), unique=True, index=True)
    password = Column(String(255))
    language = Column(String(50), default="english")
    created_at = Column(DateTime, default=datetime.utcnow)

class ChatHistory(Base):
    __tablename__ = "chat_history"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    question = Column(Text)
    answer = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class MarketPrice(Base):
    __tablename__ = "market_prices"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer)
    crop = Column(String(100))
    price = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# =========================
# APP
# =========================

app = FastAPI(title="Farmer Query AI Backend (Gemini)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# DEPENDENCIES
# =========================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    payload = decode_token(token)
    user = db.query(User).filter(User.id == payload["user_id"]).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

# =========================
# SCHEMAS
# =========================

class Register(BaseModel):
    name: str
    email: EmailStr
    password: str
    language: Optional[str] = "english"

class Login(BaseModel):
    email: EmailStr
    password: str

class Query(BaseModel):
    question: str

class Market(BaseModel):
    crop: str
    price: str

# =========================
# AUTH
# =========================

@app.post("/auth/register")
def register(data: Register, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(400, "Email already registered")
    user = User(
        name=data.name,
        email=data.email,
        password=hash_password(data.password),
        language=data.language
    )
    db.add(user)
    db.commit()
    return {"message": "Registered successfully"}

@app.post("/auth/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not verify_password(data.password, user.password):
        raise HTTPException(401, "Invalid credentials")
    return {
        "access_token": create_token({"user_id": user.id}),
        "token_type": "bearer",
        "name": user.name
    }

# =========================
# 🤖 AI QUERY (FINAL FIX)
# =========================

@app.post("/ai/query")
def ai_query(data: Query, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        model = genai.GenerativeModel("gemini-pro")

        response = model.generate_content(
            f"You are an agriculture expert.\n"
            f"Answer in {user.language}.\n"
            f"Give simple advice.\n\n"
            f"Question: {data.question}"
        )

        answer = response.text.strip()

    except Exception as e:
        print("GEMINI ERROR:", e)
        raise HTTPException(500, "AI service error")

    db.add(ChatHistory(user_id=user.id, question=data.question, answer=answer))
    db.commit()
    return {"answer": answer}

# =========================
# WEATHER
# =========================

@app.get("/weather")
def weather(city: str, user: User = Depends(get_current_user)):
    r = requests.get(
        "https://api.openweathermap.org/data/2.5/weather",
        params={"q": city, "appid": WEATHER_API_KEY, "units": "metric"}
    ).json()

    if r.get("cod") != 200:
        raise HTTPException(400, r)

    return {
        "temperature": r["main"]["temp"],
        "condition": r["weather"][0]["description"]
    }

# =========================
# MARKET
# =========================

@app.post("/market")
def market(data: Market, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.add(MarketPrice(user_id=user.id, crop=data.crop, price=data.price))
    db.commit()
    return {"message": "Saved"}

