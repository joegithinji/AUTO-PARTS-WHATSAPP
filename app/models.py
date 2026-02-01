from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class Part(BaseModel):
    id: str
    name: str
    part_number: str
    brand_name: str
    price: float
    stock_quantity: int
    description: Optional[str] = None
    category: Optional[str] = None

class IdentificationResponse(BaseModel):
    success: bool
    query: str
    parts: List[Part]
    confidence: float
    error: Optional[str] = None

class ChatMessage(BaseModel):
    type: str  # 'user', 'ai', 'system'
    content: str
    timestamp: str
    image: Optional[str] = None

class OrderResponse(BaseModel):
    success: bool
    order_number: Optional[str] = None
    order_id: Optional[str] = None
    error: Optional[str] = None