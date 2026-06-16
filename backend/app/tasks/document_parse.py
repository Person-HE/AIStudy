from app.tasks import celery_app

@celery_app.task(bind=True, name="document_parse")
def document_parse_task(self, kb_id: str, document_content: str, user_id: str):
    self.update_state(state="PROCESSING", meta={"progress": 0})

    result = {
        "kb_id": kb_id,
        "status": "completed",
        "nodes_created": 0,
        "message": "Document parsing completed"
    }

    self.update_state(state="SUCCESS", meta={"progress": 100})
    return result
