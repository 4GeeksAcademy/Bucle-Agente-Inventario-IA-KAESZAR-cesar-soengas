import csv
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field


CSV_PATH = Path(__file__).resolve().parent.parent / "products.csv"
CSV_FIELDS = ["product_id", "name", "quantity", "unit", "location", "low_stock_threshold"]

app = FastAPI(title="API de Inventario")


class ProductCreate(BaseModel):
    name: str = Field(min_length=1)
    quantity: float = Field(ge=0)
    unit: str = Field(min_length=1)
    location: str = Field(default="general", min_length=1)
    low_stock_threshold: float = Field(default=5, ge=0)


class ProductUpdate(BaseModel):
    quantity: float = Field(ge=0)


class Product(BaseModel):
    product_id: str
    name: str
    quantity: float
    unit: str
    location: str
    low_stock_threshold: float


def read_products() -> list[Product]:
    """Load inventory records from the CSV file, if it exists."""
    if not CSV_PATH.exists():
        return []

    with CSV_PATH.open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        return [
            Product(
                product_id=row["product_id"],
                name=row["name"],
                quantity=float(row["quantity"]),
                unit=row["unit"],
                location=row["location"],
                low_stock_threshold=float(row["low_stock_threshold"]),
            )
            for row in reader
        ]


def write_products(products: list[Product]) -> None:
    """Persist the complete inventory to the CSV file."""
    with CSV_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for product in products:
            writer.writerow(product.model_dump())


@app.get("/inventory", response_model=list[Product])
def list_inventory() -> list[Product]:
    """Return all products in the inventory."""
    return read_products()


@app.post("/inventory", response_model=Product, status_code=status.HTTP_201_CREATED)
def add_product(product_data: ProductCreate) -> Product:
    """Add a product to the inventory."""
    products = read_products()
    product = Product(product_id=str(uuid4()), **product_data.model_dump())
    products.append(product)
    write_products(products)
    return product


@app.patch("/inventory/{product_id}", response_model=Product)
def update_stock(product_id: str, product_data: ProductUpdate) -> Product:
    """Set the stock quantity of an existing product."""
    products = read_products()

    for index, product in enumerate(products):
        if product.product_id == product_id:
            updated_product = product.model_copy(update={"quantity": product_data.quantity})
            products[index] = updated_product
            write_products(products)
            return updated_product

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado")


@app.get("/inventory/alerts", response_model=list[Product])
def list_low_stock_alerts() -> list[Product]:
    """Return products at or below their low-stock threshold."""
    return [
        product
        for product in read_products()
        if product.quantity <= product.low_stock_threshold
    ]
