# Deployment: Oracle Cloud + Azure SQL + Cloudflare

```
www.hemantaryapanwar.com/            → Cloudflare → Vercel (main site)
www.hemantaryapanwar.com/logistics*  → Cloudflare Worker → Cloudflare Tunnel → Oracle VM (Streamlit)
                                                                                    │
                                                                        Azure SQL Database (free offer)
```

## One-time setup

1. **Azure SQL:** create a database with the free offer applied. Under Networking, allow the VM's public IP. In `.env`, set `SQL_PLATFORM=AZURE`, `SQL_SERVER_HOST=<server>.database.windows.net`, `SQL_DATABASE`, and the server admin as `SQL_ADMIN_USER` and `SQL_ADMIN_PASSWORD`.
2. **Oracle VM:** create an Ubuntu 24.04 instance with a public IP. The free option is Ampere A1 (`VM.Standard.A1.Flex`). Only SSH needs to be open.
3. **Cloudflare Tunnel:** under Zero Trust → Networks → Tunnels, create a cloudflared tunnel. Put its token in `.env` as `CLOUDFLARE_TUNNEL_TOKEN`, and add the public hostname `logistics-origin.hemantaryapanwar.com` → `http://app:8501`. Run no other connectors with that token.
4. **Cloudflare Worker:** `cd deploy/cloudflare-worker && npx wrangler deploy` routes `/logistics*` to the tunnel. It also rewrites redirects and the WebSocket `Origin` header, which Streamlit needs behind a proxy.

## Deploy and redeploy

```bash
ORACLE_HOST=<vm ip> ORACLE_KEY=<path to private key> ./deploy/deploy_oracle.sh
```

The script syncs the code and `.env` to the VM, then runs `oracle_bootstrap.sh`. That script installs Docker, builds the image, loads the CSV into Azure SQL, applies the view and logins, and starts the app and tunnel (`docker-compose.oracle.yml`). On start, the app loads the agent and embedding model (about 15 s) before the first visitor.
