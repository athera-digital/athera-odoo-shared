# athera-odoo base image: official Odoo Community 20.0 + Athera shared addons.
# Dedicated client images use `FROM ghcr.io/athera-digital/athera-odoo:<tag>` and add only /mnt/extra-addons.
FROM odoo:20.0-20261203@sha256:d6055b1c76fab523e9e441c8ce89d8392c634a18f28f604ad4b4d89c9dcff11b

LABEL org.opencontainers.image.source="https://github.com/athera-digital/athera-odoo-shared"

COPY addons/shared /mnt/athera-addons
COPY odoo.conf /etc/odoo/odoo.conf
