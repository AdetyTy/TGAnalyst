from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import json
from typing import Optional, List
from telegram_service import telegram_service
from summarizer import get_response

app = FastAPI()

templates = Jinja2Templates(directory="templates")

# Хранилище сессий в памяти
sessions = {}

class PhoneRequest(BaseModel):
    phone: str

class CodeRequest(BaseModel):
    phone: str
    code: str

class AnalyzeRequest(BaseModel):
    channels: List[str]
    hours: int

@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/send-code")
async def send_code(phone_request: PhoneRequest):
    phone = phone_request.phone
    
    if not phone:
        raise HTTPException(status_code=400, detail="Phone number is required")
    
    try:
        await telegram_service.create_client()
        success = await telegram_service.send_code(phone)
        
        if success:
            sessions[phone] = {"step": "waiting_code"}
            return {"success": True, "message": "Code sent to your Telegram"}
        else:
            raise HTTPException(status_code=500, detail="Failed to send code")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/verify-code")
async def verify_code(code_request: CodeRequest):
    phone = code_request.phone
    code = code_request.code
    
    if phone not in sessions:
        raise HTTPException(status_code=400, detail="No code sent to this number")
    
    try:
        result = await telegram_service.login_with_code(phone, code)
        
        if result["success"]:
            sessions[phone] = {
                "step": "authenticated",
                "session": result["session"]
            }
            return {"success": True, "session": result["session"]}
        else:
            raise HTTPException(status_code=400, detail=result.get("error", "Invalid code"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/channels")
async def get_channels(phone: str):
    if phone not in sessions or sessions[phone].get("step") != "authenticated":
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        session_string = sessions[phone]["session"]
        await telegram_service.create_client(session_string)
        channels = await telegram_service.get_dialogs()
        return {"channels": channels}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/analyze")
async def analyze(analyze_request: AnalyzeRequest, phone: str = None):
    channels = analyze_request.channels
    hours = analyze_request.hours
    
    if not phone or phone not in sessions or sessions[phone].get("step") != "authenticated":
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        session_string = sessions[phone]["session"]
        await telegram_service.create_client(session_string)
        
        all_posts = []
        for channel_id in channels:
            posts = await telegram_service.get_channel_posts(channel_id, limit=100, hours=hours)
            all_posts.extend(posts)
        
        if not all_posts:
            return {"topics": [], "message": "No posts found in the specified period"}
        
        # Подготовка данных для суммаризации
        posts_text = "\n\n".join([f"Post {i+1}:\n{p['text']}\n(Hype Score: {p['hype_score']})" for i, p in enumerate(all_posts)])
        
        system_prompt = """You are a news analyzer. Analyze the provided posts and group them by topics. 
        Return JSON in this exact format:
        {
            "topics": [
                {
                    "name": "Topic Name",
                    "description": "Brief description of the topic",
                    "avg_hype_score": 0.0,
                    "posts": [
                        {"id": 1, "text": "post text", "hype_score": 0.5, "channel": "channel name"}
                    ]
                }
            ]
        }
        Calculate avg_hype_score as the average of all posts' hype_scores in that topic.
        Group posts by similar themes."""
        
        user_prompt = f"Analyze these posts from Telegram channels and group them by topics:\n\n{posts_text}"
        
        result = get_response(system_prompt, user_prompt)
        
        if not result or (isinstance(result, str) and "Ошибка" in result):
            # Fallback: простой группировщик без AI
            topics = [{
                "name": "All Posts",
                "description": "All collected posts",
                "avg_hype_score": sum(p["hype_score"] for p in all_posts) / len(all_posts),
                "posts": all_posts
            }]
            result = {"topics": topics}
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/topic-description")
async def get_topic_description(topic_data: dict):
    topic_name = topic_data.get("name", "")
    posts = topic_data.get("posts", [])
    
    posts_text = "\n\n".join([p.get("text", "")[:200] for p in posts[:5]])
    
    system_prompt = """You are a topic analyzer. Provide a brief description of the topic based on the posts.
    Return JSON in this exact format:
    {
        "description": "Detailed description of the topic (2-3 sentences)"
    }"""
    
    user_prompt = f"Describe this topic based on these posts:\nTopic: {topic_name}\n\nPosts:\n{posts_text}"
    
    result = get_response(system_prompt, user_prompt)
    
    if not result or (isinstance(result, str) and "Ошибка" in result):
        result = {"description": f"Topic: {topic_name}. Contains {len(posts)} posts."}
    
    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
