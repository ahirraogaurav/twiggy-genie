from typing import Literal
from pydantic import BaseModel, Field
import re
from pydantic import field_validator

# Supported dietary preferences
Diet = Literal[
    "veg",
    "jain",
    "eggetarian",
    "nonveg"
]

# Supported delivery cities
City = Literal[
    "Bengaluru",
    "Mumbai",
    "Delhi",
    "Hyderabad",
    "Chennai",
    "Pune"
]


# User profile
class Profile(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: City = "Pune"
    budget: int = Field(default=500, ge=1, le=100000)
    address: str = Field(default="", max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


# User registration
class Signup(Profile):

    email: str = Field(
        min_length=3,
        max_length=254
    )

    password: str = Field(
        min_length=15,
        max_length=200
    )

    name: str = Field(
        default="Food explorer",
        max_length=100
    )

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):

        value = value.strip().lower()

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            value
        ):

            raise ValueError(
                "Enter a valid email address"
            )

        return value


# User login
class Login(BaseModel):
    email: str
    password: str


# Dish response
class Dish(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    name: str

    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]

    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


# Restaurant response
class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int
    distance_km: float
    eta_minutes: int
    min_price: int
    matching_dishes: list[Dish]


# Restaurant search result
class SearchResult(BaseModel):
    restaurants: list[Restaurant]
    total: int


# Restaurant menu
class MenuResult(BaseModel):
    restaurant_id: str
    restaurant_name: str
    is_open: bool
    dishes: list[Dish]
    total: int

# Individual cart item
class CartItem(BaseModel):
    dish: Dish
    quantity: int
    subtotal: int


# Shopping cart
class Cart(BaseModel):
    items: list[CartItem]
    total: int
    eta_minutes: int
    budget: int
    budget_exceeded: bool
    version: int


# Order preview and confirmation
class Preview(BaseModel):
    confirmation_id: str
    expires_at: float
    cart: Cart
    requires_high_total_confirmation: bool
    requires_budget_confirmation: bool
    message: str


# Customer order
class Order(BaseModel):
    order_id: str
    status: str
    items: list[CartItem]
    total: int
    eta_minutes: int
    address: str
    created_at: float
    timeline: list[str]


# Add, update or remove a cart item
class CartChange(BaseModel):
    dish_id: str

    quantity: int = Field(default=1, ge=0, le=99)

    operation: Literal[
    "add", "set", "remove", "swap"
    ] = "add"

    replace_dish_id: str | None = None

    expected_cart_version: int | None = Field(
        default=None, ge=0
    )

    max_total: int | None = Field(
        default=None, ge=1
    )

    max_eta_minutes: int | None = Field(
        default=None, ge=1
    )

    allow_budget_override: bool = False

    diet: Diet | None = None

    exclude_allergens: list[str] = Field(
        default_factory=list
    )


# Final order request
class PlaceRequest(BaseModel):
    confirmation_id: str
    confirm_high_total: bool = False
    confirm_budget_override: bool = False