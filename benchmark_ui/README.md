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
pnpm dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

### Build for Production

```bash
pnpm build
pnpm start
```

## Deployment

### Vercel

The easiest way to deploy is to use the [Vercel Platform](https://vercel.com):

1. Push your code to a Git repository (GitHub, GitLab, or Bitbucket)
2. Import your repository to Vercel
3. Add the `NEXT_PUBLIC_MODAL_API_BASE_URL` environment variable in Vercel settings
4. Deploy!

### Other Platforms

This is a standard Next.js app with standalone output, so it can be deployed to any platform that supports Node.js:

- AWS (Amplify, EC2, ECS)
- Google Cloud (Cloud Run, App Engine)
- Azure
- Railway
- Render
- DigitalOcean App Platform

## Features

- **Benchmark Runs Dashboard**: View and manage benchmark test runs
- **Run Visualization**: Visualize benchmark run results over time
- **Score Visualization**: Analyze test scores and performance metrics
- **Test Management**: Create, edit, and manage test cases

## Tech Stack

- **Next.js 15** - React framework
- **React 19** - UI library
- **TypeScript** - Type safety
- **Tailwind CSS** - Styling
- **Radix UI** - UI components
- **Recharts** - Data visualization
- **Better Auth** - Authentication (optional)

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `NEXT_PUBLIC_MODAL_API_BASE_URL` | API endpoint for benchmark data | Yes |
| `BETTER_AUTH_SECRET` | Secret for Better Auth (if using auth) | No |
| `BETTER_AUTH_URL` | URL for Better Auth callbacks | No |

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
