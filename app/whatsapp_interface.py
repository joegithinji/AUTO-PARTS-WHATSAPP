from fastapi import APIRouter, Request, File, UploadFile, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import os
import uuid
from datetime import datetime
from typing import Optional
import google.generativeai as genai
from dotenv import load_dotenv
import PIL.Image
import tempfile
from .database import db
from .models import Part, ChatMessage

load_dotenv()

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

# Configure Gemini AI
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_API_KEY)

# In-memory session storage (replace with Redis in production)
sessions = {}

def get_session(session_id: str):
    """Get or create session"""
    if session_id not in sessions:
        sessions[session_id] = {
            'chat_messages': [],
            'user_phone': f'+2547{uuid.uuid4().hex[:8]}',
            'user_name': f'Customer {uuid.uuid4().hex[:4]}',
            'awaiting_selection': False,
            'awaiting_checkout_decision': False,
            'identified_parts': [],
            'selected_part': None,
            'last_error': None
        }
        
        # Welcome messages
        sessions[session_id]['chat_messages'].extend([
            {
                'type': 'system',
                'content': f'Chat started with {sessions[session_id]["user_phone"]}',
                'timestamp': datetime.now().strftime('%H:%M:%S')
            },
            {
                'type': 'ai',
                'content': """<i class='fas fa-car mr-1'></i> <strong>Welcome to 888 Auto Spares!</strong>

I'm your AI Parts Assistant. I can:

<i class='fas fa-camera mr-2'></i> Identify parts from photos
<i class='fas fa-tag mr-2'></i> Check prices & availability
<i class='fas fa-shopping-cart mr-2'></i> Help you place orders

<strong>To start, send me a clear photo of the spare part you need.</strong>""",
                'timestamp': datetime.now().strftime('%H:%M:%S')
            }
        ])
    
    return sessions[session_id]

def analyze_image_with_gemini(image_path: str) -> Optional[str]:
    """Analyze spare part image with Gemini AI"""
    try:
        model = genai.GenerativeModel('gemini-2.0-flash-exp')
        img = PIL.Image.open(image_path)
        
        prompt = """Analyze this automotive spare part image and provide:
        1. Part name (be specific)
        2. Likely vehicle makes/models it fits
        3. Key identifying features
        4. Possible part numbers or codes visible
        5. Material and approximate dimensions if visible
        
        Focus on automotive terminology and be precise."""
        
        response = model.generate_content([prompt, img])
        return response.text
    except Exception as e:
        print(f"Gemini API error: {e}")
        return None

def search_parts_by_description(description: str):
    """Search database for matching parts"""
    try:
        keywords = extract_keywords(description)
        search_term = ' '.join(keywords)
        
        query = """
            SELECT 
                p.id,
                p.name,
                p.part_number,
                p.brand_name,
                p.price,
                p.stock_quantity,
                p.description,
                c.name as category
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.id
            WHERE p.is_active = 1 
                AND p.stock_quantity > 0
                AND (
                    p.name LIKE %s
                    OR p.part_number LIKE %s
                    OR p.brand_name LIKE %s
                    OR p.description LIKE %s
                )
            ORDER BY p.stock_quantity DESC
            LIMIT 10
        """
        
        like_term = f"%{search_term}%"
        parts = db.fetch_all(query, (like_term, like_term, like_term, like_term))
        
        return {'success': len(parts) > 0, 'parts': parts, 'error': None if parts else 'No matching parts found'}
    except Exception as e:
        return {'success': False, 'parts': [], 'error': str(e)}

def extract_keywords(description: str):
    """Extract automotive keywords"""
    import re
    
    automotive_keywords = [
        'brake', 'rotor', 'pad', 'filter', 'oil', 'air', 'fuel',
        'battery', 'alternator', 'spark plug', 'tire', 'suspension',
        'engine', 'transmission', 'exhaust', 'light', 'sensor', 'belt'
    ]
    
    words = description.lower().split()
    found = [w for w in words if w in automotive_keywords]
    part_numbers = re.findall(r'[A-Z0-9\-]{5,}', description.upper())
    
    return list(set(found + part_numbers))[:10]

def create_order(session, part_data):
    """Create order in database"""
    try:
        order_number = f'ORD-{datetime.now().strftime("%Y%m%d")}-{uuid.uuid4().hex[:6].upper()}'
        order_id = str(uuid.uuid4())
        
        # Insert order
        order_query = """
            INSERT INTO orders (id, order_number, customer_name, customer_phone, total_amount, status, source, created_at)
            VALUES (%s, %s, %s, %s, %s, 'pending', 'whatsapp', NOW())
        """
        db.execute_query(order_query, (
            order_id,
            order_number,
            session['user_name'],
            session['user_phone'],
            part_data['price']
        ))
        
        # Insert order item
        item_query = """
            INSERT INTO order_items (id, order_id, product_id, quantity, unit_price, total_price)
            VALUES (%s, %s, %s, 1, %s, %s)
        """
        db.execute_query(item_query, (
            str(uuid.uuid4()),
            order_id,
            part_data['id'],
            part_data['price'],
            part_data['price']
        ))
        
        # Update stock
        db.execute_query(
            "UPDATE products SET stock_quantity = stock_quantity - 1 WHERE id = %s",
            (part_data['id'],)
        )
        
        return {'success': True, 'order_number': order_number, 'order_id': order_id}
    except Exception as e:
        print(f"Order creation error: {e}")
        return {'success': False, 'error': str(e)}

