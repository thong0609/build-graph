FROM python:3.10-slim

WORKDIR /app
ENV PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY kg/ kg/
COPY config/ config/
COPY tools/ tools/
COPY web/ web/
COPY run_pipeline.py .

# Dữ liệu đầu vào & kết quả mount từ ngoài vào:
#   docker run --rm -v "$PWD:/app/workspace" kg-pipeline --config workspace/config/pipeline.yaml
ENTRYPOINT ["python", "run_pipeline.py"]
CMD ["--config", "config/pipeline.yaml"]
