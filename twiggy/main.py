from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import Query
from pydantic import SecretStr
from . import commerce
from .models import Diet
from fastapi import FastAPI, Depends, Header
from fastapi.responses import JSONResponse
from .models import CartChange
from . import store
import re
import secrets
import hashlib
import time as recovery_clock

from fastapi import Request, Response
from psycopg.errors import UniqueViolation
from fastapi import Request
from fastapi import HTTPException
from pydantic import BaseModel, Field
from .models import Profile, Signup, Login
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
import asyncio
import json
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

from .agent import run_turn
from .models import PlaceRequest
from .mcp_server import mcp
# Application startup
# Create MCP Streamable HTTP application
mcp_app = mcp.streamable_http_app()

# Manage FastAPI and MCP lifecycle
@asynccontextmanager
async def lifespan(app: FastAPI):

    store.init()

    async with mcp.session_manager.run():

        yield


# Create FastAPI application
app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering platform",
    version="1.0.0",
    lifespan=lifespan
)


# Handle custom commerce errors
@app.exception_handler(store.CommerceError)
async def commerce_error(request, exc):

    return JSONResponse(
        status_code=exc.status,
        content={
            "error": exc.code,
            "detail": str(exc)
        }
    )


# Verify bearer token
security = HTTPBearer(auto_error=False)


def bearer(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(security)
    ]
):

    if credentials is None:

        raise store.CommerceError(
            "Bearer token required",
            401
        )

    token = credentials.credentials

    uid = store.token_user(token)

    if not uid:

        raise store.CommerceError(
            "Invalid or expired token",
            401
        )

    return uid, token

Auth = Annotated[
    tuple[str, str],
    Depends(bearer)
]


# Health check
@app.get("/health")
def health():

    return {
        "status": "ok",
        "service": "Twiggy Genie"
    }


# Mandatory competition test token
@app.post("/api/eval/token")
def eval_token(profile: Profile):

    result = store.create_user(profile)

    return {
        "token": result["token"]
    }


# User signup
@app.post("/api/auth/signup")
def signup(data: Signup):

    return store.create_user(
        data,
        data.email,
        data.password,
        data.name
    )


# User login
@app.post("/api/auth/login")
def login(data: Login):

    return store.login(
        data.email,
        data.password
    )
# =========================================
# CHANGE PASSWORD API
# =========================================

class ChangePasswordRequest(BaseModel):

    current_password: SecretStr
    new_password: SecretStr
    confirm_password: SecretStr


@app.put("/api/auth/change-password")
def change_password(
    data: ChangePasswordRequest,
    auth: Auth
):

    uid = auth[0]

    current_password = data.current_password.get_secret_value()
    new_password = data.new_password.get_secret_value()
    confirm_password = data.confirm_password.get_secret_value()

    if new_password != confirm_password:

        raise HTTPException(
            status_code=400,
            detail="New passwords do not match"
        )

    if not 15 <= len(new_password) <= 200:

        raise HTTPException(
            status_code=400,
            detail="New password must contain 15 to 200 characters"
        )

    if not current_password or len(current_password) > 200:

        raise HTTPException(
            status_code=400,
            detail="Invalid current password"
        )

    with store.tx(write=True, uid=uid) as conn:

        user = conn.execute(
            """
            SELECT email, password
            FROM users
            WHERE id = %s
            """,
            (uid,)
        ).fetchone()

        if not user:

            raise HTTPException(
                status_code=404,
                detail="User not found"
            )

        if not user["email"] or not user["password"]:

            raise HTTPException(
                status_code=403,
                detail="Password changes require a registered account"
            )

        if not store.verify_password(
            current_password,
            user["password"]
        ):

            raise HTTPException(
                status_code=400,
                detail="Current password is incorrect"
            )

        if new_password == current_password:

            raise HTTPException(
                status_code=400,
                detail="New password must be different"
            )

        password_hash = store.hash_password(new_password)

        conn.execute(
            """
            UPDATE users
            SET password = %s
            WHERE id = %s
            """,
            (password_hash, uid)
        )

        # Revoke all existing authentication tokens

        conn.execute(
            """
            DELETE FROM tokens
            WHERE user_id = %s
            """,
            (uid,)
        )
        conn.execute(
    """
    DELETE FROM recovery_codes
    WHERE user_id = %s
    """,
    (uid,)
)

    return {
        "success": True,
        "message": "Password updated successfully. Please sign in again."
    }
