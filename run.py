import uvicorn
from app.config import env
if __name__ == "__main__":
    uvicorn.run("app.main:app",host="0.0.0.0",port=int(env("PORT","8000")),workers=1)
