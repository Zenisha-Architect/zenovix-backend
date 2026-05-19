# ZeNovix · Nila Backend

**CEO: Jenisha Venkat · Target: ₹1 Crore/month · 24/7 on Railway.app**

## What this is

Production FastAPI backend for the Nila AI agent factory. Runs 24/7 on Railway cloud — your laptop can be off completely.

## Architecture

```
Vapi (voice cloud) → /webhook/vapi → Groq brain → CEO or Client mode
WhatsApp (Evolution API) → /webhook/whatsapp → CEO YES/NO gate
Railway (24/7 cloud) → always running, never sleeps
```

## Quick Deploy to Railway

1. Push this repo to GitHub
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
3. Add environment variables (see `.env.template`)
4. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Visit `https://your-app.railway.app/setup` for full step-by-step guide

## Key Endpoints

| Endpoint | What it does |
|---|---|
| `GET /` | Health check + system status |
| `POST /webhook/vapi` | Vapi voice webhook — paste this in Vapi dashboard |
| `POST /webhook/whatsapp` | WhatsApp inbound — CEO YES/NO gate |
| `GET /hitl/pending` | See all deals waiting for CEO approval |
| `POST /leads/submit` | Submit new lead for Nila to process |
| `POST /filter/asset` | Run ₹0 filter on any idea |
| `POST /brain/chat` | Direct chat with Nila (CEO or client mode) |
| `GET /pricing/{country_code}` | Get prices for any country |
| `POST /finance/income` | Log income — splits 50/25/20/5 automatically |
| `GET /vapi/functions` | Get Vapi function definitions to paste in dashboard |
| `GET /setup` | Full Railway deployment guide |

## CEO Detection

When `+919603780794` calls the Vapi number → Nila instantly boots into **CEO Executive Mode**. All client pitch logic drops. Raw, direct, no flattery.

## HITL Gate

No payment link, no deployment, no deal closes without Jenisha's WhatsApp `YES`.

## Financial Security

Zero payment gateway integrations. No Stripe. No UPI API. No PayPal. Nila is a visual tracker only. All money moves through Jenisha manually.

## Languages

English · Hindi · Tamil · Telugu · Malayalam · Kannada · French · German · Kuwaiti Arabic