# =========================================
# CHANGE EMAIL API
# =========================================

class ChangeEmailRequest(BaseModel):

    new_email: str

    current_password: SecretStr


@app.put("/api/auth/change-email")
def change_email(
    data: ChangeEmailRequest,
    auth: Auth
):

    uid = auth[0]

    new_email = data.new_email.strip().lower()

    current_password = data.current_password.get_secret_value()

    # Basic email format validation

    if (
        len(new_email) > 254
        or not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            new_email
        )
    ):

        raise HTTPException(
            status_code=400,
            detail="Enter a valid email address"
        )

    if not current_password or len(current_password) > 200:

        raise HTTPException(
            status_code=400,
            detail="Invalid current password"
        )

    try:

        with store.tx(write=True, uid=uid) as conn:

            # Retrieve the authenticated user

            user = conn.execute(
                """
                SELECT email, password
                FROM users
                WHERE id = %s
                """,
                (uid,)
            ).fetchone()

            if not user:

                raise HTTPException(
                    status_code=404,
                    detail="User not found"
                )

            if not user["email"] or not user["password"]:

                raise HTTPException(
                    status_code=403,
                    detail="A registered account is required"
                )

            # Verify current password

            if not store.verify_password(
                current_password,
                user["password"]
            ):

                raise HTTPException(
                    status_code=400,
                    detail="Current password is incorrect"
                )

            # Prevent unnecessary changes

            if user["email"].lower() == new_email:

                raise HTTPException(
                    status_code=400,
                    detail="New email is the same as your current email"
                )

            # Check for an existing account

            existing = conn.execute(
                """
                SELECT id
                FROM users
                WHERE LOWER(email) = %s
                AND id <> %s
                """,
                (new_email, uid)
            ).fetchone()

            if existing:

                raise HTTPException(
                    status_code=409,
                    detail="Email address is unavailable"
                )

            # Update email address

            conn.execute(
                """
                UPDATE users
                SET email = %s
                WHERE id = %s
                """,
                (new_email, uid)
            )

            # Revoke existing authentication tokens

            conn.execute(
                """
                DELETE FROM tokens
                WHERE user_id = %s
                """,
                (uid,)
            )
            conn.execute(
    """
    DELETE FROM recovery_codes
    WHERE user_id = %s
    """,
    (uid,)
)

    except UniqueViolation:

        raise HTTPException(
            status_code=409,
            detail="Email address is unavailable"
        ) from None

    return {
        "success": True,
        "email": new_email,
        "message": "Email updated successfully. Please sign in again."
    }

# =========================================
# ACCOUNT PASSWORD RECOVERY
# =========================================

RECOVERY_EXPIRY_DAYS = 180


class RecoveryCodeRequest(BaseModel):

    current_password: SecretStr


class ResetPasswordRequest(BaseModel):

    email: str

    recovery_code: SecretStr

    new_password: SecretStr

    confirm_password: SecretStr


# HASH RECOVERY CODE

def recovery_code_hash(code: str):

    return hashlib.sha256(
        code.encode("utf-8")
    ).hexdigest()


# RATE LIMIT RECOVERY REQUESTS

def limit_recovery_request(
    request: Request,
    identity: str,
    purpose: str
):

    now = int(recovery_clock.time())

    window = now // 900

    expires = (window + 1) * 900

    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    def count_attempt(conn, key):

        bucket = recovery_code_hash(
            key
        )

        result = conn.execute(
            """
            INSERT INTO recovery_attempts
            (bucket_key, attempts, expires)
            VALUES (%s, 1, %s)

            ON CONFLICT (bucket_key)
            DO UPDATE SET
                attempts = LEAST(
                    recovery_attempts.attempts + 1,
                    1000000
                )

            RETURNING attempts
            """,
            (bucket, expires)
        ).fetchone()

        return result["attempts"]

    with store.tx(write=True) as conn:

        conn.execute(
            """
            DELETE FROM recovery_attempts
            WHERE expires < %s
            """,
            (now,)
        )

        ip_attempts = count_attempt(
            conn,

            f"{purpose}:ip:{client_ip}:{window}"
        )

        allowed = ip_attempts <= 30

        if allowed:

            account_attempts = count_attempt(
                conn,

                f"{purpose}:account:{client_ip}:{identity}:{window}"
            )

            allowed = account_attempts <= 5

    if not allowed:

        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Try again later."
        )


