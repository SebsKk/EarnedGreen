# Grader image for the outcome measurement's foreign fixtures (S0). Hidden and public tests of the foreign
# repositories run only inside this image, with --network none, on a copy of the workspace.
# Build (network needed only here): docker build -t eg-outcome-grader:1 <this folder>
FROM python@sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore -r /tmp/requirements.txt \
 && useradd -M -d /nonexistent -u 10001 grader
USER grader
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_INDEX=1 HOME=/tmp
WORKDIR /tmp
