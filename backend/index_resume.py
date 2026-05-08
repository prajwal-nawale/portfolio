import os
import logging
from dotenv import load_dotenv

from pinecone import Pinecone
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.embeddings.openai.base import OpenAIEmbedding, OpenAIEmbeddingModelType
from llama_index.vector_stores.pinecone import PineconeVectorStore
from llama_index.readers.file import PyMuPDFReader
from llama_index.core import SimpleDirectoryReader, Settings

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

def index_resume():
    try:
        logger.info("Initializing embedding model...")
        Settings.embed_model = OpenAIEmbedding(
        model_name=os.getenv("EMBEDDING_MODEL"),
        api_key=os.getenv("OR1"),
        api_base=os.getenv("EMBEDDING_API_BASE"),
        model_type=OpenAIEmbeddingModelType.TEXT_EMBED_ADA_002,
        dimensions=1536
)
        logger.info("Loading PDF...")
        documents = SimpleDirectoryReader(
            input_files=[os.getenv("PDF_PATH")],
            file_extractor={".pdf": PyMuPDFReader()}
        ).load_data()

        logger.info("Splitting into nodes...")
        splitter = SentenceSplitter(chunk_size=128, chunk_overlap=20)
        nodes = splitter.get_nodes_from_documents(documents)
        logger.info(f"Created {len(nodes)} nodes")

        logger.info("Connecting to Pinecone...")
        pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
        pinecone_index = pc.Index(os.getenv("PINECONE_INDEX"))

        vector_store = PineconeVectorStore(pinecone_index=pinecone_index)
        storage_context = StorageContext.from_defaults(
            vector_store=vector_store
        )

        logger.info("Embedding and pushing to Pinecone...")
        VectorStoreIndex(
            nodes=nodes,
            storage_context=storage_context
        )

        logger.info("Resume indexed successfully in Pinecone!")
        logger.info("You can now run app.py — no re-indexing needed.")

    except Exception as e:
        logger.error(f"Indexing failed: {e}")
        raise

if __name__ == "__main__":
    index_resume()