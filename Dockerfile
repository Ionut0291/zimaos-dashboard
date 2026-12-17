FROM python:3.12-alpine
WORKDIR /app
COPY app.py page.html icon.svg ./
ENV PORT=8890
EXPOSE 8890
CMD ["python", "/app/app.py"]
