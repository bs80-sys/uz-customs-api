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
    try:
        tnved_code = ""
        official_name = "Прочий товар"
        
        if code:
            tnved_code = code.strip().replace(" ", "")
            official_name = f"Товар по коду ТН ВЭД {tnved_code}"
        elif description:
            prompt = f'Проанализируй товар "{description}" и подбери для него точный 10-значный код ТН ВЭД Узбекистана. Верни ответ строго в формате JSON без markdown: {{"code": "10-значный цифровой код", "official_name": "наименование позиции"}}'
            url = f"https://googleapis.com{GEMINI_API_KEY}"
            ai_response = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=10)
            ai_text = ai_response.json()['candidates']['content']['parts']['text']
            goods_data = requests.utils.json.loads(ai_text)
            tnved_code = goods_data.get("code", "").strip().replace(" ", "")
            official_name = goods_data.get("official_name", "Определено ИИ")

        customs_url = f"https://customs.uz{tnved_code}"
        customs_response = requests.get(customs_url, timeout=5)
        
        duty = 10.0
        excise = 0.0
        
        if customs_response.status_code == 200:
            customs_data = customs_response.json()
            duty = float(customs_data.get("import_duty", 10.0))
            excise = float(customs_data.get("excise_duty", 0.0))
            
        cbu_response = requests.get("https://cbu.uz", timeout=5)
        rates = {"UZS": 1.0, "USD": 13700.0, "EUR": 14500.0, "RUB": 150.0, "CNY": 1900.0}
        
        if cbu_response.status_code == 200:
            for item in cbu_response.json():
                if item['Ccy'] in ['USD', 'EUR', 'RUB', 'CNY']:
                    rates[item['Ccy']] = float(item['Rate'])

        return {
            "code": tnved_code,
            "official_name": official_name,
            "duty_percent": duty,
            "excise_percent": excise,
            "rates": rates
        }
        
    except Exception as e:
        return {"code": code or "", "official_name": "Ошибка запроса к ГТК/ИИ", "duty_percent": 10.0, "excise_percent": 0.0, "rates": {"UZS": 1.0, "USD": 13700.0, "EUR": 14500.0, "RUB": 150.0, "CNY": 1900.0}}

if __name__ == "__main__":
    import uvicorn
    import os
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
