import os
import psycopg

from dotenv import load_dotenv
from psycopg.rows import dict_row
from contextlib import contextmanager
import hashlib
import hmac
import secrets
import time
import uuid

from psycopg.types.json import Jsonb
from psycopg.errors import UniqueViolation
from .models import Profile

# Load environment variables
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


# Custom application error
class CommerceError(Exception):

    def __init__(
        self,
        message: str,
        status=400,
        code="invalid_request"
    ):
        super().__init__(message)

        self.status = status
        self.code = code


# PostgreSQL connection
def connect():

    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is missing from .env"
        )

    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row
    )


# Database transaction
@contextmanager
def tx(write=False, uid=None):

    with connect() as conn:

        with conn.transaction():

            # Lock the user's record during writes
            if write and uid:

                conn.execute(
                    "SELECT id FROM users "
                    "WHERE id = %s FOR UPDATE",
                    (uid,)
                )

            yield conn
            # Account recovery codes

        conn.execute("""
            CREATE TABLE IF NOT EXISTS recovery_codes (

                user_id TEXT PRIMARY KEY
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                code_hash TEXT NOT NULL UNIQUE,

                created DOUBLE PRECISION NOT NULL,

                expires DOUBLE PRECISION NOT NULL

            )
        """)

        # Password recovery rate limiting

        conn.execute("""
            CREATE TABLE IF NOT EXISTS recovery_attempts (

                bucket_key TEXT PRIMARY KEY,

                attempts INTEGER NOT NULL DEFAULT 1,

                expires DOUBLE PRECISION NOT NULL

            )
        """)

# Initialize PostgreSQL database
def init():

    with tx(write=True) as conn:

        # Users table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE,
                password TEXT,
                name TEXT NOT NULL,
                profile JSONB NOT NULL,
                cart_version INTEGER DEFAULT 0
            )
        """)

        # Authentication tokens table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tokens (
                hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                expires DOUBLE PRECISION NOT NULL
            )
        """)

        # Shopping cart table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cart (
                user_id TEXT NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                dish_id TEXT NOT NULL,
                quantity INTEGER NOT NULL
                    CHECK(quantity > 0),
                PRIMARY KEY(user_id, dish_id)
            )
        """)

        # Order confirmations table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS confirmations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                version INTEGER NOT NULL,
                cart_digest TEXT NOT NULL,
                expires DOUBLE PRECISION NOT NULL,
                used BOOLEAN DEFAULT FALSE
            )
        """)

        # Orders table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                snapshot JSONB NOT NULL,
                created DOUBLE PRECISION NOT NULL,
                cancelled BOOLEAN DEFAULT FALSE
            )
        """)

        # Conversation memory table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_state (
                user_id TEXT PRIMARY KEY
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                state JSONB NOT NULL
            )
        """)
                # User favourites table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS favorites (
                user_id TEXT NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                dish_id TEXT NOT NULL,

                created_at TIMESTAMPTZ
                    NOT NULL DEFAULT NOW(),

                PRIMARY KEY(user_id, dish_id)
            )
        """)

        # Index for faster order history queries
        conn.execute("""
            CREATE INDEX IF NOT EXISTS orders_user
            ON orders(user_id, created)
        """)
# Hash user password securely
def hash_password(password, salt=None):

    salt = salt or secrets.token_bytes(16)

    hashed = hashlib.scrypt(
        password=password.encode(),
        salt=salt,
        n=2**17,
        r=8,
        p=1,
        maxmem=256 * 1024 * 1024
    )

    return f"{salt.hex()}:{hashed.hex()}"


# Verify password during login
def verify_password(password, stored_password):

    if not stored_password:
        return False

    salt_hex, _ = stored_password.split(":", 1)

    calculated = hash_password(
        password,
        bytes.fromhex(salt_hex)
    )

    return hmac.compare_digest(
        calculated,
        stored_password
    )


# Generate an authentication token
def issue_token(conn, user_id):

    token = secrets.token_urlsafe(40)

    token_hash = hashlib.sha256(
        token.encode()
    ).hexdigest()

    expiry = time.time() + (7 * 24 * 60 * 60)

    conn.execute(
        """
        INSERT INTO tokens (hash, user_id, expires)
        VALUES (%s, %s, %s)
        """,
        (token_hash, user_id, expiry)
    )

    return token


# Identify user from bearer token
def token_user(token):

    token_hash = hashlib.sha256(
        token.encode()
    ).hexdigest()

    with tx() as conn:

        row = conn.execute(
            """
            SELECT user_id
            FROM tokens
            WHERE hash = %s AND expires > %s
            """,
            (token_hash, time.time())
        ).fetchone()

        return row["user_id"] if row else None

#Define default city coordinates
CITIES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567)
}
#Normalize allergens
ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "milk": "dairy",
    "lactose": "dairy",
    "wheat": "gluten",
    "eggs": "egg",
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "soya": "soy"
}
#Normalize customer profiles

def normalize_allergens(values):

    result = set()

    for value in values:

        value = str(value).strip().lower()

        if not value:
            continue

        if value in ("nut", "nuts"):
            result.update(["peanut", "tree_nut"])

        else:
            result.add(
                ALLERGEN_ALIASES.get(
                    value,
                    value.replace(" ", "_")
                )
            )

    return sorted(result)

def normalize_profile(profile):

    # Only keep fields belonging to Profile
    data = Profile.model_validate(
        profile.model_dump()
    ).model_dump()

    data["allergens"] = normalize_allergens(
        data["allergens"]
    )

    if data["lat"] is None or data["lng"] is None:

        data["lat"], data["lng"] = CITIES[
            data["city"]
        ]

    if not data["address"]:

        data["address"] = (
            f"{data['city']} city centre (demo address)"
        )

    return data

#Create new users
def create_user(
    profile,
    email=None,
    password=None,
    name="Demo user"
):

    user_id = uuid.uuid4().hex

    email = email.strip().lower() if email else None

    password_hash = (
        hash_password(password)
        if password else None
    )

    try:

        with tx(write=True) as conn:

            conn.execute(
                """
                INSERT INTO users
                (id, email, password, name, profile)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    email,
                    password_hash,
                    name,
                    Jsonb(normalize_profile(profile))
                )
            )

            token = issue_token(conn, user_id)

    except UniqueViolation:

        raise CommerceError(
            "An account with this email already exists",
            409,
            "email_exists"
        )

    return {
        "token": token,
        "user_id": user_id
    }

