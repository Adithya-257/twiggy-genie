from typing import Literal
from pydantic import BaseModel, Field, field_validator

City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}
ALIASES = {"peanuts": "peanut", "nuts": "tree_nut", "tree nuts": "tree_nut",
           "tree_nuts": "tree_nut", "milk": "dairy", "eggs": "egg", "soya": "soy"}
CENTRES = {"Bengaluru": (12.9716, 77.5946), "Mumbai": (19.0760, 72.8777),
           "Delhi": (28.6139, 77.2090), "Hyderabad": (17.3850, 78.4867),
           "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567)}

def normalize_allergens(values: list[str]) -> list[str]:
    normalized = [ALIASES.get(v.strip().lower(), v.strip().lower()) for v in values]
    if set(normalized) - ALLERGENS:
        raise ValueError("Unknown allergen; choose from " + ", ".join(sorted(ALLERGENS)))
    return sorted(set(normalized))

class Profile(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: City
    budget: int = Field(default=500, gt=0, le=100000)
    address: str = Field(default="", max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("allergens")
    @classmethod
    def allergens_valid(cls, values):
        return normalize_allergens(values)

class Signup(Profile):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=256)

class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)

class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int

class Restaurant(BaseModel):
    id: str
    name: str
    city: City
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int
    distance_km: float
    matches: list[Dish] = Field(default_factory=list)

class CartItem(Dish):
    quantity: int
    restaurant_name: str
    subtotal: int

class Cart(BaseModel):
    items: list[CartItem]
    total: int
    eta_minutes: int
    budget: int
    revision: int

class Preview(BaseModel):
    confirmation_id: str
    expires_at: float
    cart: Cart
    requires_extra_confirmation: bool
    message: str

class Order(BaseModel):
    order_id: str
    status: str
    items: list[CartItem]
    total: int
    eta_minutes: int
    created_at: float
    address: str

class SearchResult(BaseModel):
    restaurants: list[Restaurant]
    count: int

class MenuResult(BaseModel):
    restaurant: Restaurant
    dishes: list[Dish]

class SearchFilters(BaseModel):
    query: str = ""
    cuisine: str | None = None
    city: City | None = None
    veg: bool | None = None
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list)
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float = Field(default=0, ge=0, le=5)
    max_eta: int | None = Field(default=None, gt=0)
    min_spice: int | None = Field(default=None, ge=1, le=5)
    max_spice: int | None = Field(default=None, ge=1, le=5)
    limit: int = Field(default=10, ge=1, le=20)
    quantity: int = Field(default=1, ge=1, le=50)

    @field_validator("allergens")
    @classmethod
    def allergens_valid(cls, values):
        return normalize_allergens(values)

class CartChange(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    mode: Literal["add", "set"] = "add"
    max_total: int | None = Field(default=None, gt=0)
    max_eta: int | None = Field(default=None, gt=0)
    exclude_allergens: list[str] = Field(default_factory=list)
    diet: Diet | None = None

    @field_validator("exclude_allergens")
    @classmethod
    def allergens_valid(cls, values):
        return normalize_allergens(values)

class PlaceRequest(BaseModel):
    confirmation_id: str
    confirm_high_total: bool = False
