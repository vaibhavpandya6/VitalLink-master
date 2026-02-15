from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
import requests, re, os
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


# ---------------------------------------------------------
# 5️⃣ Main News Processing
# ---------------------------------------------------------
def process_news():
    print("📰 Fetching latest disaster news...")

    try:
        res = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": "accident OR crash OR explosion OR disaster OR earthquake OR fire",
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": 10,
                "apiKey": NEWS_API_KEY,
            },
            timeout=10,
        )

        if res.status_code != 200:
            print("❌ NewsAPI error:", res.text)
            return

        articles = res.json().get("articles", [])
        print(f"✅ {len(articles)} articles fetched.")

        for article in articles:
            title = article.get("title", "")
            desc = article.get("description", "")
            content = article.get("content", "")

            full_text = f"{title}. {desc}. {content}"

            if is_duplicate(title):
                continue

            # 🔥 Filter non-disaster content early
            if not any(word in full_text.lower() for word in DISASTER_KEYWORDS):
                continue

            injury_count, injury_conf = extract_injury_count(full_text)
            location, loc_conf = extract_location(full_text)

            final_confidence = round((injury_conf + loc_conf) / 2, 2)

            print(f"📰 {title}")
            print(f"📍 Location: {location}")
            print(f"🏥 Injured: {injury_count}")
            print(f"🎯 Confidence: {final_confidence}")

            if injury_count >= 10 and final_confidence >= 0.6:

                alert = {
                    "title": title,
                    "city": location,
                    "patientsAffected": injury_count,
                    "confidence": final_confidence,
                    "bloodNeeded": ["O+", "A+", "B+"],
                }

                try:
                    response = requests.post(NODE_API_URL, json=alert, timeout=5)
                    print("✅ Alert sent:", response.status_code)
                except Exception as e:
                    print("❌ Node error:", e)

    except Exception as err:
        print("❌ Error:", err)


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