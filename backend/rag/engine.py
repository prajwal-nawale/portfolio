import os
import logging
from dotenv import load_dotenv

from pinecone import Pinecone
from llama_index.core import VectorStoreIndex, StorageContext, Settings, PromptTemplate
from llama_index.embeddings.openai.base import OpenAIEmbedding, OpenAIEmbeddingModelType
from llama_index.llms.openai_like import OpenAILike
from llama_index.vector_stores.pinecone import PineconeVectorStore

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompt for the chat engine (plain string, no {placeholders})
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are Prajwal's resume assistant — a capable representative
who helps people understand what he builds, how he thinks, and what kind of
engineer he is.
"""


# ---------------------------------------------------------------------------
# RAG text_qa_template — used only by the fallback query engine
# This is the PromptTemplate with {context_str} and {query_str} placeholders
# ---------------------------------------------------------------------------
QA_PROMPT = PromptTemplate(
    "Context:\n{context_str}\n\nQuestion:\n{query_str}\n\nAnswer:"
)


def get_index() -> VectorStoreIndex:
    """
    Initialise LLM + embeddings once at startup and return the shared
    VectorStoreIndex. The index holds no conversation state — safe to share
    across all Gunicorn workers.
    """
    try:
        logger.info("Initializing LLM...")
        Settings.llm = OpenAILike(
            model=os.getenv("MODEL1"),
            api_key=os.getenv("OR1"),
            api_base="https://openrouter.ai/api/v1",
            is_chat_model=True
        )

        logger.info("Initializing embedding model...")
        Settings.embed_model = OpenAIEmbedding(
            model_name=os.getenv("EMBEDDING_MODEL"),
            api_key=os.getenv("OR1"),
            api_base=os.getenv("EMBEDDING_API_BASE"),
            model_type=OpenAIEmbeddingModelType.TEXT_EMBED_ADA_002,
            dimensions=1536
        )

        logger.info("Connecting to Pinecone...")
        pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
        pinecone_index = pc.Index(os.getenv("PINECONE_INDEX"))

        vector_store = PineconeVectorStore(pinecone_index=pinecone_index)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)

        logger.info("Loading index from Pinecone...")
        index = VectorStoreIndex.from_vector_store(
            vector_store=vector_store,
            storage_context=storage_context
        )

        logger.info("Index ready.")
        return index

    except Exception as e:
        logger.error(f"Failed to initialize index: {e}")
        raise