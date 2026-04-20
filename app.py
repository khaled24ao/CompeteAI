"""CompeteAI - Root application entry point."""
import os
from dotenv import load_dotenv

# Load environment variables FIRST
load_dotenv()

from backend.app import create_app

app = create_app()

if __name__ == "__main__":
    env = os.getenv("FLASK_ENV", "development")
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 5000))
    debug = env == "development"

    app.run(host=host, port=port, debug=debug)
