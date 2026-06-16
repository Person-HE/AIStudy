FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com --timeout 120 .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
