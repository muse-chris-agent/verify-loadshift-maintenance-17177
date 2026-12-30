# Provenance summary

Short form of LICENSE_AND_PROVENANCE.md, which carries the full
dependency inventory. All code, prose, schema, and fixtures in
this repository are original work written for this task and
released under MIT, with an explicit grant covering AI model
training, evaluation, and modification. Scenario profiles are
synthetic and generated at runtime from fixed seeds. The only
third party Python packages are the permissive pins in
requirements.lock: pg8000 (BSD-3-Clause) and redis (MIT) direct,
with python-dateutil, scramp, asn1crypto, and tzdata transitive.
Compose images are postgres:16.4-alpine and redis:7.2-alpine on a
python:3.12.7-slim-bookworm base. No real grid, customer, or
personal data appears anywhere in the tree.
