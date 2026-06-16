import logging
import uuid

import litellm
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self, qdrant_url: str, collection_name: str = "kb_documents"):
        self._qdrant_url = qdrant_url
        self._collection_name = collection_name
        self._client: QdrantClient | None = None

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            self._client = QdrantClient(url=self._qdrant_url)
        return self._client

    async def ensure_collection(self) -> None:
        try:
            client = self._get_client()
            collections = client.get_collections().collections
            names = [c.name for c in collections]
            if self._collection_name not in names:
                client.create_collection(
                    collection_name=self._collection_name,
                    vectors_config=VectorParams(size=1536, distance=Distance.COSINE),
                )
        except Exception as e:
            logger.warning(f"Failed to ensure Qdrant collection: {e}")

    async def index_node(
        self,
        node_id: str,
        kb_id: str,
        title: str,
        content: str,
        tags: list[str],
    ) -> None:
        try:
            client = self._get_client()
            await self.ensure_collection()
            text = f"{title}\n\n{content}"
            response = await litellm.aembedding(model="text-embedding-3-small", input=[text])
            embedding = response.data[0]["embedding"]
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, node_id))
            client.upsert(
                collection_name=self._collection_name,
                points=[
                    PointStruct(
                        id=point_id,
                        vector=embedding,
                        payload={
                            "node_id": node_id,
                            "kb_id": kb_id,
                            "title": title,
                            "content": content,
                            "tags": tags,
                        },
                    )
                ],
            )
        except Exception as e:
            logger.warning(f"Failed to index node {node_id}: {e}")

    async def search(self, query: str, kb_id: str, limit: int = 5) -> list[str]:
        try:
            client = self._get_client()
            await self.ensure_collection()
            response = await litellm.aembedding(model="text-embedding-3-small", input=[query])
            query_vector = response.data[0]["embedding"]
            results = client.search(
                collection_name=self._collection_name,
                query_vector=query_vector,
                query_filter=Filter(
                    must=[FieldCondition(key="kb_id", match=MatchValue(value=kb_id))]
                ),
                limit=limit,
            )
            return [hit.payload["content"] for hit in results if hit.payload and "content" in hit.payload]
        except Exception as e:
            logger.warning(f"Failed to search Qdrant: {e}")
            return []

    async def delete_by_kb(self, kb_id: str) -> None:
        try:
            client = self._get_client()
            client.delete(
                collection_name=self._collection_name,
                points_selector=Filter(
                    must=[FieldCondition(key="kb_id", match=MatchValue(value=kb_id))]
                ),
            )
        except Exception as e:
            logger.warning(f"Failed to delete KB {kb_id} from Qdrant: {e}")
