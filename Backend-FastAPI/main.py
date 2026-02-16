from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
import requests, re, os , json
import google.generativeai as genai

from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler
import spacy
from word2number import w2n

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-2.5-flash")       

NEWS_API_KEY = os.getenv("NEWS_API_KEY")
NODE_API_URL = os.getenv("NODE_API_URL")

scheduler = BackgroundScheduler()


nlp = spacy.load("en_core_web_sm")


DISASTER_KEYWORDS = [
    "accident", "crash", "collision", "explosion",
    "earthquake", "blast", "collapse", "fire" , "landslide"
]

INJURY_KEYWORDS = ["injured", "hurt", "wounded", "hospitalized"]

sent_alerts_cache = set()


def convert_word_numbers(text):
    words = text.split()
    for word in words:
        try:
            num = w2n.word_to_num(word)
            text = text.replace(word, str(num))
        except:
            continue
    return text


# ---------------------------------------------------------
# 2️⃣ Extract Injury Count (Sentence Level)
# ---------------------------------------------------------
def extract_injury_count(text: str):
    if not text:
        return 0, 0.0

    text = convert_word_numbers(text.lower())
    doc = nlp(text)

    max_injuries = 0
    confidence = 0.0

    for sent in doc.sents:
        if any(keyword in sent.text for keyword in INJURY_KEYWORDS):

            # regex first
            match = re.search(r"(\d+)\s+(people\s+)?(were\s+)?(injured|hurt|wounded|hospitalized)", sent.text)
            if match:
                count = int(match.group(1))
                if count > max_injuries:
                    max_injuries = count
                    confidence = 0.85

            # dependency parsing backup
            for token in sent:
                if token.text in INJURY_KEYWORDS:
                    for child in token.children:
                        if child.like_num:
                            max_injuries = int(child.text)
                            confidence = 0.75

    return max_injuries, confidence

def ai_extract_disaster_info(text: str):
    """
    Uses Gemini AI to extract structured disaster information.
    """

    if not text or len(text) < 40:
        return None

    prompt = f"""
    Extract disaster information from the news text.

    Return ONLY valid JSON.

    {{
      "incident_type": "",
      "location": "",
      "injured_count": 0,
      "severity": "low"
    }}

    NEWS:
    {text}
    """

    try:
        response = model.generate_content(prompt)
        print("Raw Gemini response:", response.text)

        raw = response.text.strip()

        # find JSON inside response
        start = raw.find("{")
        end = raw.rfind("}") + 1

        if start == -1 or end == -1:
            print("⚠ Gemini returned non-JSON:", raw)
            return None

        json_text = raw[start:end]
        

        return json.loads(json_text)

    except Exception as e:
        print("❌ Gemini extraction failed:", e)
        return None



# ---------------------------------------------------------
# 3️⃣ Extract Location using NER
# ---------------------------------------------------------
def extract_location(text: str):
    doc = nlp(text)
    locations = []

    for ent in doc.ents:
        if ent.label_ in ["GPE", "LOC", "FAC"]:
            locations.append(ent.text)

    if locations:
        return locations[0], 0.9

    return "Unknown", 0.0


# ---------------------------------------------------------
# 4️⃣ Prevent Duplicate Alerts
# ---------------------------------------------------------
def is_duplicate(title: str):
    key = title.lower().strip()
    if key in sent_alerts_cache:
        return True
    sent_alerts_cache.add(key)
    return False

def fetch_gnews():

    print("🌍 Fetching from GNews...")

    url = "https://gnews.io/api/v4/search"



    params = {

        "q": "accident OR explosion OR earthquake OR fire",

        "lang": "en",

        "max": 5,

        "apikey": os.getenv("GNEWS_API_KEY"),

    }



    try:

        res = requests.get(url, params=params, timeout=10)

        data = res.json()

        return data.get("articles", [])

    except Exception as e:

        print("❌ GNews error:", e)

        return []

def remove_duplicates(articles):

    seen = set()

    unique = []



    for a in articles:

        title = a.get("title", "").lower()

        if title and title not in seen:

            seen.add(title)

            unique.append(a)



    return unique

