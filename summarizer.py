from openai import OpenAI
from dotenv import load_dotenv
import os
import json

load_dotenv()

AITUNNEL_TOKEN = os.getenv("AITUNNEL_TOKEN")

client = None
if AITUNNEL_TOKEN:
    client = OpenAI(api_key=AITUNNEL_TOKEN,
                    base_url="https://api.aitunnel.ru/v1/")

def get_response(system_prompt, user_prompt):
    if not client:
        return None
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=1,
            max_tokens=1024,
            top_p=0.9,
            response_format={"type": "json_object"}
        )
        
        json_string = response.choices[0].message.content
        result = json.loads(json_string)
        
        return result
            
    except Exception as e:
        return f"⚠️ Ошибка при обращении к OpenAI API: {e}"