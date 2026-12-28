# Sparkscrew ⚡

**Local part-time & full-time student shifts marketplace for Bengaluru, Karnataka.**

Built with Starlette, SQLite, **AES-256-GCM** authenticated field/photo encryption, **scrypt** password hashing, DPDP-safe ID masking, an atomic **100-student launch cap**, and a built-in priority waitlist queue.

## Run Locally (Windows PowerShell)

```powershell
cd C:\Users\Moham\.gemini\antigravity\scratch\sparkscrew
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser!

## Clean Start

Sparkscrew starts with **0 drafted/sample jobs** and **0 / 100 founding student spots** taken so you can launch cleanly with real stores and students.

To configure the founder admin login before deploying publicly:
- Default local email: `founder@sparkscrew.in`
- Default local password: `Sparkscrew@Blr2026!` *(override via `SPARKSCREW_ADMIN_EMAIL` / `SPARKSCREW_ADMIN_PASSWORD`)*

## Run Security & E2E Tests

```powershell
.\.venv\Scripts\python.exe tests\test_sparkscrew.py
```

## Security & Indian Law Highlights

- **AES-256-GCM** encryption at rest for phone numbers, masked IDs, and optional verification photos (unique 96-bit random nonce + per-record AAD).
- **Aadhaar Act & DPDP Act 2023 Safety**: First 8 digits of any 12-digit Aadhaar are **never persisted** in the database or logs — only `XXXX XXXX 1234` and a domain-separated HMAC-SHA256 blind hash.
- **Image Sanitization**: Uploads are magic-byte validated (JPG/PNG/WebP ≤ 2 MB), EXIF/GPS-stripped, and re-encoded before encryption.
- **Strict Access Control + Audit Logs**: Only the store owner that a student applied to can decrypt & view the student's verification photo, and every view/verification is audit-logged.
- **One-Click Purge & Right to Erasure**: Store owners can wipe photos immediately after in-person verification; students can erase all ID data anytime.
- **100-Student Atomic Launch Cap**: Enforced inside a SQLite `BEGIN IMMEDIATE` transaction so concurrent signups cannot exceed the cap; #101 automatically goes to the priority waitlist.

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SPARKSCREW_ENV` | `development` | Set to `production` to force `Secure` cookies |
| `SPARKSCREW_ENC_KEY` | auto-generated file | 32-byte key (64 hex chars or base64url) for AES-256-GCM |
| `SPARKSCREW_STUDENT_CAP` | `100` | Free founding student cap |
| `SPARKSCREW_WAITLIST_FEE_INR` | `49` | Displayed estimated Batch 2 priority fee |
| `SPARKSCREW_ADMIN_EMAIL` | `founder@sparkscrew.in` | Founder admin login email |
| `SPARKSCREW_ADMIN_PASSWORD` | `Sparkscrew@Blr2026!` | **Change this in production!** |
| `SPARKSCREW_SEED_DEMO` | `0` | Optional dev flag (`1` only if you want sample data) |

See [DEPLOY.md](DEPLOY.md) for step-by-step **free hosting & free domain** setup!
