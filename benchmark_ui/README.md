# Benchmark UI

A standalone Next.js application for viewing and managing benchmark test runs and visualizations.

## Getting Started

### Prerequisites

- Node.js 20.x or higher
- pnpm

### Installation

#### Install dependencies: `cd benchmark_ui && pnpm install`

#### Copy the environment file and configure:

1. You will need vercel CLI access to get env vars
1. Add vercel CLI `pnpm add -g vercel`
1. Login to vercel `vercel login`
1. Run `vercel link` to connect the project to the cli. Make sure to select "Fundamental" as the org > link existing project > the project is named `fundamental-ocean`
1. Pull shortcut env vars `vercel env pull .env.local`
1. You should recommend keep a separate `.env` and copy over the ones you want / need there, this way you don't override your personal config when you pull
1. Whenever you need new env vars, you can run `vercel env pull .env.local`

### Development

Run the development server:

```bash
pnpm run dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

### Check Build for Production

```bash
pnpm run build
```

We also have a format check now, you can apply/check formatting with `pnpm run format` and `pnpm run format:check`

## Project Structure

```
benchmark_ui/
├── app/                      # Next.js app directory
│   ├── globals.css          # Global styles
│   ├── layout.tsx           # Root layout
│   └── page.tsx             # Home page
├── components/
│   ├── devtools/            # Benchmark-specific components
│   └── ui/                  # Reusable UI components
├── lib/                     # Utility functions and configs
│   ├── auth-client.ts       # Authentication client
│   ├── env.ts              # Environment variables
│   └── createEnv.ts        # Env validation helper
├── next.config.mjs         # Next.js configuration
├── tailwind.config.ts      # Tailwind configuration
└── tsconfig.json           # TypeScript configuration
```
