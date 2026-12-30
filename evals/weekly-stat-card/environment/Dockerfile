FROM python:3.12-slim-bookworm
# The project's own setup.sh adds the SVG renderer and brand fonts when a trial starts.
RUN pip install --no-cache-dir --root-user-action=ignore pillow==12.0.0
WORKDIR /app
