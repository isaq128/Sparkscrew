# Free Hosting & Free Domain Guide for Sparkscrew

This project includes `requirements.txt`, `Dockerfile`, and `render.yaml` so you can deploy Sparkscrew for **₹0/month** while testing your first 100 Bangalore students.

---

## Option 1: Fastest Free Hosting — Render.com (Recommended for Python + SQLite)

1. Push this `sparkscrew/` folder to a **private GitHub repository** (`.gitignore` already excludes `data/`, `.sparkscrew_master_key`, and `.venv/`).
2. Sign up free at [render.com](https://render.com) → **New + → Blueprint** (or **Web Service**).
3. Select your GitHub repo. Render auto-detects `render.yaml` (`region: singapore`, lowest latency to Bengaluru!).
4. Generate a real 32-byte AES-256-GCM key locally:
   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Paste that into Render's **`SPARKSCREW_ENC_KEY`** environment variable.
5. Also set strong values for **`SPARKSCREW_ADMIN_EMAIL`** and **`SPARKSCREW_ADMIN_PASSWORD`** (and set `SPARKSCREW_SEED_DEMO=0` when going live).
6. Click **Deploy**! You get a **free HTTPS subdomain** immediately:
   - `https://sparkscrew.onrender.com`

### Free Tier Caveats (Be Honest!)
- Render's free web service **sleeps after 15 minutes of inactivity** (~40–50s cold start on the next visit).
- Render's free filesystem resets on redeploy/restart! **Before taking real students**, switch persistence to a **free hosted database** like [Turso (LibSQL/SQLite)](https://turso.tech) or [Supabase (PostgreSQL)](https://supabase.com), OR keep free **Cloudflare/Render** backups via `/api/admin/waitlist.csv`.
- For zero-sleep hosting, you can later move to **Oracle Cloud Always Free** (1–4 ARM cores, persistent disk, free forever — great for Bengaluru/Hyderabad/Mumbai regions) or **Koyeb / Fly.io** free allowances.

---

## Free Domain / Subdomain Options

| Option | Example URL | Cost | Notes |
| --- | --- | --- | --- |
| **Render Free Subdomain** | `sparkscrew.onrender.com` | ₹0 forever | Automatic HTTPS, zero DNS setup |
| **Cloudflare Pages** (if static frontend split) | `sparkscrew.pages.dev` | ₹0 forever | Global CDN, instant SSL |
| **Vercel** (if static frontend split) | `sparkscrew.vercel.app` | ₹0 forever | Fast SSL, clean name |
| **DuckDNS** | `sparkscrew.duckdns.org` | ₹0 forever | Free DNS pointer if self-hosting |
| **GitHub Student Developer Pack** *(if you're a student!)* | `sparkscrew.me` / `sparkscrew.tech` / `sparkscrew.live` | **₹0 for 1 year** | Apply at [education.github.com/pack](https://education.github.com/pack) — includes Namecheap (`.me`), Name.com, and `.tech` free 1-year domains! |

---

## Pre-Launch Security Checklist

- [ ] Set a strong `SPARKSCREW_ENC_KEY` (64 hex chars) and back it up safely — losing it means encrypted phones/IDs cannot be decrypted!
- [ ] Change `SPARKSCREW_ADMIN_PASSWORD` from the local demo password.
- [ ] Set `SPARKSCREW_ENV=production` so session cookies enforce `Secure` (HTTPS-only).
- [ ] Set `SPARKSCREW_SEED_DEMO=0` before real Bangalore students sign up.
- [ ] Add a brief Privacy Policy / Grievance Officer email (required under India's DPDP Act 2023 when operating publicly).
