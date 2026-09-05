import json
import requests
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

GEMINI_API_KEY = "AQ.Ab8RN6K2G6rPn8vTrXCO93nFhojwWgKYhGAeeex_XrA6VD1qMw"

@app.get("/api/calculate")
def calculate_goods(description: str = None, code: str = None):
    tnved_code = code.strip().replace(" ", "") if code else "9403000000"
    official_name = f"Товар по коду ТН ВЭД {tnved_code}" if code else "Мебель и прочие товары"
    duty = 15.0 if "мебель" in str(description).lower() or "9403" in tnved_code else 10.0
    excise = 0.0

    try:
        if description and not code:
            prompt = f'Проанализируй товар "{description}" и подбери для него точный 10-значный код ТН ВЭД Узбекистана. Верни ответ строго в формате JSON: {{"code": "10-значный цифровой код", "official_name": "наименование позиции"}}'
            url = f"https://googleapis.com{GEMINI_API_KEY}"
            
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"}
            }
            
            ai_response = requests.post(url, json=payload, timeout=10)
            if ai_response.status_code == 200:
                ai_text = ai_response.json()['candidates']['content']['parts']['text']
                goods_data = json.loads(ai_text.strip())
                tnved_code = goods_data.get("code", tnved_code).strip().replace(" ", "")
                official_name = goods_data.get("official_name", official_name)

        try:
            customs_url = f"https://customs.uz{tnved_code}"
            customs_response = requests.get(customs_url, timeout=4)
            if customs_response.status_code == 200:
                customs_data = customs_response.json()
                duty = float(customs_data.get("import_duty", duty))
                excise = float(customs_data.get("excise_duty", excise))
        except:
            pass

        rates = {"UZS": 1.0, "USD": 13730.0, "EUR": 14520.0, "RUB": 151.0, "CNY": 1910.0}
        try:
            cbu_response = requests.get("https://cbu.uz", timeout=4)
            if cbu_response.status_code == 200:
                for item in cbu_response.json():
                    if item['Ccy'] in ['USD', 'EUR', 'RUB', 'CNY']:
                        rates[item['Ccy']] = float(item['Rate'])
        except:
            pass

        return {
            "code": tnved_code,
            "official_name": official_name,
            "duty_percent": duty,
            "excise_percent": excise,
            "rates": rates
        }

    except Exception as e:
        return {
            "code": tnved_code,
            "official_name": official_name,
            "duty_percent": duty,
            "excise_percent": excise,
            "rates": {"UZS": 1.0, "USD": 13730.0, "EUR": 14520.0, "RUB": 151.0, "CNY": 1910.0}
        }

if __name__ == "__main__":
    import uvicorn
    import os
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
