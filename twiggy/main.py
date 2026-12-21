from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import Query
from . import commerce
from .models import Diet
from fastapi import FastAPI, Depends, Header
from fastapi.responses import JSONResponse
from .models import CartChange
from . import store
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