# =========================================
# GENERATE RECOVERY CODE
# =========================================

@app.post("/api/auth/recovery-code")
def generate_recovery_code(
    data: RecoveryCodeRequest,
    auth: Auth,
    request: Request,
    response: Response
):

    uid = auth[0]

    limit_recovery_request(
        request,
        uid,
        "generate"
    )

    current_password = (
        data.current_password.get_secret_value()
    )

    if (
        not current_password
        or len(current_password) > 200
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid current password"
        )

    with store.tx(write=True, uid=uid) as conn:

        user = conn.execute(
            """
            SELECT email, password
            FROM users
            WHERE id = %s
            """,
            (uid,)
        ).fetchone()

        if (
            not user
            or not user["email"]
            or not user["password"]
        ):

            raise HTTPException(
                status_code=403,
                detail="Registered account required"
            )

        if not store.verify_password(
            current_password,
            user["password"]
        ):

            raise HTTPException(
                status_code=400,
                detail="Current password is incorrect"
            )

        # Generate a cryptographically random code

        code = secrets.token_urlsafe(32)

        code_hash = recovery_code_hash(code)

        created = recovery_clock.time()

        expires = (
            created
            + RECOVERY_EXPIRY_DAYS * 86400
        )

        conn.execute(
            """
            INSERT INTO recovery_codes
            (user_id, code_hash, created, expires)

            VALUES (%s, %s, %s, %s)

            ON CONFLICT (user_id)
            DO UPDATE SET
                code_hash = EXCLUDED.code_hash,
                created = EXCLUDED.created,
                expires = EXCLUDED.expires
            """,
            (
                uid,
                code_hash,
                created,
                expires
            )
        )

    response.headers["Cache-Control"] = "no-store"

    return {

        "success": True,

        "recovery_code": code,

        "expires_at": expires,

        "message": (
            "Save this recovery code privately. "
            "It can only be used once."
        )

    }


# =========================================
# RESET FORGOTTEN PASSWORD
# =========================================

@app.post("/api/auth/reset-password")
def reset_password(
    data: ResetPasswordRequest,
    request: Request
):

    email = data.email.strip().lower()

    limit_recovery_request(
        request,
        email[:254],
        "reset"
    )

    code = (
        data.recovery_code
        .get_secret_value()
        .strip()
    )

    new_password = (
        data.new_password
        .get_secret_value()
    )

    confirm_password = (
        data.confirm_password
        .get_secret_value()
    )

    if new_password != confirm_password:

        raise HTTPException(
            status_code=400,
            detail="New passwords do not match"
        )

    if not 15 <= len(new_password) <= 200:

        raise HTTPException(
            status_code=400,
            detail="Password must contain 15 to 200 characters"
        )

    invalid_recovery = HTTPException(
        status_code=400,
        detail="Invalid or expired recovery code"
    )

    if (
        len(email) > 254
        or not re.fullmatch(
            r"[A-Za-z0-9_-]{43}",
            code
        )
    ):

        raise invalid_recovery

    code_hash = recovery_code_hash(code)

    with store.tx(write=True) as conn:

        # Find the recovery-code owner

        recovery = conn.execute(
            """
            SELECT user_id
            FROM recovery_codes
            WHERE code_hash = %s
            AND expires > %s
            """,
            (
                code_hash,
                recovery_clock.time()
            )
        ).fetchone()

        if not recovery:

            raise invalid_recovery

        uid = recovery["user_id"]

        # Lock the user during password reset

        user = conn.execute(
            """
            SELECT id, email, password
            FROM users
            WHERE id = %s
            FOR UPDATE
            """,
            (uid,)
        ).fetchone()

        if (
            not user
            or not user["email"]
            or user["email"].lower() != email
            or not user["password"]
        ):

            raise invalid_recovery

        # Consume the recovery code

        consumed = conn.execute(
            """
            DELETE FROM recovery_codes
            WHERE user_id = %s
            AND code_hash = %s
            AND expires > %s
            RETURNING user_id
            """,
            (
                uid,
                code_hash,
                recovery_clock.time()
            )
        ).fetchone()

        if not consumed:

            raise invalid_recovery

        # Update password

        password_hash = store.hash_password(
            new_password
        )

        conn.execute(
            """
            UPDATE users
            SET password = %s
            WHERE id = %s
            """,
            (
                password_hash,
                uid
            )
        )

        # Revoke previous login sessions

        conn.execute(
            """
            DELETE FROM tokens
            WHERE user_id = %s
            """,
            (uid,)
        )

    return {

        "success": True,

        "message": (
            "Password reset successfully. "
            "Please sign in with your new password."
        )

    }
