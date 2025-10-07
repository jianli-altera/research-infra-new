# Quick Start Guide

## Installation & Running

```bash
# Navigate to the project directory
cd benchmark_ui

# Install dependencies
npm install

# Copy environment file
cp .env.example .env.local

# Start development server
npm run dev
```

The app will be available at [http://localhost:3000](http://localhost:3000)

## Environment Configuration

Edit `.env.local` and configure:

```env
NEXT_PUBLIC_MODAL_API_BASE_URL=https://shortcut-longdev--shortcut-runner-benchmark-api.modal.run
```

## Building for Production

```bash
# Build the application
npm run build

# Start production server
npm run start
```

## Deployment to Vercel

1. Push code to GitHub/GitLab/Bitbucket
2. Go to [vercel.com](https://vercel.com) and import your repository
3. Add environment variable: `NEXT_PUBLIC_MODAL_API_BASE_URL`
4. Click Deploy

## Features

- **Runs Tab**: View all benchmark test runs with detailed information
- **Visualization Tab**: Time-series graphs of benchmark performance
- **Scores Tab**: Analyze test scores and success rates

## Authentication (Optional)

The UI includes authentication support via Better Auth. To enable:

1. Uncomment auth configuration in `.env.local`
2. Set up Better Auth following their [documentation](https://better-auth.com)
3. Configure authentication providers as needed

The app will work without authentication for read-only access to benchmark data.

## Troubleshooting

### Module not found errors
```bash
rm -rf node_modules package-lock.json
npm install
```

### Build errors
Make sure you're using Node.js 20.x or higher:
```bash
node --version
```

### API connection issues
Verify `NEXT_PUBLIC_MODAL_API_BASE_URL` is correctly set in `.env.local`
