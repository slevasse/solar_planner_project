# The interface in a container, with the same versions as the start scripts (uv.lock).
FROM python:3.13-slim

RUN pip install --no-cache-dir uv==0.14.0
WORKDIR /opt/pvviability
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src src
RUN uv sync --frozen --no-dev --extra app --no-editable --no-cache

# Projects and downloads are kept in /data. It has no accounts: anyone who can reach the port
# can open the saved projects.
ENV PVVIABILITY_DATA=/data/projects PVVIABILITY_CACHE=/data/cache PATH=/opt/pvviability/.venv/bin:$PATH
RUN useradd --create-home solar && mkdir /data && chown solar /data
USER solar
VOLUME /data
EXPOSE 8501
CMD ["pvviability", "app", "--address", "0.0.0.0", "--no-browser"]
