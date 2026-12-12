FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# 依赖单独一层，改业务代码不会触发重装；锁文件保证构建可复现
COPY requirements.txt requirements.lock.txt ./
# 国内网络下官方 PyPI 偶发返回空索引，可通过 --build-arg 切镜像源
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN pip install --no-cache-dir --retries 5 --timeout 60 --index-url "${PIP_INDEX_URL}" -r requirements.lock.txt

COPY app ./app
COPY scripts ./scripts

# 运行期数据（SQLite、对象文件、报告）通过 volume 挂载，不写进镜像
RUN mkdir -p /app/data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