# ---------------------------------------------------------
# 5️⃣ Main News Processing
# ---------------------------------------------------------
def process_news():
    print("📰 Fetching latest disaster news...")
    articles = []

    try:
        res = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": "accident OR crash OR explosion OR disaster OR earthquake OR fire",
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": 5,
                "apiKey": NEWS_API_KEY,
            },
            timeout=10,
        )
        articles += res.json().get("articles", [])
    except Exception as e:
        print("❌ NewsAPI error:", e)
    
    articles += fetch_gnews()
    # print(articles)
    articles = remove_duplicates(articles)

    print(f"✅ Total combined articles: {len(articles)}")

        

    for article in articles:
            title = article.get("title", "")
            desc = article.get("description", "")
            content = article.get("content", "")

            print(f"\n🔍 Processing article:", title)

            full_text = f"{title}. {desc}. {content}"

            if is_duplicate(title):
                continue

            # 🔥 Filter non-disaster content early
            if not any(word in full_text.lower() for word in DISASTER_KEYWORDS):
                print("⚠ No disaster keywords found, skipping article.")
                continue

            # injury_count, injury_conf = extract_injury_count(full_text)
            # location, loc_conf = extract_location(full_text)

            ai_data = ai_extract_disaster_info(full_text)
            print("✅ AI Extraction:", ai_data)

            if not ai_data:
                print("⚠ AI extraction returned None for article:", title)
                injury_count, injury_conf = extract_injury_count(full_text)
                location, loc_conf = extract_location(full_text)
                incident_type = "incident"
                severity = "unknown"

            else:

                injury_count = ai_data.get("injured_count", 0)
                location = ai_data.get("location", "Unknown")
                incident_type = ai_data.get("incident_type", "incident")
                severity = ai_data.get("severity", "low")

            

            final_confidence = 0.9
            print(f"📰 {title}")
            print(f"📍 Location: {location}")
            print(f"🏥 Injured: {injury_count}")
            print(f"🎯 Confidence: {final_confidence}")

            if injury_count >= 10:
                alert = {
                    "title": title,
                    "incidentType": incident_type,
                    "city": location,
                    "patientsAffected": injury_count,
                    "severity": severity,
                    "bloodNeeded": ["O+", "A+", "B+"],
                }

                try:
                    response = requests.post(NODE_API_URL, json=alert, timeout=5)
                    print("✅ Alert sent:", response.status_code)
                except Exception as e:
                    print("❌ Node error:", e)

    # except Exception as err:
    #     print("❌ Error:", err)


# ---------------------------------------------------------
# 6️⃣ API Endpoints
# ---------------------------------------------------------
@app.get("/api/alerts/trigger")
def trigger_alert(background_tasks: BackgroundTasks):
    background_tasks.add_task(process_news)
    return {"success": True, "message": "Background task started."}


@app.on_event("startup")
def start_scheduler():
    scheduler.add_job(process_news, "interval", minutes=10, id="news_job", replace_existing=True)
    scheduler.start()


@app.on_event("shutdown")
def shutdown_event():
    scheduler.shutdown()
    



from pydantic import BaseModel

class TestNews(BaseModel):
    title: str
    description: str
    content: str


@app.post("/api/test-news")
def test_news(data: TestNews):
    full_text = f"{data.title}. {data.description}. {data.content}"

    print("\n🧪 Manual Test Triggered")
    print("TEXT:", full_text)

    ai_data = ai_extract_disaster_info(full_text)

    if ai_data:
        injury_count = ai_data.get("injured_count", 0)
        location = ai_data.get("location", "Unknown")
        incident_type = ai_data.get("incident_type", "incident")
        severity = ai_data.get("severity", "low")
    else:
        print("⚠ AI failed → fallback")
        injury_count, _ = extract_injury_count(full_text)
        location, _ = extract_location(full_text)
        incident_type = "incident"
        severity = "unknown"

    result = {
        "incidentType": incident_type,
        "location": location,
        "injured": injury_count,
        "severity": severity
    }

    print("✅ RESULT:", result)

    return result

