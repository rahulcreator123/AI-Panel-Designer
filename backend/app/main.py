from fastapi import FastAPI

app = FastAPI(
    title="AI Panel Designer",
    description="Multi-category electrical panel engineering and drawing system",
    version="0.1.0",
)

@app.get("/")
def home():
    return {
        "application": "AI Panel Designer",
        "status": "running",
        "supported_panels": [
            "EB Metering",
            "LT PCC",
            "MCC",
            "MDB",
            "SMDB",
            "DB",
            "APFC",
            "PLC",
            "VFD",
            "Solar ACDB",
            "Solar DCDB",
            "Custom Industrial Panels",
        ],
    }

@app.get("/health")
def health():
    return {"status": "healthy"}
