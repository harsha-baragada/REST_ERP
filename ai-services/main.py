from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import httpx
import os
import json

app = FastAPI(title="Restaurant AI Service")
ERPNEXT_URL = os.getenv("ERPNEXT_URL", "https://your-site.frappe.cloud")
ERPNEXT_API_KEY = os.getenv("ERPNEXT_API_KEY")
ERPNEXT_API_SECRET = os.getenv("ERPNEXT_API_SECRET")

class FeedbackRequest(BaseModel):
    feedback_name: str
    review_text: str

class ForecastRequest(BaseModel):
    branch: str
    days_ahead: int = 7

@app.post("/analyze-sentiment")
async def analyze_sentiment(req: FeedbackRequest):
    """Analyze customer feedback using OpenAI."""
    try:
        import openai
        openai_key = os.getenv("OPENAI_API_KEY")
        if not openai_key:
            raise HTTPException(status_code=500, detail="OPENAI_API_KEY environment variable is missing")
            
        client = openai.OpenAI(api_key=openai_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "You are a restaurant feedback analyzer. Return JSON with: sentiment_score (-1 to 1), root_cause (one of: food_quality, service_speed, staff_attitude, cleanliness, pricing, ambiance, other), summary (max 20 words)."
            }, {
                "role": "user",
                "content": req.review_text
            }],
            response_format={"type": "json_object"}
        )
        result_text = response.choices[0].message.content
        result_data = json.loads(result_text)
        
        # Push back to ERPNext
        await push_to_erpnext(f"/api/resource/Customer Feedback/{req.feedback_name}", result_data)
        return result_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/forecast-demand")
async def forecast_demand(req: ForecastRequest):
    """Forecast daily sales per item for next N days."""
    try:
        # Fetch last 90 days sales from ERPNext
        sales_data = await fetch_from_erpnext(
            "/api/method/restaurant_ai.restaurant_ai.api.analytics.get_sales_history",
            {"branch": req.branch, "days": 90}
        )
        
        if not sales_data or "message" not in sales_data or not sales_data["message"]:
            raise HTTPException(status_code=400, detail="Insufficient sales history to forecast demand")

        # Run Prophet forecast
        from prophet import Prophet
        import pandas as pd
        
        df = pd.DataFrame(sales_data["message"])
        df.columns = ["ds", "y"]
        df["ds"] = pd.to_datetime(df["ds"])
        
        model = Prophet(daily_seasonality=True, weekly_seasonality=True)
        model.fit(df)
        
        future = model.make_future_dataframe(periods=req.days_ahead)
        forecast = model.predict(future)
        
        result = forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(req.days_ahead)
        result["ds"] = result["ds"].dt.strftime('%Y-%m-%d')
        return result.to_dict("records")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class SalesForecastRequest(BaseModel):
    history: list  # [{"ds": "2024-01-01", "y": 15000}, ...]
    periods: int = 7
    branch: str = None

class HygieneCheckRequest(BaseModel):
    employee_id: str
    image_base64: str = None  # Future: CV uniform check
    checkin_time: str

@app.post("/forecast/sales")
async def forecast_sales(req: SalesForecastRequest):
    """Prophet-based 7-day sales forecast."""
    try:
        from prophet import Prophet
        import pandas as pd
        
        df = pd.DataFrame(req.history)
        df['ds'] = pd.to_datetime(df['ds'])
        df['y'] = pd.to_numeric(df['y'])
        
        m = Prophet(
            yearly_seasonality=True,
            weekly_seasonality=True,
            daily_seasonality=False,
            changepoint_prior_scale=0.05
        )
        m.fit(df)
        future = m.make_future_dataframe(periods=req.periods)
        forecast = m.predict(future)
        
        result = forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']].tail(req.periods)
        result['ds'] = result['ds'].dt.strftime('%Y-%m-%d')
        return {
            "forecast": result.to_dict(orient="records"),
            "branch": req.branch,
            "periods": req.periods
        }
    except Exception as e:
        return {"error": str(e), "forecast": []}

@app.post("/hygiene/check")
async def check_hygiene(req: HygieneCheckRequest):
    """
    Stub for CV-based hygiene check.
    Future: integrate with Google Vision API to verify uniform.
    Currently returns a rule-based check based on time.
    """
    from datetime import datetime
    try:
        checkin = datetime.fromisoformat(req.checkin_time.replace("Z", "+00:00"))
        hour = checkin.hour
        # Basic rule: flag if checking in outside shift hours
        is_valid_shift = 6 <= hour <= 23
        return {
            "employee_id": req.employee_id,
            "hygiene_passed": is_valid_shift,
            "confidence": 0.85,
            "flags": [] if is_valid_shift else ["Outside shift hours"],
            "note": "CV uniform check: integrate Google Vision API for production"
        }
    except Exception as e:
        return {
            "employee_id": req.employee_id,
            "hygiene_passed": True,
            "confidence": 0.5,
            "flags": [f"Error parsing checkin time: {str(e)}"],
            "note": "Fallback check passed"
        }

@app.post("/recommendations/menu")
async def recommend_menu(data: dict):
    """Return personalized menu recommendations based on customer history."""
    customer = data.get("customer")
    past_orders = data.get("past_orders", [])
    
    if not past_orders:
        return {"recommendations": [], "reason": "No order history"}
    
    # Count item frequencies
    from collections import Counter
    freq = Counter(past_orders)
    top = freq.most_common(3)
    
    return {
        "customer": customer,
        "recommendations": [{"item": k, "times_ordered": v} for k, v in top],
        "upsell_hint": "Customer frequently orders these — suggest add-ons."
    }

async def fetch_from_erpnext(path, params=None):
    async with httpx.AsyncClient() as client:
        r = await client.get(
            f"{ERPNEXT_URL}{path}", 
            params=params,
            headers={"Authorization": f"token {ERPNEXT_API_KEY}:{ERPNEXT_API_SECRET}"}
        )
        r.raise_for_status()
        return r.json()

async def push_to_erpnext(path, data):
    async with httpx.AsyncClient() as client:
        r = await client.put(
            f"{ERPNEXT_URL}{path}", 
            json=data,
            headers={"Authorization": f"token {ERPNEXT_API_KEY}:{ERPNEXT_API_SECRET}"}
        )
        r.raise_for_status()
        return r.json()
