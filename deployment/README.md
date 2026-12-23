# Public deployment example

The production demo uses a read-only Nginx gateway and Caddy TLS.
The sample Caddyfile uses example domains; replace them with domains you control.
Keep the API, PostgreSQL, and Airflow management UI bound to loopback or on private Docker networks. Never expose a database or Airflow directly.
Only the allowed map routes and read-only API routes should be public.
The optional HTTPS overlay mounts the adjacent GSLeeLab public directory and expects the TrafficFlow gateway on the shared Docker network; configure these dependencies before enabling it.
Use proper TLS certificates and validate the proxy configuration before restarting.

The local-only default is docker compose up -d --build.
The actual hosted demonstration is https://market.gsleelab.com/.