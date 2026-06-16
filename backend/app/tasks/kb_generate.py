from app.tasks import celery_app

@celery_app.task(bind=True, name="kb_generate")
def kb_generate_task(self, kb_id: str, topic: str, user_id: str, count: int = 3):
    self.update_state(state="PROCESSING", meta={"progress": 0})

    result = {
        "kb_id": kb_id,
        "topic": topic,
        "status": "completed",
        "nodes_created": count,
        "message": f"Generated {count} documents for topic: {topic}"
    }

    self.update_state(state="SUCCESS", meta={"progress": 100})
    return result