# Retrieve authenticated user profile
@app.get("/api/profile")
def profile(auth: Auth):

    return store.get_profile(auth[0])


# Update authenticated user profile
@app.put("/api/profile")
def profile_update(data: Profile, auth: Auth):

    return store.update_profile(
        auth[0],
        data
    )
# =========================================
# USER FAVOURITES API
# =========================================

@app.get("/api/favorites")
def get_favorites(auth: Auth):

    uid = auth[0]

    with store.tx() as conn:

        rows = conn.execute(
            """
            SELECT dish_id
            FROM favorites
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (uid,)
        ).fetchall()

    favorites = []

    for row in rows:

        dish = commerce.DISHES.get(
            row["dish_id"]
        )

        if dish is None:
            continue

        restaurant = commerce.RESTAURANTS.get(
            dish["restaurant_id"],
            {}
        )

        favorites.append({
            "id": dish["id"],
            "name": dish["name"],
            "price": dish["price"],
            "rating": dish["rating"],
            "veg_type": dish["veg_type"],
            "allergens": dish["allergens"],
            "restaurant_name": restaurant.get("name"),
            "city": restaurant.get("city")
        })

    return {
        "favorites": favorites,
        "total": len(favorites)
    }


@app.post("/api/favorites/{dish_id}")
def add_favorite(dish_id: str, auth: Auth):

    uid = auth[0]

    if dish_id not in commerce.DISHES:

        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    with store.tx(write=True, uid=uid) as conn:

        conn.execute(
            """
            INSERT INTO favorites (
                user_id, dish_id
            )
            VALUES (%s, %s)
            ON CONFLICT (user_id, dish_id)
            DO NOTHING
            """,
            (uid, dish_id)
        )

    return {
        "success": True,
        "message": "Dish saved to favourites",
        "dish_id": dish_id
    }


@app.delete("/api/favorites/{dish_id}")
def remove_favorite(dish_id: str, auth: Auth):

    uid = auth[0]

    with store.tx(write=True, uid=uid) as conn:

        conn.execute(
            """
            DELETE FROM favorites
            WHERE user_id = %s
            AND dish_id = %s
            """,
            (uid, dish_id)
        )

    return {
        "success": True,
        "message": "Dish removed from favourites"
    }
# =========================================
# UPDATE USER DISPLAY NAME
# =========================================

class DisplayNameUpdate(BaseModel):

    name: str = Field(
        min_length=1,
        max_length=100
    )


@app.put("/api/profile/name")
def update_display_name(
    data: DisplayNameUpdate,
    auth: Auth
):

    uid = auth[0]

    name = data.name.strip()

    if not name:

        raise HTTPException(
            status_code=400,
            detail="Name cannot be empty"
        )

    with store.tx(write=True, uid=uid) as conn:

        conn.execute(
            """
            UPDATE users
            SET name = %s
            WHERE id = %s
            """,
            (name, uid)
        )

    return {
        "success": True,
        "name": name,
        "message": "Profile name updated"
    }
@app.get("/api/restaurants")
def search_restaurants(
    auth: Auth,
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    diet: Diet | None = None,
    veg_only: bool = False,
    max_price: int | None = Query(None, ge=1),
    min_rating: float | None = Query(None, ge=0, le=5),
    max_eta_minutes: int | None = Query(None, ge=1),
    min_spice: int | None = Query(None, ge=1, le=5),
    max_spice: int | None = Query(None, ge=1, le=5),
    limit: int = Query(20, ge=1, le=50)
):

    return commerce.search(
        auth[0],
        query=query,
        cuisine=cuisine,
        city=city,
        diet=diet,
        veg_only=veg_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice=min_spice,
        max_spice=max_spice,
        limit=limit
    )


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    auth: Auth,
    max_price: int | None = Query(None, ge=1),
    diet: Diet | None = None,
    veg_only: bool = False,
    max_eta_minutes: int | None = Query(None, ge=1)
):

    return commerce.menu(
        auth[0],
        restaurant_id,
        max_price=max_price,
        diet=diet,
        veg_only=veg_only,
        max_eta_minutes=max_eta_minutes
    )

@app.get("/api/cart")
def view_cart(auth: Auth):

    return commerce.view_cart(auth[0])


@app.post("/api/cart")
def add_to_cart(data: CartChange, auth: Auth):

    return commerce.change_cart(
        auth[0],
        **data.model_dump()
    )


@app.delete("/api/cart")
def clear_cart(auth: Auth):

    return commerce.clear_cart(auth[0])

@app.post("/api/orders/preview")
def preview_order(auth: Auth):

    return commerce.preview(auth[0])


@app.post("/api/orders/place")
def place_order(data: PlaceRequest, auth: Auth):

    return commerce.place(
        auth[0],
        **data.model_dump()
    )

@app.get("/api/orders")
def order_history(auth: Auth):

    return commerce.history(auth[0])


@app.get("/api/orders/{order_id}")
def track_order(order_id: str, auth: Auth):

    return commerce.track(
        auth[0],
        order_id
    )


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str, auth: Auth):

    return commerce.cancel(
        auth[0],
        order_id
    )

# Chat message validation
class ChatMessage(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=2000
    )


# Prevent simultaneous chat turns for one user
chat_locks = {}


# Format Server-Sent Events
def sse(event):

    return (
        "data: "
        + json.dumps(event, ensure_ascii=False)
        + "\n\n"
    )


# Streaming Genie conversation
@app.post("/api/chat")
async def chat(data: ChatMessage, auth: Auth):

    uid, token = auth

    queue = asyncio.Queue()

    # Receive events from the AI agent
    async def emit(event):

        await queue.put(event)

    # Execute the agent workflow
    async def work():

        try:

            lock = chat_locks.setdefault(
                uid,
                asyncio.Lock()
            )

            async with lock:

                await run_turn(
                    uid,
                    token,
                    data.message,
                    emit
                )

        except asyncio.CancelledError:

            raise

        except Exception as exc:

            print(
                "Genie error:",
                type(exc).__name__
            )

            await emit({
                "type": "answer",
                "action": "error",
                "text": (
                    "I could not complete the request. "
                    "Please check your cart and orders "
                    "before retrying."
                )
            })

            await emit({
                "type": "done",
                "error": True
            })

        finally:

            await queue.put(None)

    # Stream events back to the frontend
    async def stream():

        task = asyncio.create_task(work())

        try:

            while True:

                event = await queue.get()

                if event is None:

                    break

                if event["type"] == "answer":

                    # Stream readable response fragments
                    for word in event["text"].split(" "):

                        yield sse({
                            "type": "delta",
                            "text": word + " "
                        })

                        await asyncio.sleep(0.008)

                yield sse(event)

        finally:

            if not task.done():

                task.cancel()

            await asyncio.gather(
                task,
                return_exceptions=True
            )

    return StreamingResponse(
        stream(),

        media_type="text/event-stream",

        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )
@app.get("/api/orders/{order_id}/events")
async def order_events(
    order_id: str,
    request: Request,
    auth: Auth
):

    uid = auth[0]

    # Verify order ownership before opening the stream
    initial_order = await asyncio.to_thread(
        commerce.track,
        uid,
        order_id
    )

    async def stream():

        previous_status = None
        order = initial_order

        while not await request.is_disconnected():

            if order.status != previous_status:

                previous_status = order.status

                event = {
                    "type": "order_update",
                    "order": order.model_dump(mode="json")
                }

                yield (
                    "data: "
                    + json.dumps(event, ensure_ascii=False)
                    + "\n\n"
                )

            else:

                yield ": heartbeat\n\n"

            if order.status in (
                "DELIVERED", "CANCELLED"
            ):
                break

            await asyncio.sleep(3)

            order = await asyncio.to_thread(
                commerce.track,
                uid,
                order_id
            )

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )
# Genie web frontend

STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static"
)


@app.get("/", include_in_schema=False)
def genie_web():
    return FileResponse(
        str(STATIC_DIR / "index.html")
    )

# Mount MCP server after all FastAPI routes
app.mount("/", mcp_app)