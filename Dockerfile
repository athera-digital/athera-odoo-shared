# athera-odoo base image: official Odoo Community 20.0 + Athera shared addons.
# Dedicated client images use `FROM ghcr.io/athera-digital/athera-odoo:<tag>` and add only /mnt/extra-addons.
FROM odoo:20.0-20261215@sha256:6db78f0b6876775dca62bd693b847e589b0c6b9c49ff5dea3a805c0f614d0655

LABEL org.opencontainers.image.source="https://github.com/athera-digital/athera-odoo-shared"

COPY addons/shared /mnt/athera-addons
COPY odoo.conf /etc/odoo/odoo.conf