#. Implement user login
def login(email, password):

    with tx(write=True) as conn:

        row = conn.execute(
            """
            SELECT id, password
            FROM users
            WHERE email = %s
            FOR UPDATE
            """,
            (email.strip().lower(),)
        ).fetchone()

        if not row or not verify_password(
            password,
            row["password"]
        ):

            raise CommerceError(
                "Invalid email or password",
                401,
                "invalid_credentials"
            )

        token = issue_token(conn, row["id"])

        return {
            "token": token,
            "user_id": row["id"]
        }

#Retrieve user profiles

def user(conn, uid):

    row = conn.execute(
        """
        SELECT * FROM users
        WHERE id = %s
        """,
        (uid,)
    ).fetchone()

    if not row:

        raise CommerceError(
            "Unauthorized",
            401
        )

    return row, row["profile"]


def get_profile(uid):

    with tx() as conn:

        row, profile = user(conn, uid)

        return {
            **profile,
            "name": row["name"],
            "email": row["email"]
        }

# Invalidate old order confirmations
def invalidate(conn, uid):

    conn.execute(
        """
        UPDATE users
        SET cart_version = cart_version + 1
        WHERE id = %s
        """,
        (uid,)
    )

    conn.execute(
        "DELETE FROM confirmations WHERE user_id = %s",
        (uid,)
    )


# Update customer preferences
def update_profile(uid, profile):

    with tx(write=True, uid=uid) as conn:

        conn.execute(
            """
            UPDATE users
            SET profile = %s
            WHERE id = %s
            """,
            (Jsonb(normalize_profile(profile)), uid)
        )

        # Clear potentially unsafe old cart items
        conn.execute(
            "DELETE FROM cart WHERE user_id = %s",
            (uid,)
        )

        # Invalidate previous confirmations
        invalidate(conn, uid)

        # Clear outdated conversation state
        conn.execute(
            "DELETE FROM chat_state WHERE user_id = %s",
            (uid,)
        )

    return get_profile(uid)

# Retrieve conversation state
def chat_get(uid):

    with tx() as conn:

        row = conn.execute(
            """
            SELECT state
            FROM chat_state
            WHERE user_id = %s
            """,
            (uid,)
        ).fetchone()

        return row["state"] if row else {}


# Save conversation state
def chat_put(uid, state):

    with tx(
        write=True,
        uid=uid
    ) as conn:

        conn.execute(
            """
            INSERT INTO chat_state (user_id, state)
            VALUES (%s, %s)

            ON CONFLICT (user_id)
            DO UPDATE SET state = EXCLUDED.state
            """,
            (uid, Jsonb(state))
        )