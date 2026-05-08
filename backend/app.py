from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from rag.engine import get_index
from rag.session import get_or_create_chat_engine, clear_session
import os
import logging

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

app = Flask(__name__)
logger = logging.getLogger(__name__)
CORS(app)

logger.info("Starting RAG index initialization...")
try:
    index = get_index()
    logger.info("RAG index ready. Server starting...")
except Exception as e:
    logger.error(f"Failed to initialize RAG index: {e}")
    raise


@app.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.post("/chat")
def chat():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid JSON payload"}), 400

    question = data.get("question", "").strip()
    session_id = data.get("session_id", "").strip()

    if not question:
        return jsonify({"error": "Question is required"}), 400
    if not session_id:
        return jsonify({"error": "session_id is required"}), 400
    if len(question) > 500:
        return jsonify({"error": "Question is too long (max 500 characters)"}), 400

    try:
        logger.info(f"[{session_id}] Query: {question}")
        chat_engine = get_or_create_chat_engine(session_id, index)
        response = chat_engine.chat(question)
        return jsonify({"answer": str(response)}), 200
    except Exception as e:
        logger.error(f"[{session_id}] Error: {e}")
        return jsonify({"error": "Failed to process the query"}), 500


@app.post("/clear")
def clear():
    data = request.get_json()
    session_id = (data.get("session_id", "").strip()) if data else ""
    if not session_id:
        return jsonify({"error": "session_id is required"}), 400
    clear_session(session_id)
    return jsonify({"status": "cleared"}), 200


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.getenv("PORT", 5005)))