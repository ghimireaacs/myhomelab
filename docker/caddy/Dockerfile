# Caddy with the Cloudflare DNS module, which the stock image does not ship.
# The wildcard certificate needs DNS-01, and DNS-01 needs a provider module.
ARG CADDY_VERSION=2.11.9
FROM caddy:${CADDY_VERSION}-builder-alpine AS build
ARG CLOUDFLARE_DNS_VERSION=v0.2.4
RUN xcaddy build --with github.com/caddy-dns/cloudflare@${CLOUDFLARE_DNS_VERSION}

FROM caddy:${CADDY_VERSION}-alpine
COPY --from=build /usr/bin/caddy /usr/bin/caddy
