# Benchmark UI

A standalone Next.js application for viewing and managing benchmark test runs and visualizations.

## Getting Started

### Prerequisites

- Node.js 20.x or higher
- pnpm

### Installation

1. Install dependencies:

```bash
pnpm install
```

2. Copy the environment file and configure:

```bash
cp .env.example .env.local
```

Edit `.env.local` and set the `NEXT_PUBLIC_MODAL_API_BASE_URL` to your Modal API endpoint.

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

## License

See the main project license.
