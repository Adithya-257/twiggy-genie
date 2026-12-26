import asyncio
import os
import httpx
from fastapi import Request
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

import sqlite3
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse, StreamingResponse
from . import commerce
from .db import authenticate, create_user, db, get_user, init_db, issue_token, verify_password
from .models import (Cart, CartChange, Login, MenuResult, Order, PlaceRequest,
                     Preview, Profile, SearchFilters, SearchResult, Signup)
from .mcp_server import mcp
from .agent import AgentRequest,run_agent

mcp_app=mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(app):
    init_db()
    async with mcp.session_manager.run():
        yield

app=FastAPI(title="Twiggy Commerce API",version="0.2.0",lifespan=lifespan)
bearer=HTTPBearer(auto_error=False)

def user(credentials: HTTPAuthorizationCredentials|None=Depends(bearer)):
    uid=authenticate(credentials.credentials if credentials else None)
    if not uid:
        raise HTTPException(401,"Invalid or expired bearer token",headers={"WWW-Authenticate":"Bearer"})
    return uid

@app.exception_handler(commerce.CommerceError)
async def commerce_error(request, exc):
    return JSONResponse({"detail":str(exc)},status_code=exc.status)

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

web = Path(__file__).resolve().parents[1] / "frontend" / "dist"
app.mount("/assets", StaticFiles(directory=web / "assets", check_dir=False), name="assets")

@app.get("/evaluate",include_in_schema=False)
@app.get("/")
def root():
    if (web / "index.html").is_file():
        return FileResponse(web / "index.html", headers={"Cache-Control":"no-cache"})
    return {"service":"Twiggy Genie backend","docs":"/docs","mcp":"/mcp","status":"agent checkpoint"}

@app.get("/health")
def health():
    with db() as c:
        return {"status":"ok","restaurants":c.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0],
                "dishes":c.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]}

@app.post("/api/eval/token",status_code=201)
def eval_token(profile: Profile):
    # Required intentionally open demo/eval endpoint: creates an isolated new account.
    return {"token":create_user(profile)}

@app.post("/api/auth/signup",status_code=201)
def signup(body: Signup):
    if "@" not in body.email: raise HTTPException(422,"Email address required")
    try:
        return {"token":create_user(Profile(**body.model_dump(exclude={"email","password"})),
                                    body.email.strip().lower(),body.password)}
    except sqlite3.IntegrityError:
        raise HTTPException(409,"Email already registered")

@app.post("/api/auth/login")
def login(body: Login):
    with db(write=True) as c:
        row=c.execute("SELECT id,password_hash FROM users WHERE email=?",(body.email.strip().lower(),)).fetchone()
        if not row or not verify_password(body.password,row["password_hash"]):
            raise HTTPException(401,"Invalid email or password")
        return {"token":issue_token(c,row["id"])}

@app.get("/api/profile",response_model=Profile)
def profile(uid: str=Depends(user)):
    with db() as c: return get_user(c,uid)[0]

@app.put("/api/profile",response_model=Profile)
def update_profile(body: Profile,uid: str=Depends(user)):
    # Profile edits are explicit authenticated UI/REST actions, not MCP tools.
    # They reset the cart and invalidate all existing previews.
    with db(write=True) as c:
        c.execute("DELETE FROM cart_items WHERE user_id=?",(uid,))
        c.execute("DELETE FROM genie_sessions WHERE user_id=?",(uid,))
        c.execute("UPDATE users SET profile=?,revision=revision+1,cart_limit=NULL WHERE id=?",(body.model_dump_json(),uid))
    return body

@app.post("/api/restaurants/search",response_model=SearchResult)
def search(body: SearchFilters,uid: str=Depends(user)): return commerce.search(uid,body)

@app.get("/api/restaurants/{restaurant_id}/menu",response_model=MenuResult)
def get_menu(restaurant_id: str,uid: str=Depends(user)): return commerce.menu(uid,restaurant_id)

@app.get("/api/cart",response_model=Cart)
def cart(uid: str=Depends(user)): return commerce.view_cart(uid)

