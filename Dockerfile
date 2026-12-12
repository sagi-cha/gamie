FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY epic.py steam.py cheapshark.py scraper.py gamie.py ./
COPY assets ./assets

RUN useradd --create-home --uid 10001 gamie && chown -R gamie:gamie /app
USER gamie

CMD ["python", "gamie.py"]
