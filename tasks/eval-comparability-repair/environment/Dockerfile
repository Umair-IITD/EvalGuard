FROM --platform=linux/amd64 python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /workspace
COPY --chown=1000:1000 starter/README.md /workspace/README.md
COPY --chown=1000:1000 starter/evalguard/ /workspace/evalguard/
COPY --chown=1000:1000 starter/data/ /workspace/data/
RUN chown 1000:1000 /workspace
USER 1000:1000
CMD ["python", "-m", "evalguard", "--help"]
