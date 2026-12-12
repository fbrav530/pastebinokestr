FROM python:3.12-alpine
WORKDIR /app
COPY app.py .
ENV PORT=5000
EXPOSE 5000
CMD ["python", "app.py"]