@app.delete("/api/cart",response_model=Cart)
def clear_cart(revision: int,uid: str=Depends(user)):
    return commerce.clear_cart(uid,revision)

@app.post("/api/cart/items",response_model=Cart)
def add(body: CartChange,uid: str=Depends(user)): return commerce.change_cart(uid,body)

@app.post("/api/orders/preview",response_model=Preview)
def preview(uid: str=Depends(user)): return commerce.preview_order(uid)

@app.post("/api/orders",response_model=Order)
def place(body: PlaceRequest,uid: str=Depends(user)): return commerce.place_order(uid,body.confirmation_id,body.confirm_high_total)

@app.get("/api/orders",response_model=list[Order])
def recent_orders(uid: str=Depends(user)):
    with db() as c:
        rows = c.execute("SELECT id FROM orders WHERE user_id=? ORDER BY created_at DESC LIMIT 20", (uid,))
        return [commerce.order_for(c, uid, row["id"]) for row in rows]

@app.get("/api/orders/{order_id}/stream")
async def order_events(order_id: str, uid: str=Depends(user)):
    first = await asyncio.to_thread(commerce.track_order, uid, order_id)

    async def changes():
        current, previous = first, None
        while True:
            if current.status != previous:
                yield f"data: {current.model_dump_json()}\n\n"
                previous = current.status
            if previous in {"CANCELLED", "DELIVERED"}:
                return
            await asyncio.sleep(2)
            current = await asyncio.to_thread(commerce.track_order, uid, order_id)

    return StreamingResponse(changes(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.get("/api/orders/{order_id}",response_model=Order)
def track(order_id: str,uid: str=Depends(user)): return commerce.track_order(uid,order_id)

@app.post("/api/orders/{order_id}/cancel",response_model=Order)
def cancel(order_id: str,uid: str=Depends(user)): return commerce.cancel_order(uid,order_id)

@app.post("/api/chat")
async def chat(body: AgentRequest,uid: str=Depends(user),credentials: HTTPAuthorizationCredentials=Depends(bearer)):
    events = [event async for event in run_agent(uid, credentials.credentials, body.message)]
    final = next((event for event in reversed(events) if event["type"] == "final"),None)
    return {"reply": final["reply"] if final else "No response", "events": events,
            "cart": final.get("cart") if final else None,
            "usage": final.get("usage") if final else None}

@app.post("/api/chat/stream")
async def chat_stream(body: AgentRequest,uid: str=Depends(user),credentials: HTTPAuthorizationCredentials=Depends(bearer)):
    import json
    async def events():
        async for event in run_agent(uid, credentials.credentials, body.message):
            yield "data: " + json.dumps(event,ensure_ascii=False) + "\n\n"
    return StreamingResponse(events(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.post("/api/voice/transcribe")
async def transcribe(request: Request, language: str="en", uid: str=Depends(user)):
    mime=request.headers.get("content-type","").split(";")[0].lower()
    if mime not in {"audio/webm","audio/mp4","audio/ogg","audio/wav"} or language not in {"en","hi"}:
        raise HTTPException(400,"Unsupported recording format or language.")
    key=os.getenv("GROQ_API_KEY","").strip()
    if not key:
        raise HTTPException(503,"Groq voice needs a server API key.")
    clip=bytearray()
    async for chunk in request.stream():
        if len(clip)+len(chunk)>2_000_000:
            raise HTTPException(413,"Recording too large. Try a shorter request.")
        clip.extend(chunk)
    if not clip:
        raise HTTPException(400,"Empty recording. Please try again.")
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            response=await client.post("https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization":"Bearer "+key},
                files={"file":("speech."+mime.split("/")[1],bytes(clip),mime)},
                data={"model":"whisper-large-v3-turbo","language":language})
        if response.status_code==429:
            raise HTTPException(429,"Groq voice limit reached. Try again later or type.")
        response.raise_for_status()
        return {"text":response.json()["text"].strip()[:2000]}
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        raise HTTPException(502,"Groq couldn't transcribe this clip. Retry or type.") from None

# Keep /mcp exactly at the URL tested by the contest. Routes above take precedence.
app.mount("/",mcp_app)