@router.get("/", response_class=HTMLResponse)
async def whatsapp_interface(request: Request):
    """Main WhatsApp interface"""
    session_id = str(uuid.uuid4())
    session = get_session(session_id)
    
    return templates.TemplateResponse("whatsapp.html", {
        "request": request,
        "session_id": session_id,
        "messages": session['chat_messages'],
        "awaiting_selection": session['awaiting_selection'],
        "awaiting_checkout": session['awaiting_checkout_decision']
    })

@router.post("/send-message")
async def send_message(
    session_id: str = Form(...),
    message: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None)
):
    """Handle incoming messages"""
    session = get_session(session_id)
    
    if image:
        # Handle image upload
        upload_dir = "app/static/uploads"
        os.makedirs(upload_dir, exist_ok=True)
        
        filename = f"part_{uuid.uuid4().hex}.jpg"
        filepath = os.path.join(upload_dir, filename)
        
        with open(filepath, "wb") as f:
            f.write(await image.read())
        
        # Add user message
        session['chat_messages'].append({
            'type': 'user',
            'content': '<i class="fas fa-camera mr-1"></i> Photo sent',
            'image': f"/static/uploads/{filename}",
            'timestamp': datetime.now().strftime('%H:%M:%S')
        })
        
        # Process with AI
        ai_description = analyze_image_with_gemini(filepath)
        
        if ai_description:
            result = search_parts_by_description(ai_description)
            
            if result['success']:
                parts = result['parts']
                response = f"<i class='fas fa-check-circle text-green-500 mr-1'></i> <strong>Part Identified Successfully!</strong>\n\n"
                response += f"I found {len(parts)} matching parts:\n\n"
                
                for i, part in enumerate(parts, 1):
                    response += f"<strong>{i}. {part['name']}</strong>\n"
                    response += f"   <i class='fas fa-hashtag mr-1'></i> Part No: {part['part_number']}\n"
                    response += f"   <i class='fas fa-tag mr-1'></i> Price: KES {part['price']:,.2f}\n"
                    response += f"   <i class='fas fa-boxes mr-1'></i> Stock: {part['stock_quantity']} units\n\n"
                
                response += f"<i class='fas fa-keyboard mr-1'></i> <strong>Reply with the number</strong> (1-{len(parts)}) to select."
                
                session['identified_parts'] = parts
                session['awaiting_selection'] = True
            else:
                response = "<i class='fas fa-times-circle text-red-500 mr-1'></i> No matching parts found. Try another photo or describe the part."
        else:
            response = "<i class='fas fa-times-circle text-red-500 mr-1'></i> Could not analyze image. Please try again."
        
        session['chat_messages'].append({
            'type': 'ai',
            'content': response,
            'timestamp': datetime.now().strftime('%H:%M:%S')
        })
    
    elif message:
        # Handle text message
        session['chat_messages'].append({
            'type': 'user',
            'content': message,
            'timestamp': datetime.now().strftime('%H:%M:%S')
        })
        
        # Process message logic (selection, checkout, etc.)
        response = process_text_message(session, message)
        
        session['chat_messages'].append({
            'type': 'ai',
            'content': response,
            'timestamp': datetime.now().strftime('%H:%M:%S')
        })
    
    return {"success": True, "messages": session['chat_messages']}

def process_text_message(session, message):
    """Process text messages"""
    if session['awaiting_selection'] and message.isdigit():
        selection = int(message)
        parts = session['identified_parts']
        
        if 1 <= selection <= len(parts):
            selected = parts[selection - 1]
            session['selected_part'] = selected
            session['awaiting_selection'] = False
            session['awaiting_checkout_decision'] = True
            
            return f"""<i class='fas fa-check-circle text-green-500 mr-1'></i> <strong>Selection Confirmed!</strong>

<strong>Selected:</strong> {selected['name']}
<i class='fas fa-tag mr-1'></i> Price: KES {selected['price']:,.2f}

Reply:
1️⃣ Checkout
2️⃣ View Details
3️⃣ Search Again"""
        else:
            return f"<i class='fas fa-exclamation-triangle text-yellow-500 mr-1'></i> Invalid selection. Choose 1-{len(parts)}"
    
    elif session['awaiting_checkout_decision']:
        if message == '1':
            result = create_order(session, session['selected_part'])
            if result['success']:
                session['awaiting_checkout_decision'] = False
                return f"""<i class='fas fa-check-circle text-green-500 mr-1'></i> <strong>Order Created!</strong>

Order #: {result['order_number']}
Item: {session['selected_part']['name']}
Price: KES {session['selected_part']['price']:,.2f}

Pay via M-Pesa to 888888888
Use Order # as reference"""
            else:
                return "<i class='fas fa-times-circle text-red-500 mr-1'></i> Order failed. Please try again."
        elif message == '3':
            session['awaiting_checkout_decision'] = False
            session['selected_part'] = None
            return "<i class='fas fa-search mr-1'></i> Send a new photo to search again."
    
    return "<i class='fas fa-camera mr-1'></i> Send a photo of the spare part you need!"